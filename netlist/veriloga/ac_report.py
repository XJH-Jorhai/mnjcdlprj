#!/usr/bin/env python3
"""Publish small auditable tables, never decks or raw simulation directories."""
from pathlib import Path
from argparse import ArgumentParser
import json
import csv
import numpy as np

import driver_metrics as dm
from ac_verify import abc, opt, TAG
from ac_ladder import ladder
from ac_linearity import transitions
from ac_matrix import plan


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def result(folder):
    return json.loads((folder/'result.json').read_text())


def fmt(val):
    if val=='' or val is None:return ''
    try:return '%.10g'%float(val)
    except ValueError:return val


def write(p,data):
    with p.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=data[0],lineterminator='\n')
        writer.writeheader()
        for item in data:
            writer.writerow({k:fmt(v) for k,v in item.items()})


def vals(data,k):
    return [float(r[k]) for r in data if r[k]!='']


def lim(data,k,fun=max):
    x=vals(data,k)
    return fun(x) if len(x)==len(data) else None


def brief(data):
    return dict(n=len(data),min_lead_ps=lim(data,'lead_ps',min),min_slack_ps=lim(data,'slack_ps',min),
                min_window_ps=lim(data,'window_ps',min),max_ready_ps=lim(data,'ready_ps'),
                min_pre_cm_mV=lim(data,'pre_cm_V',min)*1000,min_active_cm_mV=lim(data,'cm_min_V',min)*1000,
                max_active_cm_mV=lim(data,'cm_max_V')*1000,peak_abs_mV=max(map(abs,vals(data,'peak_mV'))),
                pre_sign_diff=int(sum(vals(data,'polarity_diff'))),
                eval_sign_diff=sum((float(r['eval_mV'])>=0)!=bool(int(r['sr'])) for r in data))


def calibrate(beats,info,ref):
    """Re-evaluate only setup and lane-specific CKQ using matched VDD and temperature."""
    m=info['run']
    assert ref['vdd_V']==m['vdd'] and ref['temperature_C']==m['temperature_C']
    assert ref['corner']==m['corner'] and ref['c_sha256']==m['c_sha256']
    for r in beats:
        bit=int(r['bit'])
        refword=170 if bit%2==int(r['sr']) else 85
        failures=set(r['faults'].split('|'))-{'','ckq_delay','setup'}
        setup=ref['lead_ps']['xp_xn' if bit else 'word0']
        r['setup_ps']=setup
        r['window_ps']=(float(r['clk_ns'])-float(r['eval_ns']))*1000-setup
        if r['lead_ps']!='':
            r['slack_ps']=float(r['lead_ps'])-setup
            if r['slack_ps']<0:failures.add('setup')
        if r['ckq_ps']!='':
            r['ckq_ratio']=float(r['ckq_ps'])/ref['early_ck2q_ps']['%d:%d'%(refword,bit)]
            if r['ckq_ratio']>1.1:failures.add('ckq_delay')
        r['faults']='|'.join(sorted(failures))
    info['all']['faults']=sum(bool(r['faults']) for r in beats)
    info['capture_ok']=not (info['bad_frames'] or any(info['phase_errors'].values()) or info['all']['faults'])


def load_main(p,folder,table,receiver=None):
    info=result(folder)
    m=info['run']
    assert m['c_sha256']==abc.base.EXPECTED and m['b_sha256']==abc.bc.B_HASH
    assert m['variant_sha256']==m['driver_sha256'] and m['shift_mode']=='direct'
    assert m['a_sha256']==opt.digest(opt.resized(opt.WIDTHS['base' if p.startswith('orig_') else TAG]))
    assert m['bsim4']==1219 and m['exit_code']==m['counts'][0]==0
    assert m['fs_Hz']==1e7 and m['f_clk_Hz']==1e8 and m['warm']==2
    tag=m['driver_tag']
    assert tag in p
    table['jobs'].append(dict(run=p,corner=m['corner'],MIM=m['mim'],vdd=m.get('vdd',1.8),
        temperature_C=m['temperature_C'],rref_ohm=m.get('rref_ohm',0),driver=tag,
        n=m['n'],warm=m['warm'],maxstep_ps=m['maxstep_ps'],reltol=m['reltol'],steps=m['steps'],
        points=info['points'],bsim4=m['bsim4'],exit_code=m['exit_code'],errors=m['counts'][0],
        warnings=m['counts'][1],notices=m['counts'][2],ids='|'.join(m['warnings']),
        a_sha256=m['a_sha256'],driver_sha256=m['variant_sha256'],deck_sha256=m['netlist_sha256']))
    if 'ramp' in p or '_edges_' in p:return info
    samples=read(folder/'samples.csv')
    beats=read(folder/'beats.csv')
    original_faults=info['all']['faults']
    if receiver is not None:calibrate(beats,info,receiver)
    assert len(samples)==m['n'] and len(beats)==m['n']*8
    for j,s in enumerate(samples):
        rows=beats[j*8:j*8+8]
        assert int(s['code'])==info['codes'][j]
        assert [int(x['bit']) for x in rows]==list(range(7,-1,-1))
        assert sum(int(r['sr'])<<int(r['bit']) for r in rows)==int(s['from_sr'])
        table['words'].append(dict(run=p,frame=j,code=s['code'],sr=s['from_sr'],
                                   held_code=s['from_held'] if m.get('vdd',1.8)==1.8 else '',
                                   D7_pre_mV=rows[0]['pre_mV'],faults=s['faults']))
    keys=('frame bit eval_ns clk_ns pre_cm_V cm_eval_V cm_min_V cm_max_V pre_mV eval_mV sr '
          'polarity_diff peak_mV bp_at_peak_mV end_mV raw_ps ready_ps lead_ps setup_ps '
          'window_ps slack_ps ckq_ps ckq_ratio faults').split()
    for r in beats:
        table['timing'].append(dict(run=p,**{k:r[k] for k in keys}))
    group=dict(codes=info['codes'],phase_errors=sum(info['phase_errors'].values()),
               mismatched_words=info['mismatched_words'],receiver_fault_beats=info['all']['faults'],
               calibration_V=receiver['vdd_V'] if receiver else 1.8,
               original_1p8V_fault_beats=original_faults,
               max_ckq_ratio=max(vals(beats,'ckq_ratio'),default=None),
               fault_types=sorted(set(s for r in beats for s in r['faults'].split('|') if s)),
               frame_issues=info['bad_frames'],capture_screen=info['capture_ok'],all=brief(beats),
               D7=brief(beats[::8]),D0=brief(beats[7::8]))
    if 'fft' in info:
        f=dm.compute_fft_metrics(info['codes'],m['fs_Hz'],m['m'],'rect')
        for k in ('ENOB','SNDR_dB','SFDR_dB'):
            assert abs(info['fft'][k]-f[k])<1e-6
        w=info['total_uW']*1e6/m['fs_Hz']/2**f['ENOB']
        assert abs(w-info['fft']['Walden_pJ'])<1e-7
        errs=[int(r['code'])-int(r['from_held']) for r in samples]
        group.update(fft=info['fft'],power_uW=info['power_uW'],total_uW=info['total_uW'],
                     held_diff=sum(e!=0 for e in errs),max_abs_held_diff=max(map(abs,errs)),
                     dynamic_pass=bool(f['ENOB']>=7.6 and f['SNDR_dB']>=47.5 and f['SFDR_dB']>=55
                                       and info['total_uW']<1200 and w<.6 and info['capture_ok']))
    if m['kind']=='focus':
        group['input_lsb']=m['input_lsb']
    if m['kind']=='stress':
        rst=read(folder/'reset.csv')
        for r in rst:table['reset'].append(dict(run=p,**r))
        group['reset']=reset_summary(rst,m.get('vdd',1.8))
        worst={}
        for r in read(folder/'mos.csv'):
            key=(r['window'],r['device'],r['pair'])
            if key not in worst or abs(float(r['voltage_V']))>abs(float(worst[key]['voltage_V'])):
                worst[key]=r
        assert len(worst)==2*14*6
        table['stress'].extend(dict(run=p,**r) for r in worst.values())
        # The four full-scale comparisons, all seven switches in the active bank.
        # Detailed event times for every frame and supply remain in timing.csv.
        if p.split('_')[0] in ('hi','orig') and p.endswith('_r0'):
            for r in read(folder/'capture.csv'):
                if int(r['frame'])!=0:continue
                keys=('frame t_ps clk smp pre Xsar.cdac_rst eval vtop_p vtop_n Xswp.VG Xswn.VG '
                      'Xcmp.raw_p Xcmp.raw_n outp outn sp6 sn6 d0 bpp6 bpp5 bpp4 bpp3 bpp2 bpp1 bpp0')
                table['windows'].append(dict(run=p,**{k:r[k] for k in keys.split()}))
    return group


def reset_summary(rows,v):
    # Evaluate per side first, then over the four input histories.
    s=dict(frames=len(rows),full7=int(sum(vals(rows,'full7'))),
           min_ref_V=lim(rows,'min_ref_V',min),max_ref_V=lim(rows,'max_ref_V'),
           above1p98_ps=lim(rows,'above1p98_ps'),peak_V=lim(rows,'peak_V'),
           min_window_ps=lim(rows,'window_ps',min),peak_source_mA=lim(rows,'peak_source_mA'),
           reset_all7_ps=lim(rows,'all7_ps'),both_banks_7mV_ps=lim(rows,'both_banks_7mV_ps'),
           misses=sum(not r['all7_ps'] for r in rows),
           sag_mV=(v-lim(rows,'min_ref_V',min))*1000)
    for k in ('ref','smp'):
        for why in ('vin','final'):
            col=[r[k+'_'+side+'_'+why+'_ps'] for r in rows for side in 'pn']
            s[k+'_'+why+'_ps']=max(map(float,col)) if all(col) else None
            s[k+'_'+why+'_miss_sides']=sum(not x for x in col)
        s[k+'_side_mV']=max(abs(float(r[k+'_'+side+'_err_mV'])) for r in rows for side in 'pn')
        s[k+'_diff_mV']=max(map(abs,vals(rows,k+'_diff_err_mV')))
    s['min_vin_margin_ps']=min(float(r['window_ps'])-float(r['smp_'+side+'_vin_ps'])
                               for r in rows for side in 'pn') if s['smp_vin_ps'] is not None else None
    s['hold_diff_mV']=max(map(abs,vals(rows,'hold_diff_mV')))
    return s


def publish(root,out,partial=False):
    out.mkdir(parents=True,exist_ok=True)
    table={k:[] for k in ['jobs','words','timing','reset','stress','windows','ramp','transitions','interface']}
    d=root/'derived'
    jobs=['orig_reset_'+driver+'_r0' for driver in ['stock','M20']]
    jobs+=['%s_%s_%s_r%d%s'%(c,m,h,r,x) for c,m,h,r,levels,x in plan()]
    jobs+=sorted(p.name for p in d.glob('*_edges_*_extra*'))
    results,static,ports,receiver={},{},{},{}
    for case in ['lv','hv']:
        fn=root/'receiver'/(case+'.json')
        if partial and not fn.is_file():continue
        receiver[case]=json.loads(fn.read_text())
    for name in jobs:
        folder=d/name
        if partial and not (folder/'result.json').is_file():continue
        data=load_main(name,folder,table,receiver.get(name[:2]))
        if '_ramp_' in name or '_edges_' in name:
            chunk=read(folder/'ramp.csv')
            assert len(chunk)==data['run']['n']
            table['ramp'].extend(dict(corner=name[:2],run=name,**r) for r in chunk)
        else:results[name]=data
    for driver in ['stock','M20']:
        name='hi_reset_'+driver+'_r0_fine'
        folder=root/'fine'/'results'/name
        if not partial or (folder/'result.json').exists():
            results[name]=load_main(name,folder,table)
        name='ss_focus_'+driver+'_r0_tight'
        folder=root/'boundary'/'results'/name
        if not partial or (folder/'result.json').exists():
            results[name]=load_main(name,folder,table)
    for co in ['tt','ss','ff']:
        curve=[r for r in table['ramp'] if r['corner']==co]
        if partial and len(curve)<len(ladder()):continue
        # CSV serialization can round a binary coordinate by a final ulp.
        nominal=[float(r['x_lsb']) for r in curve if '_ramp_' in r['run']]
        assert len(nominal)==len(ladder()) and np.allclose(nominal,ladder(),rtol=0,atol=1e-10)
        curve.sort(key=lambda x:float(x['x_lsb']))
        static[co],widths=transitions(curve)
        table['transitions'].extend(dict(corner=co,**r) for r in widths)
    for co in ['tt','ss']:
        for kind in ['sense','replay']:
            tag=co+'_'+kind
            folder=root/'ports'/'results'/tag
            if partial and not (folder/'result.json').is_file():continue
            info=result(folder)
            m=info['run']
            assert m['replay']==(kind=='replay') and m['b_sha256']==abc.bc.B_HASH
            assert m['bsim4']==1219 and m['exit_code']==m['counts'][0]==0
            assert m['a_sha256']==opt.digest(opt.resized(opt.WIDTHS[TAG]))
            assert m['driver_sha256']==abc.base.EXPECTED
            ports[tag]=dict(spectre={k:m[k] for k in ['bsim4','steps','counts','exit_code','netlist_sha256']},
                            codes=info['codes'],capture=info['capture_ok'])
            rows=read(folder/'interface.csv')
            assert len(rows)==40
            for r in rows:
                # In replay the comparator sees the separate fixed-bottom test
                # array. The real inverter outputs on the inactive side do not
                # contribute to its bottom-plate charge.
                if m['replay']:r['bp_at_peak_mV']='0'
                table['interface'].append({k:r[k] for k in (
                    'case replay frame command code bit pre_mV pre_cm_V eval_mV cm_eval_V cm_min_V '
                    'peak_mV bp_at_peak_mV end_mV peak_at_ps max_delta_Q_fC end_delta_Q_fC sr '
                    'ready_ps lead_ps slack_ps faults').split()})
    cinp=root/'pair'/'pair.json'
    pair=[] if partial and not cinp.exists() else json.loads(cinp.read_text())
    cap=json.loads((root/'cap'/'measurements.json').read_text())
    for run in cap:
        assert all(abs(run[k+'_fF']-128*run['Cu_fF'])<.01 for k in ('Cp','Cn'))
    for folder in sorted((root/'opening').glob('*_r0')):
        peaks=read(folder/'peaks.csv')
        main=[abs(float(r['voltage_V'])) for r in table['stress'] if r['run']==folder.name
              and r['device']=='MAIN_NMOS' and r['pair']=='GS' and r['window']=='frame']
        assert len(main)==1 and abs(main[0]-max(abs(float(r['vgs_V'])) for r in peaks))<1e-7
        table.setdefault('opening_peaks',[]).extend(peaks)
        # Only the positive full-code repeat for the review overlay.
        if folder.name in ('hi_reset_stock_r0','hi_reset_M20_r0','orig_reset_stock_r0'):
            table.setdefault('opening',[]).extend(r for r in read(folder/'opening.csv')
                                                 if r['frame']=='0' and r['side']=='p')
    status=[r['counts'] for r in cap]+[r['spectre']['counts'] for r in pair+list(ports.values())]
    status.extend(r['counts'] for r in receiver.values())
    status.extend([int(r[k]) for k in ('errors','warnings','notices')] for r in table['jobs'])
    counts=dict(circuits=len(status),errors=sum(x[0] for x in status),warnings=sum(x[1] for x in status),
                notices=sum(x[2] for x in status),main_runs=len(table['jobs']),
                detailed_beats=len(table['timing']),strobe_frames=len(table['ramp']))
    if not partial:
        assert len(pair)==6 and len(cap)==6 and len(ports)==4 and len(receiver)==2 and not counts['errors']
        assert len(table['jobs'])==len(jobs)+4 and len(results)==28
        assert len(table['opening_peaks'])==64
    for key,data in table.items():
        if data:write(out/(key+'.csv'),data)
    bundle=dict(candidate=TAG,source_a_sha256=abc.A_SHA,candidate_sha256=opt.digest(opt.resized(opt.WIDTHS[TAG])),
        h2b_sha256=abc.bc.B_HASH,source_c_sha256=abc.base.EXPECTED,
        fs_Hz=10000000,fft=dict(n=64,m=29,fin_Hz=4531250,warm=2,window='rect'),
        counts=counts,drivers_um={k:abc.ds.widths(k) for k in ('stock','M20')},arrays=cap,
        comparator_capacitance=pair,diagnostics=ports,receiver=receiver,closed_loop=results,static=static)
    (out/'metrics.json').write_bytes((json.dumps(bundle,indent=2,allow_nan=False)+'\n').encode('utf-8'))
    print(counts)
    for co,item in static.items():
        print(co,item['screen'],item['missing'],item.get('DNL'),item.get('INL'))


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--partial',action='store_true',help='Only for reviewing unfinished jobs in a scratch directory')
    a=p.parse_args()
    publish(a.results,a.out,a.partial)
