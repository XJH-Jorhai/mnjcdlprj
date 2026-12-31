#!/usr/bin/env python3
"""A-only PVT check at 0.5% and 99.5% of VDD. Typical capacitors and fixed load."""
import argparse
from pathlib import Path
import os
import json
import itertools
import numpy as np
import bc_timing as bc
from opt_a import abc, WIDTHS, resized

TAGS=['base','R06','R06P4','R06P4W12']
CASES=list(itertools.product(['tt','ss','ff','sf','fs'],[1.62,1.8,1.98],[-40,27,85]))


def prepare(mos,vdd,temp,models):
    inc=abc.base.find_models(models,mos)
    model=Path(inc[0].split('"')[1]).parent
    lines=['simulator lang=spectre']+inc+[
        'include "{}" section={}_3v'.format(model/'cor_3v.scs',mos),
        'include "{}" section=tt_mim'.format(model/'cor_mim.scs'),
        'parameters rail=%.3f low=rail*0.005 high=rail*0.995'%vdd,
        'Vpre (pre 0) vsource type=pulse val0=rail val1=0 delay=93n rise=500p fall=500p width=23.5n period=100n',
        'Vsmp (smp 0) vsource type=pulse val0=0 val1=rail delay=95.15n rise=100p fall=100p width=19.9n period=100n',
        'Vin (vi 0) vsource type=pwl wave=[0 high 175n high 176n low 275n low 276n high 360n high]',
        'Vdd (sup 0) vsource dc=rail',
        'save vi smp pre']
    for j,tag in enumerate(TAGS):
        s=resized(WIDTHS[tag]).decode().split('subckt cdac_array_diff')[0]
        lines+=[s[s.index('subckt bootstrap_sw_a'):].replace('bootstrap_sw_a','a%d'%j),
                'X{0} (vi top{0} pre smp sup 0) a{0}'.format(j),
                'C{0} (top{0} 0) capacitor c=4.58949p'.format(j),
                'save top{0} X{0}.VG X{0}.X_P X{0}.CB_BOT X{0}.CB_TOP'.format(j)]
    lines+=['opts options temp=%d tnom=27 reltol=0.0002 vabstol=1u iabstol=1p gmin=1e-15 gmindc=1e-15 dc_pivot_check=yes'%temp,
            'tran tran stop=360n maxstep=100p method=gear2only errpreset=moderate',
            'saveOptions options save=selected currents=selected']
    return '\n'.join(lines)+'\n'


def reduce_run(folder):
    w,meta=bc.read_psf(folder)
    t=w['time']*1e9
    vdd=meta['vdd']
    rows=[]
    for j,tag in enumerate(TAGS):
        gate=w['X%d.VG'%j]
        top=w['top%d'%j]
        xp=w['X%d.X_P'%j]
        for label,o in [('low',200.),('high',300.)]:
            a,b=t.searchsorted([o+14,o+55])
            stamp=o+19.7
            h=float(np.interp(stamp,t,top))
            g=float(np.interp(stamp,t,gate))
            crossings=bc.edges(t[a:b]-o,gate[a:b],vdd/2,False)
            off=float(crossings[-1]) if len(crossings) else None
            row=dict(case=meta['mos'],VDD_V=vdd,temp_C=meta['temp'],tag=tag,level=label,
                t_off_ns=off,vg_D7_V=g,xp_D7_V=float(np.interp(stamp,t,xp)),
                hold_error_mV=1e3*(h-float(np.interp(stamp,t,w['vi']))),
                hold_motion_mV=1e3*(np.interp(o+24.95,t,top)-h),
                late=int(off is None or off>19.7 or g>vdd/2),
                errors=meta['counts'][0],warnings=meta['counts'][1])
            rows.append(row)
    bc.write_csv(folder/'corners.csv',rows)


def main(root,models):
    for c,v,t in CASES:
        d=root.resolve()/('{}_{}_{:+d}'.format(c,int(round(v*1000)),t))
        d.mkdir(parents=True)
        (d/'bench.scs').write_text(prepare(c,v,t,models))
        meta=abc.ds.simulate(d,1)
        assert meta['bsim4']==14*len(TAGS)
        meta.update(mos=c,vdd=v,temp=t)
        (d/'run.json').write_text(json.dumps(meta)+'\n')
        reduce_run(d)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    os.umask(0o077)
    main(a.out,a.models)
