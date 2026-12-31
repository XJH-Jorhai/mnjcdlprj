"""Q1 tracking and switch terminal stress from the full A+B+C transient."""
import re
import numpy as np
import abc_extract as ex
import bc_timing as bc
import driver_metrics as dm


def stress(out,t,w,meta,v):
    # A variants change widths only, so terminal order comes from the frozen export.
    devices=re.findall(r'(?m)^\s*(M\w+)\s+\(([^)]+)\)\s+(\w+)',ex.A.read_text())
    assert len(devices)==14
    result=[]
    for frame in range(meta['n']):
        origin=1e5*(frame+meta['warm'])
        for label,lo,hi in [('q1',3000,17000),('frame',-5000,95000)]:
            a,b=t.searchsorted([origin+lo,origin+hi])
            z=w[a:b]
            for side in 'pn':
                def pin(name):
                    if name=='VDD':return v
                    if name=='agnd':return 0.
                    if name in ex.PORT:return z[ex.PORT[name]+side]
                    if name in ('smp','pre'):return z[name]
                    return z['Xsw'+side+'.'+name]
                for name,nodes,model in devices:
                    p=dict(zip('DGSB',map(pin,nodes.split())))
                    for k in ex.TERMS:
                        delta=np.atleast_1d(p[k[0]]-p[k[1]])
                        j=int(np.argmax(abs(delta)))
                        result.append(dict(frame=frame,window=label,side=side,device=name,
                                           model=model,pair=k,voltage_V=float(delta[j]),
                                           rel_ns=float(t[a+j]-origin)/1000))
    bc.write_csv(out/'mos.csv',result)


def resets(out,w,meta):
    v=meta.get('vdd',1.8)
    t=w['time']*1e12
    stress(out,t,w,meta,v)
    result=[]
    for frame in range(meta['n']):
        origin=1e5*(frame+meta['warm'])
        a,b=t.searchsorted([origin-8000,origin+20500])
        x,z=t[a:b]-origin,w[a:b]
        def edge(k,lo,hi,up):
            sel=(x>=lo)&(x<=hi)
            return bc.only(x[sel],z[k][sel],v/2,up)
        def at(k,ps):
            return float(np.interp(ps,x,z[k]))
        start=edge('clk',4000,6000,True)
        stop=edge('smp',14000,16400,False)
        release=edge('pre',16500,18000,True)
        side='p' if at('bpp6',start-250)<v/2 else 'n'
        other='n' if side=='p' else 'p'
        pins=['bp'+side+str(k) for k in range(7)]
        low=sum(at(k,start-250)<.007 for k in pins)
        high=sum(at('bp'+other+str(k),start-250)>v-.007 for k in range(7))
        r=dict(frame=frame,bank=side,low_count=low,high_count=high,full7=int(low==high==7),
               same=int((at('vip',start)>v/2)==(side=='p')),q1_clk_ps=start,window_ps=stop-start,
               pre_gap_in_ps=edge('smp',-5200,-3200,True)-edge('pre',-7500,-6000,False),
               pre_gap_out_ps=release-stop)
        for label,end in [('smp',stop),('ref',15400.)]:
            def data(k):
                return dm.window(x,z,start,end,k)[1]
            u,p=dm.window(x,z,start,end,'vtop_p')
            n=data('vtop_n')
            dp=p-data('vip')
            dn=n-data('vin')
            if label=='smp':
                top=np.maximum(p,n)
                vr=data('vref') if 'vref' in z.dtype.names else np.full(len(p),v)
                r.update(peak_V=float(max(top)),peak_at_ps=float(u[top.argmax()]-start),
                         above_supply_ps=ex.above(u,top,v),above1p98_ps=ex.above(u,top,1.98),
                         min_ref_V=float(min(vr)),max_ref_V=float(max(vr)),
                         peak_source_mA=float(max(-1e3*data('VR:p'))),
                         reset_delay_ps=edge('Xsar.cdac_rst',4800,6800,True)-start)
                # Literal >VDD-7 mV used by A, and a stricter symmetric band.
                for j,k in enumerate(pins):
                    r['bp%d_ps'%j]=dm.entry(u,np.maximum(v-data(k),0),.007)
                times=[r['bp%d_ps'%j] for j in range(7)]
                r['all7_ps']=max(times) if None not in times else None
                r['both_banks_7mV_ps']=dm.entry(u,np.max([abs(v-data('bp'+s+str(k)))
                                                       for s in 'pn' for k in range(7)],axis=0),.007)
            for k,y,err in [('p',p,dp),('n',n,dn),('diff',p-n,dp-dn)]:
                r[label+'_'+k+'_final_ps']=dm.entry(u,y-y[-1],.001)
                r[label+'_'+k+'_vin_ps']=dm.entry(u,err,.001)
                r[label+'_'+k+'_err_mV']=float(err[-1]*1e3)
        for key,moment in [('pre',16900.),('hold',19700.)]:
            err=[(at('vtop_'+s,moment)-at('vi'+s,moment))*1000 for s in 'pn']
            r[key+'_p_mV'],r[key+'_n_mV']=err
            r[key+'_diff_mV']=err[0]-err[1]
        result.append(r)
    bc.write_csv(out/'reset.csv',result)


def capture(out,w,meta,frames):
    # Plots and handoff only. All measurements above use the accepted time points.
    t=w['time']*1e12
    times=np.r_[np.arange(3000,18001,20),np.arange(19600,26001,20),np.arange(89600,96001,20)]
    keys='clk pre smp Xsar.cdac_rst eval vip vin vtop_p vtop_n Xswp.VG Xswn.VG Xcmp.raw_p Xcmp.raw_n outp outn sp6 sn6 d0'.split()
    keys+=['bp'+s+str(k) for s in 'pn' for k in range(6,-1,-1)]
    rows=[]
    for i in sorted(set(frames)):
        origin=(i+meta['warm'])*1e5
        a,b=t.searchsorted([origin,origin+99000])
        curves={k:np.interp(times,t[a:b]-origin,w[k][a:b]) for k in keys+['vref'] if k in w.dtype.names}
        if 'vref' not in curves:curves['vref']=np.full(len(times),meta.get('vdd',1.8))
        for j,ps in enumerate(times):
            row=dict(frame=i,t_ps=int(ps))
            row.update({k:round(float(y[j]),7) for k,y in curves.items()})
            rows.append(row)
    bc.write_csv(out/'capture.csv',rows)
