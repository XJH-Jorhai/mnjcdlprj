#!/usr/bin/env python3
"""Single-ended aperture screen. No comparator or SAR, not an ADC signoff."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import numpy as np
import bc_timing as bc
from opt_a import abc, WIDTHS, resized

TAGS='base R10 R06 P4 P6 R10P4 R06P4 R06P6 R06P4W9 R06P4W12 R06P4H R06P4W12H'.split()


def make(case,tags,models):
    mos,mi=abc.CASES[case]
    inc=abc.base.find_models(models,mos)
    model=Path(inc[0].split('"')[1]).parent
    lines=['simulator lang=spectre']+inc
    lines+=['include "{}" section={}_3v'.format(model/'cor_3v.scs',mos),
            'include "{}" section={}_mim'.format(model/'cor_mim.scs',mi)]
    lines+=['Vpre (pre 0) vsource type=pulse val0=1.8 val1=0 delay=93n rise=500p fall=500p width=23.5n period=100n',
            'Vsmp (smp 0) vsource type=pulse val0=0 val1=1.8 delay=95.15n rise=100p fall=100p width=19.9n period=100n',
            'Vin (vi 0) vsource type=sine dc=0.9 sinedc=0.9 ampl=0.891 freq=4.53125M sinephase=0',
            'save vi smp pre']
    for j,tag in enumerate(tags):
        s=resized(WIDTHS[tag]).decode().split('subckt cdac_array_diff')[0]
        s=s[s.index('subckt bootstrap_sw_a'):].replace('bootstrap_sw_a','a%d'%j)
        lines+= [s, 'V{0} (sup{0} 0) vsource dc=1.8'.format(j),
                 'X{0} (vi top{0} pre smp sup{0} 0) a{0}'.format(j),
                 'C{0} (top{0} 0) capacitor c={1}p'.format(j,(5.231 if case=='sshi' else 4.557)+.03249),
                 'save top{0} X{0}.VG X{0}.X_P V{0}:p'.format(j)]
    lines+= ['opts options temp=%d tnom=27 reltol=0.0002 vabstol=1u iabstol=1p gmin=1e-15 gmindc=1e-15 dc_pivot_check=yes'%abc.base.TEMPERATURE[mos],
             'tran tran stop=6600n maxstep=160p method=gear2only errpreset=moderate',
             'saveOptions options save=selected currents=selected']
    return '\n'.join(lines)+'\n'


def reduce_run(folder):
    w,meta=bc.read_psf(folder)
    t=w['time']*1e9
    start=100*(np.arange(64)+2)
    rows=[]
    for j,tag in enumerate(meta['tags']):
        gate=w['X%d.VG'%j]
        top=w['top%d'%j]
        g=np.interp(start+19.7,t,gate)
        h=np.interp(start+19.7,t,top)
        # Half a record is exactly pi modulo 2 pi at odd coherent bin 29.
        y=h-np.roll(h,32)
        fr=np.abs(np.fft.rfft(y-y.mean()))
        pk=fr[29]
        fr[29]=0
        off=[]
        for a in start:
            k,l=t.searchsorted([a+14,a+94])
            tx=bc.edges(t[k:l]-a,gate[k:l],.9,False)
            if len(tx): off.append(float(tx[-1]))
        row=dict(case=meta['case'],tag=tag,high_gate_count=int(sum(g>.9)),
                 max_gate_D7_V=float(max(g)),last_gate_ns=max(off) if len(off)==64 else None,
                 derived_SFDR_dB=float(20*np.log10(pk/fr.max())),
                 derived_rms_mV=float(np.linalg.norm(fr)/64*np.sqrt(2)*1000),
                 supply_uW=-1.8e6*bc.integrate(t,w['V%d:p'%j],199.,6599.)/6400.,
                 errors=meta['counts'][0],warnings=meta['counts'][1])
        rows.append(row)
        print(row['case'],tag,row['high_gate_count'],row['last_gate_ns'],round(row['derived_SFDR_dB'],3), round(row['derived_rms_mV'],4),flush=True)
    bc.write_csv(folder/'screen.csv',rows)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('case',choices=abc.CASES)
    p.add_argument('--tags',nargs='+',choices=sorted(WIDTHS),default=TAGS)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    a=p.parse_args()
    os.umask(0o077)
    d=a.out.resolve()/a.case
    d.mkdir(parents=True)
    (d/'bench.scs').write_text(make(a.case,a.tags,a.models))
    meta=abc.ds.simulate(d,1)
    assert meta['bsim4']==14*len(a.tags)
    meta.update(case=a.case,tags=a.tags)
    (d/'run.json').write_text(json.dumps(meta)+'\n')
    reduce_run(d)
