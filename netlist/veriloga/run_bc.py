#!/usr/bin/env python3
"""Isolated, repeatable H2b + C Spectre runs. See BC_README.md."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import run_closedloop as base

HERE = Path(__file__).resolve().parent
B = HERE.parent / "role_b" / "oa_subckts_20261227.scs"
B_HASH = "7c85fdc637ab1fa5260730fa2b387b9b77dfd10e9916f7dd3c6d4b0a6b5ab01b"
# Alternation, both directions on D7 and D0, repeated decisions and both rails.
VECTORS = [(code, mv) for mv in (2., .5, .1) for code in (170, 170, 255, 85, 85, 0)]


def drive(args):
    """Independent comparator input. Both real driver banks retain their floating arrays."""
    waves = [[], []]
    for f, (code, mv) in enumerate([(0, 2.)]*base.WARM + VECTORS):
        for j in range(8):
            cm = .9/(2**j)
            delta = mv*.0005*(1 if code & (128 >> j) else -1)
            t = (f + .2 + .1*j)/args.fs
            for wave, v in zip(waves, (cm+delta, cm-delta)):
                if not wave:
                    wave.append((0, v))
                wave.extend([(t-.039/args.fs, wave[-1][1]), (t-.035/args.fs, v)])
    lines = []
    for k, wave in zip("pn", waves):
        data = " ".join("{:.15g} {:.12g}".format(*pair) for pair in wave)
        name = "src_"+k if args.test == "kick" else "cmp_"+k
        lines.append("Vsig{} ({} agnd) vsource type=pwl wave=[{}]".format(k, name, data))
        if args.test == "kick":
            lines += ["Xiso{0} (src_{0} cmp_{0} gate avdd agnd) bootstrapped_sw ron=5".format(k),
                      "Ctest{} (cmp_{} agnd) capacitor c=2.56p".format(k, k)]
    if args.test == "kick":
        # Closing edge 1 ns after capture, open 1 ns before the next evaluation at 10 MS/s.
        lines.append("Vgate (gate agnd) vsource type=pulse val0=0 val1=vfs delay=0.595*tclk "
                     "rise=0.01*tclk fall=0.01*tclk width=0.29*tclk period=tclk")
    return "\n".join(lines)


def prepare(args, run):
    args.mode, args.ramp, args.stress = "mixed", False, False
    base.prepare(args, run)
    path = run/"bench.scs"
    circuit = path.read_text()
    native = args.b_netlist.read_bytes().replace(b"\r\n", b"\n")
    digest = hashlib.sha256(native).hexdigest()
    base.require(digest == args.b_sha256.lower(), "B netlist revision mismatch, check --b-sha256")
    base.require(re.search(rb"(?m)^subckt\s+strong_arm_comp_buf\s+agnd\s+avdd\s+eval\s+outn\s+outp\s+vin\s+vip\s*$",
                           native), "Unexpected B port order")
    (run/"h2b.scs").write_bytes(native)
    (run/"comp_ideal.va").unlink()  # private copy made by base.prepare
    root = Path(base.find_models(args.models, args.corner)[0].split('"')[1]).parent
    mom = root/"cor_fmom.scs"
    base.require(mom.is_file(), "Missing MOM corner file")
    circuit = circuit.replace('ahdl_include "comp_ideal.va"\n', "")
    circuit = circuit.replace('include "role_c_export.scs"',
                              'include "{}" section={}_fmom\ninclude "h2b.scs"\n'.format(mom, args.mom)
                              + 'include "role_c_export.scs"')
    prefix = "vtop" if args.test == "fft" else "cmp"
    if args.isolate:
        prefix = "sense"
        circuit += ("\nEpos (sense_p agnd vtop_p agnd) vcvs gain=1\n"
                    "Eneg (sense_n agnd vtop_n agnd) vcvs gain=1\n")
    if args.stiff_bp:
        # Isolate the real inverter outputs only for the bottom-plate control.
        # This changes loading and settling as well as impedance, so it cannot
        # qualify a design change or be used for FFT or power sign-off.
        for side in "pn":
            for k in range(7):
                node = "bp{}{}".format(side, k)
                pair = "(vtop_{} {})".format(side, node)
                base.require(circuit.count(pair) == 1, "Unknown CDAC topology")
                circuit = circuit.replace(pair, "(vtop_{} z_{})".format(side, node))
                circuit += "\nE{0} (z_{0} agnd {0} agnd) vcvs gain=1\n".format(node)
    if args.prefix_frames:
        circuit = circuit.replace("fin=fs*mfft/nfft", "fin=fs*mfft/{}".format(args.tone_n))
    replacement = ("Vprobe (eval eval_in) vsource dc=0\n"
                   "Xcmp (agnd avdd eval_in outn outp {0}_n {0}_p) strong_arm_comp_buf".format(prefix))
    if args.test != "fft":
        circuit = base.replace_block(circuit, "STIMULUS",
                                     "VIP (vip agnd) vsource dc=vcm\nVIN (vin agnd) vsource dc=vcm")
        replacement += "\n" + drive(args) + "\nsave cmp_p cmp_n"
    circuit, changed = re.subn(r"(?m)^Xcmp .* strong_arm_comp$", lambda _: replacement, circuit)
    base.require(changed == 1 and 'include "h2b.scs"' in circuit and 'comp_ideal' not in circuit,
                 "Comparator substitution failed")
    circuit += "\nsave Vprobe:p Xcmp.raw_p Xcmp.raw_n\n"
    path.write_text(circuit)
    return digest


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("test", choices=["direct", "kick", "fft"])
    ap.add_argument("--corner", choices=sorted(base.TEMPERATURE), default="tt")
    ap.add_argument("--mom", choices=sorted(base.TEMPERATURE), help="Defaults to the MOS corner")
    ap.add_argument("--models", default=os.environ.get("SAR_MODELS"))
    ap.add_argument("--b-netlist", type=Path, default=B)
    ap.add_argument("--b-sha256", default=B_HASH)
    ap.add_argument("--cu", type=base.capacitance, default="35.60f")
    ap.add_argument("--fs", type=float, choices=[5e6, 10e6], default=10e6)
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--m", type=int, default=29)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--fine", action="store_true")
    ap.add_argument("--prefix-frames", type=int, help="Diagnostic only. Keep the original tone frequency")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--isolate", action="store_true", help="Diagnostic only. Ideal unity buffers before B")
    group.add_argument("--stiff-bp", action="store_true", help="Diagnostic only. Unity buffers on CDAC bottoms")
    ap.add_argument("--simulate-only", action="store_true")
    ap.add_argument("--output", type=Path, default=Path.home()/"sar_runs")
    args = ap.parse_args()
    args.mom = args.mom or args.corner
    if args.test == "fft":
        base.require(args.n >= 8 and 0 < 2*args.m < args.n and math.gcd(args.n, args.m) == 1,
                     "Expected a coherent tone below Nyquist")
        args.tone_n = args.n
        if args.prefix_frames is not None:
            base.require(0 < args.prefix_frames < args.n, "Invalid diagnostic length")
            args.n = args.prefix_frames
    else:
        base.require(not args.isolate and not args.stiff_bp and not args.prefix_frames, "Diagnostics require the fft test")
        args.n, args.m = len(VECTORS), 0
        args.tone_n = args.n
    args.step_ps = 10 if args.fine else (80 if args.test == "fft" else 30)
    exe = shutil.which("spectre")
    base.require(exe and args.threads > 0, "Check Spectre PATH and thread count")
    os.umask(0o077)
    root = args.output.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="bc_{}_{}_{}_".format(args.test, args.corner, args.m),
                                dir=str(root)))
    print("WORK=" + str(run), flush=True)
    digest = prepare(args, run)
    cmd = [exe, "-64", "bench.scs", "-format", "psfascii", "-raw", "psf", "+log", "spectre.log",
           "+aps", "+mt=%d" % args.threads]
    start = time.monotonic()
    with (run/"console.txt").open("wb") as console:
        rc = subprocess.call(cmd, cwd=str(run), stdout=console, stderr=subprocess.STDOUT)
    log = run/"spectre.log"
    text = (log if log.exists() else run/"console.txt").read_text(errors="replace")
    end = re.search(r"(?i)spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?", text)
    mos = re.search(r"(?im)^\s*bsim4\s+(\d+)", text)
    info = dict(mode="mixed", test=args.test, ramp=False, stress=False, short=False, tolerance_mode="analog",
                corner=args.corner, mom=args.mom, temperature_C=base.TEMPERATURE[args.corner],
                fs_Hz=args.fs, f_clk_Hz=10*args.fs, fin_Hz=args.m*args.fs/args.tone_n,
                tone_n=args.tone_n, isolate=args.isolate, stiff_bp=args.stiff_bp,
                n=args.n, m=args.m, warm=base.WARM, cu_F=args.cu, maxstep_ps=args.step_ps,
                reltol=1e-4 if args.fine else 5e-4, b_sha256=digest, c_sha256=base.EXPECTED,
                exit_code=rc, elapsed_s=round(time.monotonic()-start, 2), engine="Spectre APS",
                bsim4=int(mos.group(1)) if mos else None,
                vectors=VECTORS if args.test != "fft" else None,
                counts=list(map(int, end.groups())) if end else None)
    (run/"run.json").write_text(json.dumps(info, indent=2)+"\n")
    print("Spectre", rc, info["counts"], info["elapsed_s"], "s", flush=True)
    base.require(rc == 0 and end and int(end.group(1)) == 0, "Simulation failed, see " + str(log))
    if not args.simulate_only:
        sys.exit(subprocess.call([sys.executable, str(HERE/"bc_timing.py"), str(run)]))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
