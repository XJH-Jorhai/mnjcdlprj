#!/usr/bin/env python3
"""Check the sample/hold transition on a short high-resolution rerun of the same tone."""
from pathlib import Path
from argparse import ArgumentParser
import numpy as np
import bc_timing as bc


def probe(run):
    w,meta=bc.read_psf(run)
    assert meta['n']==7 and meta['tone_n']==64 and meta['m']==29
    assert meta['kind']=='probe' and meta['maxstep_ps']==10 and meta['reltol']==1e-4
    assert meta['driver_tag']=='stock' and meta['delay_ps']==0 and meta['condition']=='ss'
    tm=w['time']*1e9
    rows=[]
    traces=[]
    for frame in range(7):
        t0=(frame+meta['warm'])*100.
        a,b=tm.searchsorted([t0+14,t0+45])
        t=tm[a:b]-t0
        def v(key):
            return w[key][a:b]
        def val(key,ps):
            return float(np.interp(ps,t,v(key)))
        side='p' if val('vtop_p',19.7)<val('vtop_n',19.7) else 'n'
        gate='Xsw'+side+'.VG'
        top='vtop_'+side
        current='VI'+side.upper()+':p'
        low='vi'+side
        crossed=bc.edges(t,v(gate),.9,False)
        region=(t>=22.)&(t<=24.8)
        item=dict(frame=frame,low_side=side,
                  first_vg_below_0p9_ns=float(crossed[0]) if len(crossed) else None,
                  vtop_pre_V=val(top,19.7),vg_pre_V=val(gate,19.7),
                  vg_last_V=val(gate,24.95),vtop_last_V=val(top,24.95),
                  diff_pre_mV=1e3*(val('vtop_p',19.7)-val('vtop_n',19.7)),
                  actual_smp_ns=bc.only(t[t<18],v('smp')[t<18],.9,False),
                  top_motion_mV=1e3*(val(top,24.95)-val(top,19.7)),
                  in_motion_mV=1e3*(val(low,24.95)-val(low,19.7)),
                  late_mean_input_uA=-1e6*bc.integrate(t,v(current),22.,24.8)/2.8,
                  late_peak_abs_input_uA=1e6*max(abs(v(current)[region])),
                  top_late_mV=1e3*(val(top,24.8)-val(top,22)),
                  in_late_mV=1e3*(val(low,24.8)-val(low,22)))
        rows.append(item)
        if frame in (0,5,6):
            u=np.arange(15000,40001,25)/1000.
            keys=[low,top,gate,'Xsw'+side+'.X_RST','Xsw'+side+'.X_P','pre','smp','eval',current]
            values=np.array([np.interp(u,t,v(k)) for k in keys]).T
            for at,y in zip(u,values):
                traces.append(dict(frame=frame,side=side,t_ns=at,in_V=y[0],top_V=y[1],
                                   gate_V=y[2],xrst_V=y[3],xp_V=y[4],pre_V=y[5],smp_V=y[6],
                                   eval_V=y[7],port_uA=-y[8]*1e6))
    bc.write_csv(run/'probe.csv',rows)
    bc.write_csv(run/'probe_trace.csv',traces)


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    probe(parser.parse_args().run)
