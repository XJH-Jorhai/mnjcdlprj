#!/usr/bin/env python3
"""One-command clean rerun, with the Linux model directory supplied locally."""
from argparse import ArgumentParser
import os
from pathlib import Path
import json
import subprocess
import sys
from ac_matrix import launch, plan
from ac_verify import abc
from ac_measure import reduce_one
from ac_aperture import extract
import bc_timing as bc

HERE=Path(__file__).resolve().parent


def full(work,models,jobs):
    # Fail closed on existing raw data. No edits to a previous run or any design file.
    work.mkdir(parents=True,exist_ok=False)
    results=work/'results'
    raw=work/'tests'
    def call(name,*args):
        subprocess.run([sys.executable,str(HERE/('ac_'+name+'.py'))]+list(map(str,args)),check=True)
    def collect(tag):
        folder=raw/tag
        reduce_one(folder,results/'derived'/tag)
        if tag.startswith(('hi_reset_','orig_reset_','lv_reset_','hv_reset_')) and tag.endswith('_r0'):
            trace,peaks=extract(folder,tag)
            out=results/'opening'/tag
            out.mkdir(parents=True)
            bc.write_csv(out/'opening.csv',trace)
            bc.write_csv(out/'peaks.csv',peaks)
    for name in ['cap','cin','receiver','ports','refine','boundary']:
        dst=results/({'cin':'pair','refine':'fine'}.get(name,name))
        call(name,'--out',dst,*(['--models',models] if models else []))
    for driver in ['stock','M20']:
        name='orig_reset_'+driver+'_r0'
        folder=raw/name
        folder.mkdir(parents=True)
        m=abc.prepare(folder,driver,'sshi',0,'stress',models)
        m.update(abc.ds.simulate(folder,1))
        (folder/'run.json').write_text(json.dumps(m,indent=2)+'\n')
        collect(name)
    launch(raw,models,jobs,None)
    for c,mode,driver,r,levels,suffix in plan():
        collect('%s_%s_%s_r%d%s'%(c,mode,driver,r,suffix))
    call('report',results,work/'report')


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path,help='New private scratch directory, outside version control')
    p.add_argument('--jobs',type=int,choices=[1,2,3,4],default=2)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    a=p.parse_args()
    os.umask(0o077)
    full(a.out.resolve(),a.models,a.jobs)
