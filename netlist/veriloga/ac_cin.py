#!/usr/bin/env python3
"""Differential-mode H2b input charge with paired stimuli and common reset history."""
import json
from pathlib import Path
import os
from argparse import ArgumentParser
import numpy as np
import bc_timing as bc
from ac_verify import abc,opt


def pair(parent,case,models,half_mV,slope_ns):
    d=parent/(case+'_'+str(int(1000*half_mV))+'_'+str(slope_ns))
    d.mkdir(parents=True)
    inc=abc.base.find_models(models,case)
    root=Path(inc[0].split('"')[1]).parent
    b=abc.bc.B.read_bytes().replace(b'\r\n',b'\n')
    assert opt.digest(b)==abc.bc.B_HASH
    (d/'h2b.scs').write_bytes(b)
    lines=['simulator lang=spectre']+inc+['include "{}" section={}_fmom'.format(root/'cor_fmom.scs',case),
        'include "h2b.scs"','Vdd (vdd 0) vsource dc=1.8',
        'Ve (e 0) vsource type=pulse val0=0 val1=1.8 delay=1n rise=100p fall=100p width=4n period=100n']
    cms=[.006558,.012999,.45,.9]
    # Every device sees the same preceding decision, even when slope is reversed.
    for j,cm in enumerate(cms):
        for copy,dr in zip('ab',[1,-1]):
            idx=str(j)+copy
            lines+=['X{0} (0 vdd e on{0} op{0} n{0} p{0}) strong_arm_comp_buf'.format(idx)]
            for side,k in zip('pn',[1,-1]):
                node=side+idx
                initial=cm+k*.003
                lo,hi=cm-k*dr*half_mV*.001,cm+k*dr*half_mV*.001
                lines+=['V{0} ({0} 0) vsource type=pwl wave=[0 {1} 6n {1} 6.3n {2} 8n {2} {4}n {3} 12n {3}]'.format(node,initial,lo,hi,8+slope_ns),
                        'save V{}:p'.format(node)]
            lines+=['save op{0} on{0}'.format(idx)]
    lines+=['opts options temp=%d tnom=27 reltol=1e-6 vabstol=0.01u iabstol=1f gmin=1e-15'%abc.base.TEMPERATURE[case],
            'tran tran stop=12n maxstep=5p method=gear2only errpreset=moderate',
            'saveOptions options save=selected currents=selected']
    (d/'bench.scs').write_text('\n'.join(lines)+'\n')
    m=abc.ds.simulate(d,1)
    (d/'run.json').write_text(json.dumps(m)+'\n')
    w,_=bc.read_psf(d)
    t=w['time']*1e9
    a,b=8+.1*slope_ns,8+.9*slope_ns
    rows=[]
    for j,cm in enumerate(cms):
        row=dict(case=case,cm_mV=cm*1000,half_mV=half_mV,slope_ns=slope_ns)
        for side,k in zip('pn',[1,-1]):
            diff=w['V%s%da:p'%(side,j)]-w['V%s%db:p'%(side,j)]
            row[side+'_fF']=-k*bc.integrate(t,diff,a,b)*1e6/(2*2*half_mV*.001*.8)
        row['mean_fF']=(row['p_fF']+row['n_fF'])/2
        for name in ['op','on']:
            assert abs(w[name+str(j)+'a'][-1]-w[name+str(j)+'b'][-1])<.01
        rows.append(row)
    print(case,half_mV,slope_ns,[(round(z['p_fF'],3),round(z['n_fF'],3)) for z in rows],flush=True)
    return dict(case=case,spectre=m,cin=rows)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    a=p.parse_args()
    os.umask(0o077)
    data=[pair(a.out,c,a.models,h,s) for h,s in [(1,1),(.5,2)] for c in ['tt','ss','ff']]
    (a.out/'pair.json').write_text(json.dumps(data,indent=2)+'\n')
