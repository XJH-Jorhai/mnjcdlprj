#!/usr/bin/env python3
"""Tight integration around code 182 at SS 85 C. Also repeat the centre after a lower input."""
from argparse import ArgumentParser
import os
import json
from pathlib import Path
from ac_verify import abc, build, opt
from ac_measure import reduce_one


def run(parent,driver,models):
    tag='ss_focus_'+driver+'_r0_tight'
    d=parent/'runs'/tag
    d.mkdir(parents=True)
    levels=[182.5,182.45,182.5,182.55,182.5]
    m=build(d,'ss','focus',driver,0,models,levels)
    path=d/'bench.scs'
    net=abc.replace(path.read_text(),'stepmax=250p','stepmax=10p')
    net=abc.replace(net,'reltol=0.0005','reltol=0.00001')
    net=abc.replace(net,'vabstol=1u','vabstol=0.1u')
    path.write_text(net)
    m.update(maxstep_ps=10,reltol=1e-5,netlist_sha256=opt.digest(net.encode()))
    m.update(abc.ds.simulate(d,1))
    (d/'run.json').write_text(json.dumps(m,indent=2)+'\n')
    reduce_one(d,parent/'results'/tag)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    args=p.parse_args()
    os.umask(0o077)
    for t in ['stock','M20']:
        run(args.out,t,args.models)
