#!/usr/bin/env python3
"""WO-C-12. Build a private real W6/MIM + H2b + SAR deck and run Spectre APS."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

import driver_sweep as ds
import run_bc as bc
import run_closedloop as base

HERE = Path(__file__).resolve().parent
A = HERE.parent / 'role_a' / 'role_a_subckts.scs'
A_SHA = 'e21b794b5c365d64890d0a490d4c6908ece136280e175a8d7cb34f1ccadfcb6a'
# (MOS + MOM, MIM). Keep SS with typical MIM separate from high C.
CASES = {'tt': ('tt', 'tt'), 'ss': ('ss', 'tt'), 'sshi': ('ss', 'ss'), 'ff': ('ff', 'tt')}


def replace(s, original, new):
    base.require(s.count(original) == 1, 'Unexpected frozen deck: '+original)
    return s.replace(original, new)


def prepare(r, tag, case, delay, kind, models=None, step=None, clock_only=False):
    co, mim = CASES[case]
    stress = kind == 'stress'
    # Two repeated frames at each rail and two reversals in the measured window.
    seq = ds.STEPS[:6] if stress else None
    n = {'smoke': 1, 'stress': 4, 'fft': 64, 'low': 64, 'probe': 7}[kind]
    m = 3 if kind == 'low' else 29
    step = step or (10 if kind in ('stress', 'probe') else 60)
    args = SimpleNamespace(corner=co, mom=co, test='fft', models=models,
        b_netlist=bc.B, b_sha256=bc.B_HASH, fs=1e7, step_ps=step, cu=35.6e-15,
        n=n, m=m, fine=step <= 20, isolate=False, stiff_bp=False,
        prefix_frames=n if n < 64 else None, tone_n=64)
    bsha = bc.prepare(args, r)
    driver_hash = ds.include_driver(r, tag)
    a = A.read_bytes().replace(b'\r\n', b'\n')
    base.require(hashlib.sha256(a).hexdigest() == A_SHA, 'A revision changed')
    (r/'a.scs').write_bytes(a)
    deck = r / 'bench.scs'
    s = deck.read_text()
    model = Path(base.find_models(models, co)[0].split('"')[1]).parent/'cor_mim.scs'
    base.require(model.is_file(), 'missing MIM sections')
    hv = model.parent / 'cor_3v.scs'
    base.require(hv.is_file(), 'missing 3.3 V reset device')
    s = replace(s, 'ahdl_include "sw_ideal.va"', '')
    s = replace(s, 'include "h2b.scs"', 'include "{}" section={}_3v\ninclude "h2b.scs"'.format(hv, co))
    s = replace(s, 'include "h2b.scs"', 'include "{}" section={}_mim\ninclude "a.scs"\ninclude "h2b.scs"'.format(model, mim))
    # Static PRE source in the bench, based on A's non-overlap schedule in a 100 ns frame.
    s = replace(s, 'VA (avdd 0)', 'Vpre (pre agnd) vsource type=pulse val0=0 val1=vfs delay=17n rise=500p fall=500p width=75.5n period=ts\nVA (avdd 0)')
    for k in 'pn':
        old = 'Xsw{} (vi{} vtop_{} smp avdd agnd) bootstrapped_sw'.format(k,k,k)
        s = replace(s, old, 'Xsw{} (vi{} vtop_{} pre smp avdd agnd) bootstrap_sw_a'.format(k,k,k))
    s, count = re.subn(r'(?m)^C[pn](?:[0-6]|term) .* capacitor .*\n', '', s)
    base.require(count == 16, 'unexpected ideal array')
    pins = ' '.join('bp{}{}'.format(k, b) for k in 'pn' for b in range(6,-1,-1))
    s = replace(s, '// Per side: 64 + 32 + 16 + 8 + 4 + 2 + 1 switched units, one fixed unit.',
                'Xarray (vtop_p vtop_n {} vref) cdac_array_diff'.format(pins))
    if delay:
        # Phase-shift both NOR inputs only on the H2b evaluation path. In the
        # clock-only diagnostic unshifted SMP can truncate the final pulse.
        c = r/'role_c_export.scs'
        if clock_only:
            q = replace(c.read_text(), 'Xeval (smp clk eval dvdd dgnd) nor2',
                        'Xeval (smp clk_eval eval dvdd dgnd) nor2')
            q = replace(q, 'subckt sar_logic_8b_sync (clk rst', 'subckt sar_logic_8b_sync (clk clk_eval rst')
            c.write_text(q)
            s = replace(s, 'Xsar (clk rst', 'Xsar (clk clk_eval rst')
        else:
            # Keep the original NOR as an SMP fanout replica, metered separately.
            # An identical NOR drives the real H2b gates, directly, at the shifted phase.
            # The ideal test delay is external to every design block.
            q = replace(c.read_text(), 'Xeval (smp clk eval dvdd dgnd) nor2',
                        'Xeval (smp clk eval shadow_vdd dgnd) nor2')
            q = replace(q, 'subckt sar_logic_8b_sync (clk rst', 'subckt sar_logic_8b_sync (clk shadow_vdd rst')
            c.write_text(q)
            s = replace(s, 'Xsar (clk rst outp outn smp eval ', 'Xsar (clk shadow_vdd rst outp outn smp eval_monitor ')
            (r/'transport.va').write_text(
                '`include "disciplines.vams"\nmodule abc_shift(i,o,g);\n'
                'input i; output o; inout g; electrical i,o,g;\n'
                'analog V(o,g) <+ absdelay(V(i,g),250p);\nendmodule\n')
            s = replace(s, 'include "role_c_export.scs"',
                        'include "role_c_export.scs"\nahdl_include "transport.va"')
            s += ('\nVshadow (shadow_vdd 0) vsource dc=vfs\n'
                  'Xshift (smp smp_eval dgnd) abc_shift\n'
                  'Xnor (smp_eval clk_eval eval dvdd dgnd) nor2\n'
                  'save smp_eval clk_eval eval_monitor Vshadow:p\n')
        clk = next(l for l in s.splitlines() if l.startswith('Vclock '))
        shifted = clk.replace('Vclock (clk ', 'Vshift (clk_eval ').replace('delay=(tclk-edge)/2', 'delay=(tclk-edge)/2+250p')
        s = replace(s, clk, clk+'\n'+shifted)
    if seq:
        s = base.replace_block(s, 'STIMULUS', ds.stimulus(seq))
    s += '\nsave pre Vpre:p Xswp.VG Xswn.VG\n'
    if kind == 'probe':
        s += 'save VIP:p VIN:p\n'
    if stress or kind in ('smoke','probe'):
        for k in 'pn':
            s += 'save '+' '.join('Xsw'+k+'.'+p for p in ['X_RST','X_P','CB_BOT','CB_TOP','PUMP_A','PUMP_B','pre_b'])+'\n'
    s = re.sub(r'(?m)^// 8-bit differential.*\n// Run run_closedloop.*', '// WO-C-12 independent ABC transient', s)
    base.require('_ideal.va' not in s and 'bootstrapped_sw' not in s and
                 'comp_ideal' not in s and s.count(' cdac_drv_7b\n') == 2, 'ideal block remains')
    deck.write_text(s)
    return dict(mode='mixed', test='fft', driver_tag=tag, condition=case, corner=co, mom=co,
        mim=mim, temperature_C=base.TEMPERATURE[co], fs_Hz=1e7, f_clk_Hz=1e8, n=n, m=0 if seq else m,
        tone_n=64, fin_Hz=0 if seq else m*1e7/64, warm=base.WARM, maxstep_ps=step,
        reltol=1e-4 if args.fine else 5e-4, b_sha256=bsha, c_sha256=base.EXPECTED, a_sha256=A_SHA,
        driver_sha256=driver_hash, variant_sha256=hashlib.sha256((r/'role_c_export.scs').read_bytes()).hexdigest(),
        delay_ps=delay, shift_mode=('clock' if clock_only else 'both') if delay else 'direct',
        engine='Spectre APS', kind=kind, vectors=None, widths_um=ds.widths(tag), stimulus_V=seq)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('case',choices=CASES)
    p.add_argument('kind',choices=['smoke','probe','fft','low','stress'])
    p.add_argument('driver',choices=['stock','M20'])
    p.add_argument('delay',type=int,choices=[0,250])
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--step',type=int)
    p.add_argument('--threads',type=int,default=1)
    p.add_argument('--clock-only',action='store_true',help='diagnostic: do not shift the enable mask')
    p.add_argument('--models',default=os.environ.get('SAR_MODELS'))
    args=p.parse_args()
    os.umask(0o077)
    r=args.out.resolve()/('{}_{}_{}_{}'.format(args.case,args.kind,args.driver,args.delay))
    r.mkdir(parents=True)
    info=prepare(r,args.driver,args.case,args.delay,args.kind,args.models,args.step,args.clock_only)
    info.update(ds.simulate(r,args.threads))
    (r/'run.json').write_text(json.dumps(info,indent=2)+'\n')
    base.require(info['bsim4']==1219 + 4*(info['shift_mode']=='both'), 'unexpected device count')
if __name__=='__main__':
    main()
