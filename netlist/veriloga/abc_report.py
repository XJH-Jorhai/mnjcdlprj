#!/usr/bin/env python3
"""Audit reduced Spectre observations. Keep aperture distortion separate from ADC code spectra."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np
import run_abc as bench

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'sim'))
from fft_metrics import compute_fft_metrics
from eval_cadence_csv import read_codes

BASE = ('stock', 'M20')
TESTS = [('tt','fft'), ('ss','fft'), ('ss','stress'), ('sshi','stress')]


def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def write(p, rows):
    if not rows:
        return
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def col(rows,k):
    return np.asarray([float(r[k]) for r in rows])


def sha(p):
    return hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def spectrum(v,m):
    y=np.asarray(v,float)
    ph=2*np.pi*m*np.arange(len(y))/len(y)
    a=np.column_stack((np.ones(len(y)),np.sin(ph),np.cos(ph)))
    fit=np.linalg.lstsq(a,y,rcond=None)[0]
    pk=float(np.hypot(fit[1],fit[2]))
    residue=y-a@fit
    bins=abs(np.fft.rfft(y-y.mean()))
    bins[-1]*=2**.5
    bins[0]=0.
    rel=bins/bins[m]
    rel[m]=0.
    def h(n):
        b=n*m%len(y)
        amp=rel[min(b,len(y)-b)]
        return float(20*np.log10(amp)) if amp else None
    sndr=float(20*np.log10(pk/np.sqrt(2*np.mean(residue**2))))
    sfdr=float(-20*np.log10(rel.max()))
    return dict(offset=float(fit[0]),amplitude=pk,rms_residual=float(np.std(residue)),
                peak_residual=float(max(abs(residue))),SNDR_dB=sndr,SFDR_dB=sfdr,
                spur_bin=int(np.argmax(rel)),H2_dBc=h(2),H3_dBc=h(3),H5_dBc=h(5),
                phase_rad=float(np.arctan2(fit[2],fit[1])))


def audit(root,case,kind,tag,delay):
    key='{}_{}_{}_{}'.format(case,kind,tag,delay)
    d=root/key
    data=json.loads((d/'summary.json').read_text())
    meta=data['run']
    assert meta['condition']==case and meta['kind']==kind and meta['driver_tag']==tag
    assert data['points']==int((d/'extract.ok').read_text())
    actual=(d/'status.txt' if (d/'status.txt').is_file() else d/'spectre.log').read_text(errors='ignore')
    assert int(re.search(r'Number of accepted tran steps\s*=\s*(\d+)',actual)[1])+1==data['points']
    assert int(re.search(r'\bbsim4\s+(\d+)',actual)[1])==meta['bsim4']
    assert [int(k) for k in re.search(r'(?i)spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?',actual).groups()]==meta['counts']
    assert meta['delay_ps']==delay
    assert meta.get('shift_mode','direct' if not delay else 'clock')==('both' if delay else 'direct')
    assert meta['bsim4']==1219+4*bool(delay) and meta['exit_code']==0 and meta['counts'][0]==0
    assert meta['a_sha256']==bench.A_SHA==sha(bench.A)
    assert meta['b_sha256']==bench.bc.B_HASH==sha(bench.bc.B)
    assert meta['c_sha256']==bench.base.EXPECTED==sha(bench.HERE/'role_c_export.scs')
    co,mi=bench.CASES[case]
    assert meta['corner']==meta['mom']==co and meta['mim']==mi
    assert meta['fs_Hz']==1e7 and meta['warm']==2 and meta['f_clk_Hz']==1e8
    assert meta['widths_um']==bench.ds.widths(tag)
    n=meta['n']
    events=read(d/'beats.csv')
    levels=read(d/'samples.csv')
    aperture=read(d/'aperture.csv')
    q=read(d/'reset.csv')
    st=read(d/'settling.csv')
    assert n==len(levels)==len(aperture)==len(q)==len(st)
    assert [(int(r['frame']),int(r['bit'])) for r in events]==[(i,k) for i in range(n) for k in reversed(range(8))]
    codes=read_codes(d/'codes.csv')
    raw=np.array([[float(s['d%d'%j]) for j in range(8)] for s in levels])
    assert np.array_equal((raw>=.9).astype(int)@(2**np.arange(8)), codes)
    sr_words=col(events,'sr').reshape(n,8)@(2**np.arange(7,-1,-1))
    assert np.count_nonzero(codes!=sr_words)==data['mismatched_words']
    assert np.min(col(aperture,'pre_to_smp_ps'))>0 and np.min(col(aperture,'smp_to_pre_ps'))>0
    common=dict(case=case,kind=kind,driver=tag,delay_ps=delay)
    keep='frame bit pre_cm_V pre_mV eval_mV sr polarity_diff clk_eval_ps high_ps raw_ps slack_ps end_mV faults'.split()
    beats=[dict(common,**{k:r[k] for k in keep}) for r in events]
    obs=[dict(common,**s,**a,peak_q1_V=r['peak_V'],above1p8_ps=r['above1p8_ps'])
         for s,a,r in zip(levels,aperture,q)]
    out=dict(common,run=meta,points=data['points'],capture_ok=data['capture_ok'],
             min_slack_ps=data['all']['min_slack_ps'],min_D7_slack_ps=data['by_bit']['D7']['min_slack_ps'],
             phase_errors=sum(data['phase_errors'].values()),bad_words=data['mismatched_words'],
             held_code_diffs=data['mismatched_held'],faults=data['all']['faults'],
             frame_issues=len(data['bad_frames']),polarity_diffs=data['all']['polarity_diffs'],
             polarity_diffs_at_eval=data['all']['sign_diffs_at_eval'],power_uW=data['power_uW'],
             total_uW=data['total_uW'],q1_max_V=float(max(col(q,'peak_V'))),
             min_pre_smp_ps=float(min(col(aperture,'pre_to_smp_ps'))),
             min_smp_pre_ps=float(min(col(aperture,'smp_to_pre_ps'))),
             max_d7_dynamic1_ps=data['settling']['top1_ps'], max_d7_bp7_ps=data['settling']['bp6_7_ps'])
    mos=[]
    gate=np.maximum(*[col(aperture,'vg_'+k+'_hold_V')-col(aperture,'hold_'+k+'_V') for k in 'pn'])
    d7move=abs(col(events[::8],'end_mV'))
    out['vg_minus_vtop']=dict(frames_gt_0p9_V=np.where(gate>.9)[0].tolist(),max_V=float(max(gate)),
                               max_D7_motion_flagged_mV=float(max(d7move[gate>.9])) if np.any(gate>.9) else None,
                               max_D7_motion_others_mV=float(max(d7move[gate<=.9])) if np.any(gate<=.9) else None)
    delta=codes.astype(float)-col(levels,'from_held')
    flagged=gate>.9
    for frame,s in enumerate(obs):
        s['max_gate_minus_top_V']=float(gate[frame])
        s['D7_motion_abs_mV']=float(d7move[frame])
        s.update(code_minus_D7_ideal=int(delta[frame]),high_gate=int(flagged[frame]))
    if kind=='fft':
        m=meta['m']
        assert n==64 and m==29
        chk=compute_fft_metrics(codes,meta['fs_Hz'],m,'rect')
        adc=spectrum(codes,m)
        for k in ('ENOB','SNDR_dB','SFDR_dB'):
            assert abs(data['fft'][k]-chk[k])<1e-8
        assert abs(adc['SNDR_dB']-chk['SNDR_dB'])<1e-8 and abs(adc['SFDR_dB']-chk['SFDR_dB'])<1e-8
        adc['ENOB']=float(chk['ENOB'])
        analog={k:spectrum(col(aperture,k),m) for k in
                ['smp_diff_V','before_diff_V','hold_p_V','hold_n_V','hold_diff_V']}
        # A computed sensitivity, never used as the measured ADC output.
        ideal={}
        for key in ['before_diff_V','hold_diff_V']:
            words=np.clip(np.floor(128*(1+col(aperture,key)/1.8)),0,255)
            if key=='hold_diff_V':
                assert np.array_equal(words,col(levels,'from_held'))
            ideal[key]={k:float(v) for k,v in compute_fft_metrics(words,1e7,m,'rect').items()
                        if k in ('ENOB','SNDR_dB','SFDR_dB')}
        out['offline_quantizer']=ideal
        energy=float(delta@delta)
        out['code_delta_vs_D7']=dict(
            threshold_V=.9,
            when_flagged_rms_lsb=float(np.sqrt(np.mean(delta[flagged]**2))) if flagged.any() else None,
            other_rms_lsb=float(np.sqrt(np.mean(delta[~flagged]**2))) if (~flagged).any() else None,
            flagged_squared_fraction=float(delta[flagged]@delta[flagged])/energy if energy else None,
            peak_abs_lsb=int(max(abs(delta))),
            peak_frames=np.flatnonzero(abs(delta)==max(abs(delta))).tolist())
        v=analog['hold_diff_V']
        shift=np.angle(np.exp(1j*(v['phase_rad']-2*np.pi*m/n*(meta['warm']+.15))))
        out.update(adc=adc,analog=analog,hold_gain=v['amplitude']/1.782,
                   phase_equivalent_ns=float(shift*1e9/(2*np.pi*meta['fin_Hz'])),
                   held_rms_mV=1000*v['rms_residual'],held_peak_mV=1000*v['peak_residual'],
                   max_hold_vs_smp_mV=float(max(abs(col(aperture,'hold_vs_smp_mV')))),
                   max_hold_vs_pre_mV=float(max(abs(col(aperture,'hold_vs_pre_mV')))))
    else:
        assert n==4
        full=[r for r in q if int(r['full7'])]
        out['full7_count']=len(full)
        # Extend the observation to PRE on a 20 ps grid. Keep the original full-rate
        # SMP deadline independently, including misses. Do not treat a missed edge as 0.
        trace=read(d/'reset_trace.csv')
        for r in q:
            # Check both sides of the 7 mV tolerance on every pin, including misses.
            entries=[r['bp%d_ps'%j] for j in range(7)]
            if all(entries):
                assert float(r['reset_all_ps'])==max(map(float,entries))
            else:
                assert not r['reset_all_ps']
            parts=[v for v in trace if v['frame']==r['frame']]
            when=col(parts,'q1_ns')
            floor=np.min([col(parts,'bp%d'%j) for j in range(7)],axis=0)
            r['min_bp_smp_V_20ps']=float(np.interp(float(r['q1_window_ps'])/1000,when,floor))
            bad=np.where((floor<=1.793)&(when<11.9))[0]
            last=int(bad[-1])+1 if len(bad) else int(np.searchsorted(when,0.))
            r['bp_gt1793_ns_20ps']=float(when[last]) if when[last]<11.9 else None
        out['bp_at_smp_min_V_20ps']=min(r['min_bp_smp_V_20ps'] for r in full) if full else None
        out['endpoint_codes']=[int(c) for c in codes]
        out['max_above_ps']=float(max(col(q,'above1p8_ps')))
        out['max_above198_ps']=float(max(col(q,'above1p98_ps')))
        out['max_end_mV']=float(max(abs(col(q,'track_end_mV'))))
        out['max_each_end_mV']=float(max(abs(col(q,'track_each_end_mV'))))
        out['max_end_pre_mV']=float(max(abs(col(q,'pre_hold_mV'))))
        out['max_held_err_mV']=float(max(abs(col(aperture,'hold_err_mV'))))
        for k in ['reset_all_ps','track_1mV_ps','track_each_1mV_ps']:
            vals=[float(r[k]) for r in full if r[k]]
            out[k]=dict(miss=len(full)-len(vals),worst=max(vals) if vals else None)
        raw_mos=read(d/'mos.csv')
        assert len(raw_mos)==n*2*2*14*6
        for window in ['reset','conversion']:
            for pair in ['GS','GD','DS','GB','DB','SB']:
                block=[r for r in raw_mos if r['window']==window and r['pair']==pair]
                peak=max(block,key=lambda r:float(r['abs_V']))
                mos.append(dict(common,**peak))
        out['reset_max_V']={r['pair']:float(r['abs_V']) for r in mos if r['window']=='reset'}
    return out,beats,obs,[dict(common,**r) for r in q],mos


def timing(direct,late):
    assert len(direct)==len(late)
    rise=col(late,'clk_eval_ps')-col(direct,'clk_eval_ps')
    fall=rise+col(late,'high_ps')-col(direct,'high_ps')
    return {k:dict(min=float(min(v)),median=float(np.median(v)),max=float(max(v)),
                   worst_abs_error=float(max(abs(v-250)))) for k,v in [('rise_ps',rise),('fall_ps',fall)]}


def probe_check(root,out):
    folder=root/'ss_probe_stock_0'
    coarse=root/'ss_fft_stock_0'
    data=json.loads((folder/'summary.json').read_text())
    meta=data['run']
    assert (meta['maxstep_ps'],meta['reltol'],meta['n'],meta['tone_n'])==(10,.0001,7,64)
    assert (meta['a_sha256'],meta['b_sha256'],meta['variant_sha256'])==(
            bench.A_SHA,bench.bc.B_HASH,bench.base.EXPECTED)
    fine=read(folder/'probe.csv')
    low=read(coarse/'gate.csv')[:7]
    fine_words=col(read(folder/'samples.csv'),'code')
    coarse_words=col(read(coarse/'samples.csv')[:7],'code')
    bits=read(folder/'beats.csv')
    old=read(coarse/'beats.csv')[:56]
    assert len(fine)==7 and len(bits)==56 and data['capture_ok'] and not meta['counts'][0]
    for j,(a,b) in enumerate(zip(low,fine)):
        assert a['side']==b['low_side'] and int(b['frame'])==j
        b.update(original_code=int(coarse_words[j]),fine_code=int(fine_words[j]),
                 original_gate_fall_ns=a['vg_off_ns'],original_top_motion_mV=a['dtop_mV'])
    write(out/'abc_probe.csv',fine)
    write(out/'abc_probe_trace.csv',read(folder/'probe_trace.csv'))
    return dict(run=meta,timing_ok=data['capture_ok'],points=data['points'],
                sr_differences=int(np.sum(col(bits,'sr')!=col(old,'sr'))),
                word_differences=int(np.sum(fine_words!=coarse_words)),
                max_D7_pre_delta_mV=max(abs(col(bits[::8],'pre_mV')-col(old[::8],'pre_mV'))),
                max_gate_cross_delta_ps=max(abs(col(fine,'first_vg_below_0p9_ns')-col(low,'vg_off_ns')))*1000)


def collect(root,out,partial):
    out.mkdir(parents=True,exist_ok=True)
    runs,beats,obs,stress,mos,shifts,tracks,gates,profiles=[],[],[],[],[],[],[],[],[]
    for case,kind in TESTS:
        for tag in BASE:
            paired={}
            for delay in (0,250):
                d=root/'{}_{}_{}_{}'.format(case,kind,tag,delay)
                if partial and not (d/'summary.json').exists():
                    continue
                info,e,o,r,m=audit(root,case,kind,tag,delay)
                runs.append(info)
                paired[delay]=e
                beats.extend(e)
                obs.extend(o)
                if kind=='stress':
                    stress.extend(r)
                    mos.extend(m)
                    if delay==0:
                        traces=read(d/'reset_trace.csv')
                        for v in traces:
                            if v['frame']=='0':
                                profiles.append(dict(case=case,driver=tag,**v))
                elif delay==0 and (not partial or (d/'track.csv').exists()):
                    track=read(d/'track.csv')
                    assert len(track)==209
                    v=info['analog']['hold_diff_V']
                    assert abs(float(track[-1]['SFDR_dB'])-v['SFDR_dB'])<1e-5
                    tracks.extend(dict(case=case,driver=tag,**t) for t in track)
                    if not partial or (d/'gate.csv').is_file():
                        raw=read(d/'gate.csv')
                        assert len(raw)==64
                        gates.extend(dict(case=case,driver=tag,**t) for t in raw)
                print(d.name,info['capture_ok'],info['polarity_diffs'],round(info['q1_max_V'],5),
                      round(info['total_uW'],2), 'adc',round(info['adc']['ENOB'],4) if kind=='fft'
                      else (info['endpoint_codes'],info['full7_count'],round(info['max_end_mV'],3)))
            if len(paired)==2:
                shifts.append(dict(case=case,kind=kind,driver=tag,**timing(paired[0],paired[250])))
    if not partial:
        assert len(runs)==16 and len(shifts)==8 and len(gates)==256
        assert all(r['full7_count']==4 for r in runs if r['kind']=='stress')
    result=dict(order='WO-C-12',simulator='Spectre APS',runs=runs,eval_shift=shifts,
                coverage=dict(runs=len(runs),errors=sum(i['run']['counts'][0] for i in runs),
                              warnings=sum(i['run']['counts'][1] for i in runs),beats=len(beats),
                              frames=len(obs),word_errors=sum(i['bad_words'] for i in runs),
                              phase_errors=sum(i['phase_errors'] for i in runs)))
    if not partial or ((root/'ss_probe_stock_0/probe.csv').exists() and (root/'ss_fft_stock_0/gate.csv').exists()):
        result['precision_check']=probe_check(root,out)
    result['method']=dict(
        stimulus='1.8 V supplies, 99% FS differential, VCM 0.9 V, 29/64 bin for FFT',
        phase='0 ps uses original NOR; +250 ps shifts both inputs of an equal NOR. Unloaded shadow on a separate rail maintains SMP gate fanout.',
        power='AVDD + DVDD + VREF only; excludes PRE/CLK, ideal delay, inputs and shadow supply',
        stress='SS MOS and MOM at 85 C, ss = tt_mim, sshi = ss_mim, original MIM geometry',
        sign='SR at clock rise vs top-plate sign 300 ps before clock fall. Not a digital error count.',
        hold='D7 pre at 19.7 ns. Some bootstrap gates are still high. Not a guaranteed open switch.',
        analog='fit removes offset, gain and phase for residual only; all FFT calculations use measured values',
        harmonics='dBc; null for zero amplitude. Offline ideal quantizer and fine rerun excluded from main results.')
    (out/'abc_metrics.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    for name,items in [('beats',beats),('samples',obs),('reset',stress),('mos_peaks',mos),
                       ('tracking',tracks),('gate',gates),('reset_trace',profiles)]:
        write(out/('abc_'+name+'.csv'),items)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--partial',action='store_true')
    args=parser.parse_args()
    collect(args.runs,args.out,args.partial)
