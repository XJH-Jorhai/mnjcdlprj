#!/usr/bin/env python3
"""Reduce only completed W6 variant jobs with verified A, B and C revisions."""
import argparse
import csv
import json
from pathlib import Path
import re
import numpy as np

from opt_a import abc, WIDTHS, digest, resized
import abc_extract as extract
import abc_probe
import bc_timing as bc
import driver_metrics as dm


def verify(folder,meta):
    assert meta['exit_code']==0 and meta['counts'][0]==0 and meta['bsim4']==1219
    assert meta['a_source_sha256']==abc.A_SHA
    tag=meta['a_variant']
    assert meta['a_changes_um']==WIDTHS[tag]
    assert digest(resized(WIDTHS[tag]))==meta['a_sha256']==digest((folder/'a.scs').read_bytes())
    assert meta['b_sha256']==abc.bc.B_HASH==digest(abc.bc.B.read_bytes().replace(b'\r\n',b'\n'))
    assert meta['c_sha256']==abc.base.EXPECTED and meta['delay_ps']==0
    assert meta['variant_sha256']==digest((folder/'role_c_export.scs').read_bytes())
    assert meta['driver_tag']!='stock' or meta['variant_sha256']==abc.base.EXPECTED
    assert meta['kind'] in ['fft','stress','probe']
    assert (meta['corner'],meta['mim'])==abc.CASES[meta['condition']]
    assert meta['fs_Hz']==1e7 and meta['temperature_C']==abc.base.TEMPERATURE[meta['corner']]
    assert meta['m']==(0 if meta['kind']=='stress' else 29)
    log=(folder/'spectre.log').read_text(errors='replace')
    lines=[s for s in log.splitlines() if re.search(r'bsim4 +[0-9]+|Number of accepted tran steps|spectre completes with',s)]
    assert len(lines)==3
    (folder/'status.txt').write_text('\n'.join(lines)+'\n')


def apertures(folder,w,meta):
    t=w['time']*1e9
    rows=[]
    for i in range(meta['n']):
        start=100.*(i+meta['warm'])
        a,b=t.searchsorted([start+14.,start+94.9])
        tx=t[a:b]-start
        def v(pin,at):
            return float(np.interp(at,tx,w[pin][a:b]))
        for side in 'pn':
            gate='Xsw'+side+'.VG'
            top='vtop_'+side
            fall=bc.edges(tx,w[gate][a:b],.9,False)
            rows.append(dict(frame=i,side=side,vg_down_ns=float(fall[-1]) if len(fall) else None,
                  count=len(fall), gate_V=v(gate,19.7),top_V=v(top,19.7),in_V=v('vi'+side,19.7),
                  vg_minus_top_V=v(gate,19.7)-v(top,19.7),vg_24p95_V=v(gate,24.95),
                  vg_29p7_V=v(gate,29.7),dtop_mV=1e3*(v(top,24.95)-v(top,19.7))))
    bc.write_csv(folder/'gates.csv',rows)


def reduce_run(folder):
    meta=json.loads((folder/'run.json').read_text())
    verify(folder,meta)
    w,_=bc.read_psf(folder)
    extract.observe(folder,w,w['time']*1e12,meta)
    apertures(folder,w,meta)
    info=dm.measured(w,meta,folder)
    with (folder/'samples.csv').open() as f:
        words=[dict(code=int(s['code'])) for s in csv.DictReader(f)]
    bc.write_csv(folder/'codes.csv',words)
    if meta['kind']=='probe':
        abc_probe.probe(folder)
    print(folder.name, len(w), info.get('fft'),flush=True)
    (folder/'extract.ok').write_text(str(len(w))+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',type=Path,nargs='+')
    for folder in p.parse_args().runs:
        reduce_run(folder)
