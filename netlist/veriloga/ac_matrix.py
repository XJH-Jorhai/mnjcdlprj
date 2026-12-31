#!/usr/bin/env python3
"""Standard R06P4W12 comparison. Dispatch up to four independent single-thread APS jobs."""
from argparse import ArgumentParser
from pathlib import Path
import concurrent.futures as futures
import os
import json
import time
import traceback
from ac_verify import run
from ac_ladder import blocks


def plan():
    for driver in ('stock','M20'):
        for corner in ('tt','ss','ff'):
            yield (corner,'fft',driver,0,None,'')
    for case,z in [('hi',0),('lv',0),('hv',0),('hi',1),('hi',5),('hi',10),('hi',25)]:
        for driver in ('stock','M20'):
            yield (case,'reset',driver,z,None,'')
    for driver in ('stock','M20'):
        yield ('ss','focus',driver,0,[182.5,182.5,182.5,.5,.5,.5,255.5,255.5,255.5],'')
    for j,levels in blocks():
        for corner in ['tt','ss','ff']:
            yield (corner,'ramp','stock',0,levels,'_b%d'%j)


def launch(root,models,count,slots):
    def execute(params):
        co,mode,tag,z,values,suffix=params
        folder='%s_%s_%s_r%d%s'%(co,mode,tag,z,suffix)
        print('starting',folder,flush=True)
        try:
            run(root,co,mode,tag,z,models,values,suffix)
        except Exception:
            traceback.print_exc()
            return folder
    def worker(ready):
        if ready:
            while not (root/ready/'run.json').is_file():
                time.sleep(5)
        failed=[]
        while todo:
            try:params=todo.pop()
            except IndexError:break
            error=execute(params)
            if error:failed.append(error)
        return failed
    jobs=list(plan())
    skip=set()
    ready=['']*count
    if slots:
        detail=json.loads(slots.read_text())
        skip=set(detail['skip'])
        ready=detail['after']
        assert len(ready)==count
    todo=[v for v in jobs if '%s_%s_%s_r%d%s'%(v[0],v[1],v[2],v[3],v[5]) not in skip][::-1]
    with futures.ThreadPoolExecutor(max_workers=count) as pool:
        bad=sum(pool.map(worker,ready),[])
    if bad:
        raise RuntimeError(str(bad))


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--slots',type=Path,help='Resume with explicit skipped jobs and active dependencies')
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    p.add_argument('--jobs',type=int,default=4,choices=range(1,5))
    args=p.parse_args()
    os.umask(0o077)
    launch(args.out,args.models,args.jobs,args.slots)
