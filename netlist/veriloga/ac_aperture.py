#!/usr/bin/env python3
"""Recover short switch-opening windows from unmodified full-code PSF ASCII records."""
import argparse
import json
import mmap
from pathlib import Path
import re
import numpy as np
import bc_timing as bc
from abc_extract import above
from ac_verify import opt


def extract(folder,tag):
    m=json.loads((folder/'run.json').read_text())
    assert m['n']==4 and m['kind']=='stress' and not m['counts'][0]
    assert m['a_sha256']==opt.digest((folder/'a.scs').read_bytes())
    assert m['driver_sha256']==opt.digest((folder/'role_c_export.scs').read_bytes())
    v=m.get('vdd',1.8)
    # Parse only the short windows, keeping all stored times inside each.
    fields='smp pre vip vin vtop_p vtop_n Xswp.VG Xswn.VG'.split()
    pat=re.compile(rb'(?m)^"time"\s+([0-9eE.+-]+)')
    rows=[]
    frames=[[] for _ in range(m['n'])]
    with (folder/'psf'/'tran.tran.tran').open('rb') as f:
        with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mem:
            for hit in pat.finditer(mem,mem.find(b'\nVALUE\n')):
                t=1e12*float(hit[1])
                i=int(round(t/1e5))-m['warm']
                x=t-(i+m['warm'])*1e5
                if 0<=i<m['n'] and -6500<=x<=2000:
                    mem.seek(hit.start())
                    rec={}
                    while len(rec)<len(fields)+1:
                        k,value=mem.readline().split()
                        name=k.strip(b'"').decode()
                        if name=='time':
                            assert not rec
                            rec[name]=x
                        elif name in fields:rec[name]=float(value)
                    frames[i].append(rec)
    peaks=[]
    for i,data in enumerate(frames):
        t=np.array([r['time'] for r in data])
        assert t[0]<-6000 and t[-1]>1500 and np.all(np.diff(t)>0)
        y={k:np.array([r[k] for r in data]) for k in fields}
        up=bc.only(t,y['smp'],v/2,True)
        for side in 'pn':
            gate=y['Xsw'+side+'.VG']
            vs=y['vtop_'+side]
            vd=y['vi'+side]
            gs=gate-vs
            j=abs(gs).argmax()
            peaks.append(dict(run=tag,frame=i,side=side,smp_rise_ps=up,t_ps=float(t[j]),
                         since_smp_ps=float(t[j]-up),gate_V=gate[j],drain_V=vd[j],source_V=vs[j],
                         vgs_V=gs[j],vgd_V=gate[j]-vd[j],above1p98_ps=above(t,abs(gs),1.98),
                         above2p4_ps=above(t,abs(gs),2.4)))
            for j in np.where((t>=-5300)&(t<=-3000))[0]:
                rows.append(dict(run=tag,frame=i,side=side,t_ps=round(float(t[j]),4),
                    smp_V=round(y['smp'][j],7),vd_V=round(vd[j],7),vg_V=round(gate[j],7),vs_V=round(vs[j],7)))
    return rows,peaks


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src',type=Path)
    p.add_argument('dst',type=Path)
    p.add_argument('--tag',help='Canonical name in jobs.csv, defaults to the input directory name')
    a=p.parse_args()
    tag=a.tag or a.src.name
    rows,peaks=extract(a.src,tag)
    (a.dst/tag).mkdir(parents=True)
    bc.write_csv(a.dst/tag/'opening.csv',rows)
    bc.write_csv(a.dst/tag/'peaks.csv',peaks)
    print(tag,max(abs(z['vgs_V']) for z in peaks),flush=True)
