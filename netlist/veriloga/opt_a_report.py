#!/usr/bin/env python3
"""Audit isolated A transistor variants against the unmodified WO-C-12 reference."""
import argparse
import json
from pathlib import Path
import re
import numpy as np

from abc_report import read, write, col, spectrum, compute_fft_metrics
from opt_a import WIDTHS, resized, digest, abc
from opt_a_screen import TAGS
from opt_a_pvt import TAGS as PVT, CASES

BASE=Path(__file__).resolve().parents[2]/'docs/assets/role_c/wo_c12'
REF='97063382e6c46f32b142440a84cac5d7b38790c9'


def ideal_phase_control():
    """Ideal quantizer calculation only. Does not use the simulated ADC codes."""
    n=64
    phase=2*np.pi*29*np.arange(n)/n
    offsets=2*np.pi*np.arange(1024)/(1024*n)
    words=np.clip(np.floor(128*(1+.99*np.sin(offsets[:,None]+phase))),0,255)
    basis=np.column_stack([np.sin(phase),np.cos(phase),np.ones(n)])
    fit=np.linalg.lstsq(basis,words.T,rcond=None)[0]
    rms=np.std(words.T-basis@fit,axis=0)
    signal=np.hypot(fit[0],fit[1])/np.sqrt(2)
    enob=(20*np.log10(signal/rms)-1.76)/6.02
    return dict(model='Ideal 8 bit floor quantizer, 0.99 FS, 29/64, offsets in [0,2*pi/64)',
                count=len(offsets),min_bit=float(enob.min()),max_bit=float(enob.max()),
                median_bit=float(np.median(enob)))


def load(p):
    return json.loads(p.read_text(encoding='utf8'))


def stamp(tag,case,rows):
    return [dict(tag=tag,case=case,**r) for r in rows]


def check(folder):
    info=load(folder/'summary.json')
    meta=info['run']
    assert meta==load(folder/'run.json')
    assert int((folder/'extract.ok').read_text())==info['points']
    raw=(folder/'status.txt').read_text()
    assert int(re.search(r'Number of accepted tran steps\s*=\s*(\d+)',raw)[1])+1==info['points']
    assert re.search(r'bsim4\s+1219\b',raw) and meta['bsim4']==1219
    assert list(map(int,re.search(r'spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?',raw).groups()))==meta['counts']
    assert meta['exit_code']==0 and meta['counts'][0]==0
    tag,case=meta['a_variant'],meta['condition']
    assert (meta['corner'],meta['mim'])==abc.CASES[case]
    assert meta['a_source_sha256']==abc.A_SHA and meta['a_sha256']==digest(resized(WIDTHS[tag]))
    assert meta['b_sha256']==abc.bc.B_HASH and meta['c_sha256']==meta['variant_sha256']==abc.base.EXPECTED
    assert meta['driver_tag']=='stock' and meta['delay_ps']==0
    assert meta['fs_Hz']==1e7 and meta['warm']==2 and meta['f_clk_Hz']==1e8
    assert meta['maxstep_ps']==(60 if meta['kind']=='fft' else 10)
    a=read(folder/'aperture.csv')
    c=read(folder/'samples.csv')
    b=read(folder/'beats.csv')
    g=read(folder/'gates.csv')
    q=read(folder/'reset.csv')
    n=meta['n']
    assert n==len(c)==len(a)==len(q) and len(g)==n*2 and len(b)==n*8
    assert [(int(r['frame']),int(r['bit'])) for r in b]==[(i,j) for i in range(n) for j in reversed(range(8))]
    expected=col(b,'sr').reshape(n,8)@(2**np.arange(7,-1,-1))
    raw_codes=np.array([col(c,'d%d'%k)>=.9 for k in range(8)]).T@(2**np.arange(8))
    words=col(c,'code')
    assert np.array_equal(words,raw_codes) and np.array_equal(words,col(read(folder/'codes.csv'),'code'))
    assert sum(expected!=words)==info['mismatched_words']
    assert np.min(col(a,'pre_to_smp_ps'))>0 and np.min(col(a,'smp_to_pre_ps'))>0
    f=[i['vg_down_ns'] for i in g]
    row=dict(case=case,tag=tag,kind=meta['kind'],run=meta,points=info['points'],
             capture_ok=info['capture_ok'],word_errors=info['mismatched_words'],phase_errors=sum(info['phase_errors'].values()),
             beat_errors=info['all']['faults'],frame_issues=len(info['bad_frames']),min_slack_ps=float(min(col(b,'slack_ps'))),
             polarity_diffs=int(sum(col(b,'polarity_diff'))),held_code_diffs=info['mismatched_held'],
             max_gate_D7_V=float(max(col(g,'gate_V'))),last_gate_ns=max(map(float,f)) if all(f) else None,
             high_gate_frames=int(sum(np.max(col(g,'vg_minus_top_V').reshape(n,2),axis=1)>.9)),
             power_uW=info['power_uW'],total_uW=info['total_uW'],peak_q1_V=float(max(col(q,'peak_V'))))
    if meta['kind']=='fft':
        assert n==64 and meta['m']==29
        v=compute_fft_metrics(words,1e7,29,'rect')
        fft=spectrum(words,29)
        for k in ('ENOB','SNDR_dB','SFDR_dB'):
            assert abs(v[k]-info['fft'][k])<1e-8
            if k!='ENOB': assert abs(v[k]-fft[k])<1e-8
        fft['ENOB']=float(v['ENOB'])
        h=spectrum(col(a,'hold_diff_V'),29)
        ideal=np.clip(np.floor(128*(1+col(a,'hold_diff_V')/1.8)),0,255)
        assert np.array_equal(ideal,col(c,'from_held'))
        row.update(adc=fft,hold=h,before=spectrum(col(a,'before_diff_V'),29),rms_mV=h['rms_residual']*1e3,
                   code_delta_peak=int(max(abs(ideal-words))),measured_codes=[int(x) for x in words])
        samples=[dict(tag=tag,case=case,**r,**k) for r,k in zip(c,a)]
        keep='frame bit pre_mV eval_mV sr polarity_diff slack_ps end_mV faults'.split()
        return row,dict(samples=samples,gates=stamp(tag,case,g),beats=stamp(tag,case,[{k:e[k] for k in keep} for e in b]))
    if meta['kind']=='probe':
        assert n==7
        return row,dict(probe=stamp(tag,case,read(folder/'probe.csv')),
                        probe_trace=stamp(tag,case,read(folder/'probe_trace.csv')))
    assert n==4
    flags=[int(r['full7']) for r in q]
    assert all(flags)
    times=[]
    for s,x in zip(q,a):
        pins=[s['bp%d_ps'%k] for k in range(7)]
        if all(pins):
            assert max(map(float,pins))==float(s['reset_all_ps'])
            times.append(float(s['reset_all_ps']))
        else:
            assert not s['reset_all_ps']
        s['d7_error_mV']=x['hold_err_mV']
    mos=read(folder/'mos.csv')
    assert len(mos)==4*2*2*14*6
    peaks=[max((r for r in mos if r['window']==win and r['pair']==pair),key=lambda r:float(r['abs_V']))
           for win in ('reset','conversion') for pair in ['GS','GD','DS','GB','DB','SB']]
    row.update(full7=sum(flags),codes=list(map(int,words)),misses=n-len(times),
               last_all_ns=(max(times)/1000 if len(times)==4 else None),
               max_above_1p98_ns=float(max(col(q,'above1p98_ps')))*.001,
               max_smp_err_mV=float(max(abs(col(q,'track_end_mV')))),
               max_d7_err_mV=float(max(abs(col(a,'hold_err_mV')))))
    return row,dict(reset=stamp(tag,case,q),mos=stamp(tag,case,peaks),
                    reset_trace=stamp(tag,case,[x for x in read(folder/'reset_trace.csv') if x['frame']=='0']))


def collect(root,out,partial=False):
    out.mkdir(parents=True,exist_ok=True)
    raw={}
    runs=[]
    for f in sorted(root.glob('tests/*/extract.ok')):
        info,groups=check(f.parent)
        runs.append(info)
        for k,rr in groups.items():
            raw.setdefault(k,[]).extend(rr)
    screen=[]
    cases=[]
    logs=[]
    for kind,dest,filename,per in [('screen',screen,'screen.csv',TAGS),('pvt',cases,'corners.csv',PVT)]:
        for f in sorted((root/kind).glob('*/'+filename)):
            r=read(f)
            meta=load(f.parent/'run.json')
            assert meta['exit_code']==0 and meta['counts'][0]==0 and meta['bsim4']==len(per)*14
            assert {v['tag'] for v in r}==set(per)
            assert all([int(v['errors']),int(v['warnings'])]==meta['counts'][:2] for v in r)
            if kind=='pvt':
                assert {(x['tag'],x['level']) for x in r}=={(t,l) for t in PVT for l in ['low','high']}
                assert len(r)==2*len(PVT)
                assert all((v['case'],float(v['VDD_V']),int(v['temp_C']))==(meta['mos'],meta['vdd'],meta['temp']) for v in r)
                logs.append(meta)
            dest.extend(r)
    diagnosis={}
    for tag in PVT:
        g=[i for i in cases if i['tag']==tag]
        if not g:
            continue
        late=[i for i in g if int(i['late'])]
        passed=[i for i in g if not int(i['late'])]
        diagnosis[tag]=dict(measurements=len(g),late=len(late),
            late_low=sum(r['level']=='low' for r in late),
            worst_on_time_ns=max([float(i['t_off_ns']) for i in passed] or [None]),
            worst_on_time_abs_error_mV=max([abs(float(i['hold_error_mV'])) for i in passed] or [None]))
    original=load(BASE/'abc_metrics.json')
    refs=[r for r in original['runs'] if r['delay_ps']==0 and r['driver']=='stock']
    for ref in refs:
        assert ref['run']['a_sha256']==abc.A_SHA
    comp=[dict(case=r['case'],tag='base',kind=r['kind'],adc=r['adc'],
               rms_mV=r['held_rms_mV'],hold=r['analog']['hold_diff_V'],
               high_gate_frames=len(r['vg_minus_vtop']['frames_gt_0p9_V']),
               total_uW=r['total_uW'],power_uW=r['power_uW'],polarity_diffs=r['polarity_diffs'])
          for r in refs if r['kind']=='fft']
    pairs={(r['case'],r['kind'],r['tag']) for r in runs}
    if not partial:
        assert {(x['mos'],x['vdd'],x['temp']) for x in logs}==set(CASES) and len(logs)==45
        assert len(screen)==3*len(TAGS) and {x['case'] for x in screen}=={'tt','ss','ff'}
        assert len(raw['probe'])==14 and len(raw['probe_trace'])==6006
        required={(co,'fft',tag) for co in ['tt','ss'] for tag in PVT if tag!='base'}
        required.update({(co,kind,tag) for co,kind in [('ss','probe'),('sshi','stress')]
                         for tag in ['R06P4','R06P4W12']})
        assert required==pairs and len(pairs)==len(runs)
    fine={}
    for tag in ('R06P4','R06P4W12'):
        if not {('ss','probe',tag),('ss','fft',tag)}<=pairs:
            continue
        folder=root/'tests'
        def get(test,csv):
            return read(folder/('ss_'+test+'_'+tag+'_stock')/(csv+'.csv'))
        assert len(get('probe','beats'))==56
        fine[tag]=dict(changed_bits=int(sum(col(get('probe','beats'),'sr')!=col(get('fft','beats')[:56],'sr'))),
                  changed_words=int(sum(col(get('probe','samples'),'code')!=col(get('fft','samples')[:7],'code'))),
                  max_pre_delta_mV=float(max(abs(col(get('probe','aperture'),'hold_diff_V')-col(get('fft','aperture')[:7],'hold_diff_V')))*1000))
    for filename,rr in raw.items():
        write(out/('a_'+filename+'.csv'),rr)
    write(out/'a_screen.csv',screen)
    write(out/'a_pvt.csv',cases)
    result=dict(ref_commit=REF,source_A=abc.A_SHA,variants_um=WIDTHS,reference_fft=comp,runs=runs,
                ideal_phase_control=ideal_phase_control(),
                coverage=dict(runs=len(runs),frames=sum(i['run']['n'] for i in runs),
                   captures=8*sum(i['run']['n'] for i in runs),
                   errors=sum(i['run']['counts'][0] for i in runs),warnings=sum(i['run']['counts'][1] for i in runs),
                   beat_errors=sum(i['beat_errors'] for i in runs),word_errors=sum(i['word_errors'] for i in runs),
                   phase_errors=sum(i['phase_errors'] for i in runs)),
                precision=fine,pvt_summary=diagnosis,
                pvt_jobs=len(logs),pvt_warnings=sum(v['counts'][1] for v in logs),
                pvt_warning_cases=[v for v in logs if v['counts'][1]],
                method=dict(
                  screen='Spectre A only, single 4.58949 pF lumped load. Differential estimate from a 32-sample shift.',
                  corners='A only, 4.58949 pF, input at 0.5% and 99.5% of VDD. Late if VG has no falling VDD/2 crossing by 19.7 ns or returns high.',
                  abc='Frozen B+C, direct eval, externally driven PRE, 100 MHz clock. Actual dual A with MIM array.',
                  power='AVDD + DVDD + VREF averaged over 64 frames for FFT. Excludes ideal PRE, clock and input source.',
                  saturation='A full7 flag requires the initial seven bottom plates below 7 mV and the opposite side above 1.793 V.'))
    (out/'a_metrics.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    for v in runs:
        print(v['case'],v['kind'],v['tag'],v['capture_ok'],v['high_gate_frames'],
              round(v['total_uW'],2),round(v['peak_q1_V'],4),round(v['adc']['ENOB'],4) if v['kind']=='fft' else v.get('misses'))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--partial',action='store_true')
    args=p.parse_args()
    collect(args.root,args.out,args.partial)
