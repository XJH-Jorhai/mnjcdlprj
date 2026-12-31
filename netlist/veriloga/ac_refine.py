#!/usr/bin/env python3
"""Repeat SS high-C full-code resets with a finer time step and tighter tolerance."""
import os
import json
from argparse import ArgumentParser
from pathlib import Path
from ac_verify import abc, build, opt
from ac_measure import reduce_one


def run(parent,driver,models):
    tag='hi_reset_'+driver+'_r0_fine'
    d=parent/'runs'/tag
    d.mkdir(parents=True)
    m=build(d,'hi','reset',driver,0,models)
    p=d/'bench.scs'
    net=abc.replace(p.read_text(),'stepmax=10p','stepmax=4p')
    net=abc.replace(net,'reltol=0.0001','reltol=0.00005')
    p.write_text(net)
    m.update(maxstep_ps=4,reltol=5e-5,netlist_sha256=opt.digest(net.encode()))
    m.update(abc.ds.simulate(d,1))
    (d/'run.json').write_text(json.dumps(m,indent=2)+'\n')
    reduce_one(d,parent/'results'/tag)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    args=p.parse_args()
    os.umask(0o077)
    for t in ['stock','M20']:
        run(args.out,t,args.models)
