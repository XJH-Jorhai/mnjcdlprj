#!/usr/bin/env python3
"""Monotone staircase that directly brackets transfer transitions. No path forced."""
from pathlib import Path
import argparse
import os
from ac_verify import run

KEY=(1,2,63,64,65,127,128,129,181,182,183,191,192,193,254,255)


def ladder():
    # 0.9945 only locates the stimulus samples. Actual ADC words determine all edges.
    x=[.5,255.5]
    for k in range(1,256):
        loc=128+(k-128)*.9945
        for delta in ([.055,.215] if k in KEY else [.215]):
            x.extend((loc-delta,loc+delta))
    return sorted(x)


def blocks():
    values=ladder()
    for i in range(0,len(values),68):
        yield i//68,values[i:i+68]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('corner',choices=['tt','ss','ff'])
    p.add_argument('block',type=int)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    a=p.parse_args()
    i=a.block
    os.umask(0o077)
    run(a.out,a.corner,'ramp','stock',0,a.models,dict(blocks())[i],'_b%d'%i)
