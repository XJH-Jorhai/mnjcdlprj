#!/usr/bin/env python3
"""Size-only W6 front-end experiments. All writes go to a new run directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import run_abc as abc

# Widths in um. P = M_DRV_P, R = M_PROT_N. The original lengths are fixed.
WIDTHS = {
    'base': {},
    'R10': {'M_PROT_N': 1.0},
    'R06': {'M_PROT_N': 0.6},
    'P4': {'M_DRV_P': 4.0},
    'P6': {'M_DRV_P': 6.0},
    'R10P4': {'M_PROT_N': 1.0, 'M_DRV_P': 4.0},
    'R06P4': {'M_PROT_N': 0.6, 'M_DRV_P': 4.0},
    'R06P6': {'M_PROT_N': 0.6, 'M_DRV_P': 6.0},
    'R06P4W9': {'M_PROT_N': 0.6, 'M_DRV_P': 4.0, 'MAIN_NMOS': 9.0},
    'R06P4W12': {'M_PROT_N': 0.6, 'M_DRV_P': 4.0, 'MAIN_NMOS': 12.0},
    'R06P4H': {'M_PROT_N': 0.6, 'M_DRV_P': 4.0, 'M_RST_H': 8., 'M_RST_L': 8.},
    'R06P4W12H': {'M_PROT_N': 0.6, 'M_DRV_P': 4.0, 'MAIN_NMOS': 12., 'M_RST_H': 8., 'M_RST_L': 8.},
}
ORIGINAL = {'M_PROT_N':2.,'M_DRV_P':2.,'M_RST_H':4.,'M_RST_L':4.,'MAIN_NMOS':6.,
            'M_PASS_P':8.,'M_FB':4.,'M_PRE':4.,'M_DRV_N':2.}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def resized(widths):
    """Keep original S/D geometry convention, all ports, model names, and the MIM array."""
    data=abc.A.read_bytes().replace(b'\r\n',b'\n')
    abc.base.require(digest(data)==abc.A_SHA, 'Source A has changed')
    text=data.decode('ascii')
    for name,w in widths.items():
        old=ORIGINAL[name]
        assert .6<=w<=20 and abs(w*200-round(w*200))<1e-7
        pos=text.index('    '+name+' (')
        end=text.index('\n',pos)
        while text[end-1]=='\\':
            end=text.index('\n',end+1)
        line=text[pos:end]
        assert (' w=%gu '%old in line or ' w=%.1fu '%old in line) and 'm=1 nf=1' in line
        for key,val in [('w','%gu'%w),('ad','%.12g'%(w*.48e-12)),('as','%.12g'%(w*.48e-12)),
                        ('pd','%.10gu'%(2*(w+.48))),('ps','%.10gu'%(2*(w+.48))),
                        ('nrd','%.12g'%(.27/w)),('nrs','%.12g'%(.27/w))]:
            line,count=re.subn(r'(?<!\w)'+key+r'=\S+',key+'='+val,line)
            assert count==1
        text=text[:pos]+line+text[end:]
    return text.encode('ascii')


def prepare(folder,case,kind,variant,driver='stock',models=None):
    args=abc.prepare(folder,driver,case,0,kind,models)
    variant_data=resized(WIDTHS[variant])
    (folder/'a.scs').write_bytes(variant_data)
    args.update(a_source_sha256=abc.A_SHA,a_sha256=digest(variant_data),a_changes_um=WIDTHS[variant],
                a_variant=variant)
    assert args['c_sha256']==args['variant_sha256'] or driver!='stock'
    return args


def run(root,case,kind,variant,driver='stock',models=None):
    folder=root.resolve()/'{}_{}_{}_{}'.format(case,kind,variant,driver)
    folder.mkdir(parents=True)
    info=prepare(folder,case,kind,variant,driver,models)
    info.update(abc.ds.simulate(folder,1))
    (folder/'run.json').write_text(json.dumps(info,indent=2)+'\n')
    assert info['bsim4']==1219 and info['exit_code']==0
    return folder


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case',choices=abc.CASES)
    p.add_argument('kind',choices=['fft','probe','stress'])
    p.add_argument('variant',choices=sorted(WIDTHS))
    p.add_argument('--driver',choices=['stock','M20'],default='stock')
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    os.umask(0o077)
    run(a.out,a.case,a.kind,a.variant,a.driver,a.models)
