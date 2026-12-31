#!/usr/bin/env python3
"""Isolated D0 replay, and current in the unforced top-plate path."""
from pathlib import Path
from argparse import ArgumentParser
import csv
import json
import os
import numpy as np
import bc_timing as bc
from ac_verify import abc, opt, build
from ac_measure import timing, check

DATA=abc.HERE.parents[1]/'docs'/'assets'/'role_a'/'data'


def diagnostic(d,case,models,replay):
    # Real front end feeds a zero-volt current probe in the primary test.
    # For the separate A-specified replay only, reconnect the probe to a
    # second array with stiff bottom plates and brief ideal acquisition.
    d.mkdir(parents=True)
    values=[182.5]*3+[255.5]*2
    m=build(d,case,'focus','stock',0,models,values)
    net=(d/'bench.scs').read_text()
    net=abc.replace(net,'stepmax=250p','stepmax=10p')
    net=abc.replace(net,'outp vtop_n vtop_p) strong_arm_comp_buf','outp sense_n sense_p) strong_arm_comp_buf')
    if replay:
        with (DATA/'a_eight_beats.csv').open() as f:
            targets=list(csv.DictReader(f))
        names=['TT_27C_code182_bare']*3+['TT_27C_code255_bare']*2 if case=='tt' else (
            ['SS_85C_code182_Cproxy']*3+['SS_85C_code255_Cproxy']*2)
        net+='\nahdl_include "sw_ideal.va"\n'
        (d/'sw_ideal.va').write_bytes((abc.HERE/'sw_ideal.va').read_bytes())
        net+='Xtest (test_p test_n '+'vref '*15+') cdac_array_diff\n'
        net+='Viso (iso agnd) vsource type=pulse val0=0 val1=vfs delay=5.95n rise=100p fall=100p width=2.9n period=10n\n'
        for s in 'pn':
            wave=[]
            for i,name in enumerate([names[0]]*2+names):
                for j in range(8):
                    r,=[r for r in targets if r['case']==name and r['bit']=='D%d'%(7-j)]
                    val=float(r['vtop_'+s+'_mV'])*.001
                    when=i*100+20+j*10
                    if not wave:wave=[(0,val)]
                    wave.extend([(when-4.6,wave[-1][1]),(when-4.3,val)])
            net+='Vstim{0} (stim_{0} agnd) vsource type=pwl wave=['.format(s)
            net+=' '.join('%.2fn %.14g'%x for x in wave)+']\n'
            net+='Xis{0} (stim_{0} test_{0} iso avdd agnd) bootstrapped_sw ron=5\n'.format(s)
        net+='save test_p test_n\n'
        m['forced_cases']=names
    for s in 'pn':
        net+='Vi{0} ({1}_{0} sense_{0}) vsource dc=0\nsave Vi{0}:p\n'.format(s,'test' if replay else 'vtop')
    (d/'bench.scs').write_text(net)
    m.update(netlist_sha256=opt.digest(net.encode()),maxstep_ps=10,replay=replay)
    m.update(abc.ds.simulate(d,1))
    (d/'run.json').write_text(json.dumps(m,indent=2)+'\n')


def analyze(d,out):
    w,m=bc.read_psf(d)
    check(d,m)
    assert m['maxstep_ps']==10
    out.mkdir(parents=True)
    if m['replay']:
        # Analyze the isolated test inputs. Preserve A raw data on disk.
        for s in 'pn':w['vtop_'+s]=w['test_'+s]
    info=timing(w,m,out)
    t=w['time']*1e9
    data=[]
    with (out/'beats.csv').open() as f:
        for row in csv.DictReader(f):
            i=int(row['frame'])
            bit=int(row['bit'])
            pre=(i+2)*100+19.7+(7-bit)*10
            stop=float(row['clk_ns'])-.05
            a,b=t.searchsorted([pre,stop])
            x=np.r_[pre,t[a:b],stop]
            charge=[]
            for s in 'pn':
                arr=w['Vi'+s+':p']
                y=np.r_[np.interp(pre,t,arr),arr[a:b],np.interp(stop,t,arr)]
                charge.append(np.r_[0,np.cumsum(np.diff(x)*(y[:-1]+y[1:])*.5e6)])
            delta=charge[0]-charge[1]
            row.update(case=m['corner'],replay=int(m['replay']),command=int(m['input_lsb'][i]),
                       code=info['codes'][i],max_delta_Q_fC=delta[abs(delta).argmax()],end_delta_Q_fC=delta[-1])
            data.append(row)
    bc.write_csv(out/'interface.csv',data)
    (out/'result.json').write_text(json.dumps(info,indent=2,allow_nan=False)+'\n')
    (out/'ok').write_text('ok\n')
    print(d.name,info['capture_ok'],info['codes'],flush=True)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    a=p.parse_args()
    os.umask(0o077)
    for replay in [False,True]:
        for case in ['tt','ss']:
            tag=case+('_replay' if replay else '_sense')
            src=a.out/tag
            diagnostic(src,case,a.models,replay)
            analyze(src,a.out/'results'/tag)
