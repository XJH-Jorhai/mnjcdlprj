#!/usr/bin/env python3
"""Read completed APS jobs without writing into their raw run directories."""
from argparse import ArgumentParser
from pathlib import Path
import csv
import json
import re
import numpy as np
import bc_timing as bc
import driver_metrics as dm
from ac_verify import abc, opt, TAG
from ac_reset import resets, capture


def check(d,m):
    assert m['exit_code']==m['counts'][0]==0 and m['bsim4']==1219
    assert m['fs_Hz']==1e7 and m['warm']==2
    assert m['a_sha256']==opt.digest((d/'a.scs').read_bytes())==opt.digest(opt.resized(opt.WIDTHS[m.get('a_variant','base')]))
    assert m.get('a_variant','base') in [TAG,'base']
    assert m['b_sha256']==abc.bc.B_HASH
    assert m['c_sha256']==abc.base.EXPECTED and m['delay_ps']==0
    assert m['variant_sha256']==m['driver_sha256']==opt.digest((d/'role_c_export.scs').read_bytes())
    assert m['driver_tag']!='stock' or m['c_sha256']==m['variant_sha256']
    assert m['widths_um']==json.loads(json.dumps(abc.ds.widths(m['driver_tag'])))
    deck=(d/'bench.scs').read_bytes()
    h=opt.digest(deck)
    assert m.get('netlist_sha256',h)==h
    assert deck.count(b' cdac_drv_7b\n')==2 and b' cdac_array_diff\n' in deck
    log=(d/'spectre.log').read_text(errors='replace')
    assert list(map(int,re.search(r'(?i)spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?',log).groups()))==m['counts']
    assert re.search(r'\bbsim4\s+1219\b',log)
    m['warnings']=sorted(set(re.findall(r'WARNING \(([\w-]+)\):',log)))
    m['steps']=int(re.search(r'Number of accepted tran steps\s*=?\s*(\d+)',log)[1])
    m['netlist_sha256']=h


def strobe(w,m,out):
    assert m.get('vdd',1.8)==1.8
    t=w['time']*1e9
    data=[]
    for i,u in enumerate(m['input_lsb']):
        def point(offset):
            target=100*(i+m['warm'])+offset
            k=np.argmin(abs(t-target))
            assert abs(t[k]-target)<.001,(t[k],target)
            return w[k]
        z=point(99.7)
        sample=point(19.7)
        x=128*(1+(sample['vip']-sample['vin'])/1.8)
        assert abs(x-u)<1e-5,(i,x,u)
        d=[z['d%d'%j] for j in range(8)]
        word=sum(int(val>=.9)<<j for j,val in enumerate(d))
        faults=sum(.18<val<1.62 for val in d)
        sr=0
        for bit in range(7,-1,-1):
            q=point(94.7-10*bit)
            p,n=q['outp'],q['outn']
            sr+=int(p>=.9)<<bit
            if (q['clk']>.18 or q['eval']<1.62 or min(p,n)>.18 or max(p,n)<1.62):
                faults+=1
        data.append(dict(frame=i,x_lsb=u,input_V=round(float(sample['vip']-sample['vin']),12),
                         held_V=float(sample['vtop_p']-sample['vtop_n']),code=word,
                         from_sr=sr,faults=int(faults)+int(word!=sr)))
    bc.write_csv(out/'ramp.csv',data)
    return dict(points=len(w),faults=sum(x['faults'] for x in data),n=len(data))


def timing(w,m,out):
    v=m.get('vdd',1.8)
    ref=json.loads((abc.HERE/'bc_receiver.json').read_text())[m['corner']]
    # Keep WO-C-08 calibration at 1.8 V. At other rails, use raw ready-to-clock
    # times for conclusions, never the nominal setup/CKQ comparison alone.
    old=bc.VDD,bc.TH,bc.LO,bc.HI,bc.edges.__defaults__
    try:
        bc.VDD,bc.TH,bc.LO,bc.HI=v,.5*v,.1*v,.9*v
        bc.edges.__defaults__=(.5*v,None)
        info=bc.analyze(w,m,ref,out)
    finally:
        bc.VDD,bc.TH,bc.LO,bc.HI,bc.edges.__defaults__=old
    data=list(csv.DictReader((out/'samples.csv').open()))
    beats=list(csv.DictReader((out/'beats.csv').open()))
    words=[int(row['code']) for row in data]
    if m['n']==64 and m['m']==29:
        fft=dm.compute_fft_metrics(words,m['fs_Hz'],m['m'],'rect')
        info['fft']={k:float(fft[k]) for k in ('ENOB','SNDR_dB','SFDR_dB')}
        info['fft']['Walden_pJ']=info['total_uW']*1e6/(m['fs_Hz']*2**fft['ENOB'])
    if m['kind']=='stress':
        resets(out,w,m)
    t=w['time']*1e9
    for beat in beats:
        a,b=float(beat['eval_ns']),float(beat['clk_ns'])
        j,k=t.searchsorted([a,b])
        cm=(w['vtop_p'][j-1:k+1]+w['vtop_n'][j-1:k+1])*.5
        cm[0]=np.interp(a,t[j-1:j+1],cm[:2])
        cm[-1]=np.interp(b,t[k-1:k+1],cm[-2:])
        beat.update(cm_eval_V=cm[0],cm_min_V=min(cm),cm_max_V=max(cm),
                    lead_ps=(b-a)*1e3-float(beat['ready_ps']) if beat['ready_ps'] else '')
    bc.write_csv(out/'beats.csv',beats)
    frames=[0]+[info['by_bit'][bit]['min_slack_ps']['frame'] for bit in ('D7','D0')
                if info['by_bit'][bit]['min_slack_ps']]
    if m['kind']=='focus':frames+=list(range(m['n']))
    if m['kind']=='stress':frames+=list(range(m['n']))
    capture(out,w,m,frames)
    info['codes']=words
    return info


def reduce_one(src,out):
    w,m=bc.read_psf(src)
    check(src,m)
    out.mkdir(exist_ok=True,parents=True)
    if m['kind'] in ('ramp','edges'):
        info=strobe(w,m,out)
    else:
        info=timing(w,m,out)
    info['run']=m
    (out/'result.json').write_text(json.dumps(info,allow_nan=False,indent=2)+'\n')
    (out/'ok').write_text('ok\n')
    print(out.name,len(w),info.get('capture_ok'),info.get('fft'),info.get('faults'),flush=True)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('raw',type=Path)
    p.add_argument('reduced',type=Path)
    args=p.parse_args()
    reduce_one(args.raw,args.reduced)
