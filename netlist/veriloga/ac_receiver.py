#!/usr/bin/env python3
"""Recalibrate the WO-C-10 receiver criterion at the two non-nominal supplies."""
from argparse import ArgumentParser
from types import SimpleNamespace
from pathlib import Path
import json
import os
import re
import bc_setup as setup
from ac_verify import abc, CORNERS, opt


def generate(root,tag,models):
    case,v,temp=CORNERS[tag]
    mos,_=abc.CASES[case]
    d=root/tag
    d.mkdir(parents=True)
    prev=setup.LEADS
    points=setup.points
    try:
        setup.LEADS=([2500,600,450,400,375,350,325,300,275] if tag=='lv'
                     else [2500,400,275,225,200,175,150,125,100])
        args=SimpleNamespace(corner=mos,mode='mixed',fs=1e7,cu=35.60e-15,models=models,
            n=len(setup.WORDS)*len(setup.LEADS),m=0,step_ps=80,ramp=False,stress=False,fine=False)
        abc.base.prepare(args,d)
        p=d/'bench.scs'
        text=abc.base.replace_block(p.read_text(),'STIMULUS',
                     'VIP (vip agnd) vsource dc=vcm\nVIN (vin agnd) vsource dc=vcm')
        text=abc.replace(text,'ahdl_include "comp_ideal.va"','')
        text=abc.replace(text,'vfs=1.8 vcm=0.9','vfs=%g vcm=%g'%(v,v/2))
        text=abc.replace(text,'tempC=%d'%abc.base.TEMPERATURE[mos],'tempC=%d'%temp)
        drive=setup.pwl().replace('p 1.8','p %g'%v)
        assert 'p 1.8' not in drive
        text,n=re.subn(r'(?m)^Xcmp .* strong_arm_comp$',lambda _:drive,text)
        assert n==1
        p.write_text(text.split('saveOptions')[0]+'saveOptions options save=selected\n'
                     'save clk d0 sp6 sp5 sp4 sp3 sp2 sp1 sp0 sn6 sn5 sn4 sn3 sn2 sn1 sn0\n')
        status=abc.ds.simulate(d,1)
        def normalized(path):
            # Only the selected voltage traces enter setup.check, which uses
            # fixed 0.18 / 0.90 / 1.62 V thresholds. Never rescale time.
            for row in points(path):
                yield {k:(x if k=='time' else x*(1.8/v)) for k,x in row.items()}
        setup.points=normalized
        info=setup.check(d,mos,status['counts'])
        info.update(vdd_V=v,temperature_C=temp,status=status,netlist_sha256=opt.digest(p.read_bytes()))
        print(tag,info['lead_ps'],flush=True)
        (root/(tag+'.json')).write_text(json.dumps(info,indent=2)+'\n')
    finally:
        setup.LEADS,setup.points=prev,points


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    args=p.parse_args()
    os.umask(0o077)
    for case in ['lv','hv']:
        generate(args.out,case,args.models)
