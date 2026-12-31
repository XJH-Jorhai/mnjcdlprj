#!/usr/bin/env python3
"""Measure the deployed MIM model and the two complete arrays at the top plates."""
from pathlib import Path
from argparse import ArgumentParser
import os
import json
import numpy as np
import bc_timing as bc
from ac_verify import abc, CORNERS, opt


def measure(root,case,models=None):
    corner,v,temp=CORNERS[case]
    mos,mi=abc.CASES[corner]
    inc=abc.base.find_models(models,mos)
    model=Path(inc[0].split('"')[1]).parent
    a=opt.resized({})
    arr=a.decode().split('subckt cdac_array_diff',1)[1]
    lines=['simulator lang=spectre']+inc
    lines+=['include "{}" section={}_3v'.format(model/'cor_3v.scs',mos),
            'include "{}" section={}_mim'.format(model/'cor_mim.scs',mi),
            'subckt cdac_array_diff'+arr,
            'Cunit (u ref) mimcap_2p0_sin lt=4u wt=4u mf=1 mismatchflag=1',
            'Vref (ref 0) vsource dc=%s'%v,
            'Xarr (p n '+'ref '*15+') cdac_array_diff']
    for pin in 'upn':
        lines+=['V{0} ({0} 0) vsource type=pwl wave=[0 0.1 10n 0.1 170n 1.7 180n 1.7 340n 0.1 350n 0.1]'.format(pin)]
    lines+=['opts options temp=%d tnom=27 reltol=1e-6 vabstol=1u iabstol=1p gmin=1e-15'%temp,
            'tran tran stop=350n maxstep=200p method=gear2only errpreset=moderate',
            'saveOptions options save=selected currents=selected','save Vu:p Vp:p Vn:p u p n']
    d=root.resolve()/case
    d.mkdir(parents=True)
    (d/'bench.scs').write_text('\n'.join(lines)+'\n')
    meta=abc.ds.simulate(d,1)
    (d/'run.json').write_text(json.dumps(meta)+'\n')
    w,_=bc.read_psf(d)
    t=w['time']*1e9
    meta.update(case=case,vdd_V=v,temp_C=temp,mim=mi,mos=mos,source_sha256=abc.A_SHA)
    for pin,key in zip('upn',['Cu','Cp','Cn']):
        i=w['V'+pin+':p']
        for start,sgn in [(20,1),(190,-1)]:
            dv=float(np.interp(start+140,t,w[pin])-np.interp(start,t,w[pin]))
            assert abs(dv-1.4*sgn)<1e-4
            meta[key+('_up_fF' if sgn>0 else '_down_fF')]=-bc.integrate(t,i,start,start+140)*1e6/dv
        meta[key+'_fF']=(meta[key+'_up_fF']+meta[key+'_down_fF'])/2
    print(case,meta['Cu_fF'],meta['Cp_fF'],meta['Cn_fF'],flush=True)
    return meta


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    args=p.parse_args()
    os.umask(0o077)
    data=[measure(args.out,c,args.models) for c in ['tt','ss','ff','hi','lv','hv']]
    (args.out/'measurements.json').write_text(json.dumps(data,indent=2)+'\n')
