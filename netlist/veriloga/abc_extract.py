#!/usr/bin/env python3
"""Reduce one complete WO-C-12 PSF to the events and observations needed for review."""
import argparse
import csv
from pathlib import Path
import re

import numpy as np
import bc_timing as bc
import driver_metrics as dm
from run_abc import A, A_SHA

PORT = dict(vin='vi', vout='vtop_')
TERMS = ('GS','GD','DS','GB','DB','SB')


def device_stress(out, t, w, meta):
    devices = re.findall(r'(?m)^\s*(M\w+)\s+\(([^)]+)\)\s+(\w+)', A.read_text())
    assert len(devices) == 14
    entries = []
    for i in range(meta['n']):
        origin = (i+meta['warm'])*1e5
        for area, lo, hi in [('reset',3000,17000), ('conversion',-5000,95000)]:
            a,b=t.searchsorted([origin+lo,origin+hi])
            q=w[a:b]
            for side in 'pn':
                def pin(k):
                    if k in PORT: return q[PORT[k]+side]
                    if k=='VDD': return 1.8
                    if k=='agnd': return 0.
                    if k in ('smp','pre'): return q[k]
                    return q['Xsw'+side+'.'+k]
                for name, terminals, model in devices:
                    pins = dict(zip('DGSB',map(pin,terminals.split())))
                    for pair in TERMS:
                        value = np.atleast_1d(pins[pair[0]]-pins[pair[1]])
                        j = int(np.argmax(abs(value)))
                        entries.append(dict(frame=i,side=side,window=area,device=name,model=model,pair=pair,
                                            voltage_V=float(value[j]),abs_V=abs(float(value[j])),
                                            rel_ns=(t[a+j]-origin)/1000.))
    bc.write_csv(out/'mos.csv', entries)


def above(t, v, threshold):
    # Linear interpolation at the boundaries of each above-threshold interval.
    a,b = v[:-1]-threshold,v[1:]-threshold
    weight = ((a>0)&(b>0)).astype(float)
    cross = (a>0)!=(b>0)
    weight[cross]=np.maximum(a[cross], b[cross])/np.abs(a[cross]-b[cross])
    return float(np.dot(weight,np.diff(t)))


def observe(out,w,t,meta):
    rows = []
    reset = []
    trace = []
    for i in range(meta['n']):
        origin = (meta['warm']+i)*1e5
        a,b = t.searchsorted([origin-8500,origin+31000])
        x,z = t[a:b]-origin,w[a:b]
        def at(pin,ps):
            return float(np.interp(ps,x,z[pin]))
        def edge(pin,up,lo,hi):
            mask=(x>=lo)&(x<=hi)
            return bc.only(x[mask],z[pin][mask],.9,up)
        smp=edge('smp',False,14000,16300)
        start=edge('smp',True,-5200,-3450)
        charge=edge('pre',True,16500,18000)
        endpre=edge('pre',False,-7500,-6000)
        q1=edge('clk',True,4000,6000)
        d7=edge('clk',False,19000,21000)-300
        row=dict(frame=i,pre_to_smp_ps=start-endpre,smp_to_pre_ps=charge-smp,
                 smp_fall_ps=smp,pre_rise_ps=charge)
        for name,ps in [('smp',smp),('before',16900.),('hold',d7)]:
            p=at('vtop_p',ps)
            n=at('vtop_n',ps)
            vi=at('vip',ps)-at('vin',ps)
            row.update({name+'_p_V':p, name+'_n_V':n, name+'_diff_V':p-n, name+'_in_V':vi,
                        name+'_err_mV':1e3*(p-n-vi)})
        row['hold_vs_smp_mV']=1e3*(row['hold_diff_V']-row['smp_in_V'])
        row['hold_vs_pre_mV']=1e3*(row['hold_diff_V']-at('vip',charge)+at('vin',charge))
        row['hold_cm_V']=(row['hold_p_V']+row['hold_n_V'])*.5
        for side in 'pn':
            gate='Xsw'+side+'.VG'
            region=(x>=smp-300)&(x<d7)
            row['vg_'+side+'_hold_V']=at(gate,d7)
            crosses=bc.edges(x[region],z[gate][region],.9,False)
            row['vg_'+side+'_fall_ps']=float(crosses[-1]) if len(crosses) else None
        rows.append(row)
        interval, vp = dm.window(x,z,q1,smp,'vtop_p')
        traceq=lambda k:dm.window(x,z,q1,smp,k)[1]
        vn=traceq('vtop_n')
        side='p' if at('bpp6',q1-250)<.9 else 'n'
        other='n' if side=='p' else 'p'
        pins=['bp'+side+str(k) for k in range(7)]
        active=sum(at(k,q1-250)<.007 for k in pins)
        high=sum(at('bp'+other+str(k),q1-250)>1.793 for k in range(7))
        tmax=np.maximum(vp,vn)
        tracking=1e3*(vp-vn-traceq('vip')+traceq('vin'))
        eps=1e3*np.maximum(abs(vp-traceq('vip')),abs(vn-traceq('vin')))
        detail=dict(frame=i, bank=side, low_count=active, opposite_high=high,
                    same_input=int((at('vip',q1)>.9)==(side=='p')),full7=int(active==high==7),
                    peak_V=float(tmax.max()),peak_at_ps=float(interval[tmax.argmax()]-q1),
                    above1p8_ps=above(interval,tmax,1.8),above1p98_ps=above(interval,tmax,1.98),
                    q1_window_ps=smp-q1, track_end_mV=float(tracking[-1]),
                    track_each_end_mV=float(eps[-1]),pre_hold_mV=row['before_err_mV'])
        if meta['kind']=='stress':
            per_pin=[dm.entry(interval,1.8-traceq(k),.007) for k in pins]
            detail.update(reset_all_ps=None if None in per_pin else max(per_pin),
                          track_1mV_ps=dm.entry(interval,tracking,1.),
                          track_each_1mV_ps=dm.entry(interval,eps,1.))
            for k,entry in zip(pins,per_pin):
                detail['bp'+k[-1]+'_ps']=entry
            # Downsample for plotting only. Peaks, durations and settling use every accepted step.
            times=np.arange(4000,20001,20)
            keys=['vip','vin','vtop_p','vtop_n','smp','pre','Xswp.VG','Xswn.VG','Xsar.cdac_rst']+pins
            curves=np.array([np.interp(times,x,z[k]) for k in keys]).T
            for tp,vs in zip(times,curves):
                one=dict(frame=i,q1_ns=(float(tp)-q1)/1000)
                one.update(dict(zip(keys[:-7]+['bp%d'%k for k in range(7)],vs)))
                trace.append(one)
        reset.append(detail)
    bc.write_csv(out/'aperture.csv',rows)
    bc.write_csv(out/'reset.csv',reset)
    if trace:
        bc.write_csv(out/'reset_trace.csv',trace)
        device_stress(out,t,w,meta)


def extract(run):
    wave,meta=bc.read_psf(run)
    assert meta['a_sha256']==A_SHA and meta['bsim4']==1219+4*(meta.get('shift_mode')=='both')
    t=wave['time']*1e12
    observe(run,wave,t,meta)
    info=dm.measured(wave,meta,run)
    with (run/'samples.csv').open() as f:
        data=list(csv.DictReader(f))
    bc.write_csv(run/'codes.csv',[{'code':int(v['code'])} for v in data])
    print(run.name, len(t), 'beats',info['all']['beats'],'mismatch',info['mismatched_words'],
          'faults',info['all']['faults'],'deltas',info['all']['polarity_diffs'],
          'power', round(info['total_uW'],2),info.get('fft'),flush=True)
    (run/'extract.ok').write_text(str(len(t))+'\n')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('paths',type=Path,nargs='+')
    for run in ap.parse_args().paths:
        extract(run)
