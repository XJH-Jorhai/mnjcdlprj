#!/usr/bin/env python3
"""Independent control and reference-loading runs for A+C. No OA writes."""
import argparse
from pathlib import Path
import os
import json
import re

import opt_a as opt
from opt_a import abc

TAG='R06P4W12'
CORNERS={'tt':('tt',1.8,27), 'ss':('ss',1.8,85), 'ff':('ff',1.8,27),
         'hi':('sshi',1.8,85), 'lv':('sshi',1.62,85), 'hv':('ff',1.98,-40)}


def drive(values,vdd):
    """Static differential input measured in nominal LSB coordinates from 0 to 256."""
    lines=[]
    for node in ['vip','vin']:
        y=[(u if node=='vip' else 256.-u)*vdd/256. for u in values]
        wave=[(0.,y[0])]
        for j,val in enumerate(y[1:]):
            if val!=y[j]:
                wave.extend([(j*100+95.5,y[j]),(j*100+96.5,val)])
        data=' '.join('%.3fn %.15g'%p for p in wave)
        lines.append('%s (%s agnd) vsource type=pwl wave=[%s]'%(node.upper(),node,data))
    return '\n'.join(lines)


def build(d,case,mode,driver,rref,models=None,levels=None):
    c,v,temp=CORNERS[case]
    ref=mode=='reset'
    kind='stress' if ref else 'fft'
    meta=opt.prepare(d,c,kind,TAG,driver,models)
    path=d/'bench.scs'
    net=path.read_text()
    if v!=1.8:
        net=abc.replace(net,'vfs=1.8 vcm=0.9','vfs=%.3f vcm=%.3f'%(v,v/2))
    if temp!=meta['temperature_C']:
        net=abc.replace(net,'tempC=%d'%meta['temperature_C'],'tempC=%d'%temp)
    if ref:
        states=[255.5,255.5,255.5,.5,.5,255.5]
        net=abc.replace(net,abc.ds.stimulus(abc.ds.STEPS[:6]),drive(states,v))
        meta.update(stimulus_V=[(s-128)*v/128 for s in states],input_lsb=states[2:])
    if mode in ('ramp','edges','focus'):
        assert levels and all(0<=i<=256 for i in levels)
        net=abc.base.replace_block(net,'STIMULUS',drive([levels[0]]*2+levels,v))
        net=abc.replace(net,'nfft=64 mfft=29','nfft=%d mfft=0'%len(levels))
        net=abc.replace(net,'stepmax=60p','stepmax=250p')
        # Every conversion still runs through the full transistor circuit. Save a
        # compact strobe record for long staircases, full traces for focus points.
        if mode!='focus':
            net=re.sub(r'(?m)^save .*$', '',net)
            net=abc.replace(net,'method=gear2only','method=gear2only strobeperiod=5n strobedelay=4.7n')
            net+='\nsave clk eval outp outn vtop_p vtop_n vip vin d7 d6 d5 d4 d3 d2 d1 d0\n'
        meta.update(n=len(levels),input_lsb=levels,fin_Hz=0.,m=0,maxstep_ps=250,kind=mode)
    if rref:
        net=abc.replace(net,'VR (vref 0) vsource dc=vfs',
                        'VR (src_ref 0) vsource dc=vfs\nRsrc (src_ref vref) resistor r=%.12g'%rref)
    net+='\nsave vref\n'
    path.write_text(net)
    meta.update(ac_case=case,ac_mode=mode,vdd=v,temperature_C=temp,rref_ohm=rref,
                netlist_sha256=opt.digest(net.encode('utf8')))
    return meta


def run(root,case,mode,driver,res,models=None,levels=None,suffix=''):
    name='%s_%s_%s_r%s%s'%(case,mode,driver,('%g'%res).replace('.','p'),suffix)
    d=root.resolve()/name
    d.mkdir(parents=True)
    meta=build(d,case,mode,driver,res,models,levels)
    meta.update(abc.ds.simulate(d,1))
    assert meta['bsim4']==1219 and meta['exit_code']==0
    (d/'meta.tmp').write_text(json.dumps(meta,indent=2)+'\n')
    (d/'meta.tmp').rename(d/'run.json')
    return d


if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case',choices=CORNERS)
    p.add_argument('mode',choices=['fft','reset','focus','ramp','edges'])
    p.add_argument('driver',choices=['stock','M20'])
    p.add_argument('ohm',type=float)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    p.add_argument('--levels',type=Path)
    p.add_argument('--suffix',default='')
    a=p.parse_args()
    assert a.ohm>=0 and re.fullmatch('[A-Za-z0-9_]*',a.suffix)
    levels=json.loads(a.levels.read_text()) if a.levels else None
    run(a.out,a.case,a.mode,a.driver,a.ohm,a.models,levels,a.suffix)
