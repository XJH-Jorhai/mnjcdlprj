#!/usr/bin/env python3
"""Run the shared Spectre bench in a new private directory with no library writes."""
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

HERE = Path(__file__).resolve().parent
EXPECTED = "c74273c67e878ad1f461170d0e1ba430610a8afc57052a61d29effad7fd4be51"
TEMPERATURE = {"tt": 27, "ss": 85, "ff": 27}
WARM = 2


def capacitance(value):
    """Return farads. Accept 35.6f, 35.6fF, 35.6e-15, or a number in fF."""
    s = value.strip().lower()
    suffix = re.search(r"ff?$", s)
    x = float(s[:suffix.start()] if suffix else s)
    if not math.isfinite(x) or x <= 0:
        raise argparse.ArgumentTypeError("Cu must be finite and positive")
    return x / 1e15 if suffix or x >= 1e-6 else x


def require(ok, message):
    if not ok:
        raise ValueError(message)


def replace_block(text, tag, replacement):
    pattern = r"(?ms)^// BEGIN " + tag + r"$.*?^// END " + tag + r"$"
    out, count = re.subn(pattern, lambda m: replacement, text)
    require(count == 1, "Missing or duplicate block " + tag)
    return out


def find_models(arg, corner):
    if arg:
        root = Path(arg).expanduser().resolve()
    else:
        found = list((Path.home() / "Tech").glob("*/rf/models/spectre/cor_std_mos.scs"))
        require(len(found) == 1, "Specify the course Spectre model directory with --models")
        root = found[0].parent
    result = []
    for name, section in [("cor_std_mos.scs", corner), ("cr018gpii_v1d0.scs", "stat_noise")]:
        path = root / name
        require(path.is_file() and not re.search(r'["\r\n]', str(path)), "Check --models")
        result.append('include "{}" section={}'.format(path, section))
    return result


def stimulus(args):
    # Code centres 255 and 0. The stress record includes both repeats and
    # reversals, so a top plate already near VDD also sees all seven rising.
    lo, hi = 1.8/512, 1.8-1.8/512
    if args.ramp:
        aperture = WARM + .15
        wave = [(0, lo), (aperture, lo), (aperture + args.n-1, hi)]
    else:
        wave = [(0, hi)]
        for k in range(1, WARM + args.n-1, 2):
            wave += [(k+.955, wave[-1][1]), (k+.965, lo if k % 4 == 1 else hi)]
    lines = []
    for node in ("vip", "vin"):
        data = " ".join("{:.15g} {:.12g}".format(t/args.fs, v if node == "vip" else 1.8-v)
                        for t, v in wave)
        lines.append("{} ({} agnd) vsource type=pwl wave=[{}]".format(node.upper(), node, data))
    return "\n".join(lines)


def prepare(args, run):
    circuit = (HERE / "tb_sar_va_closedloop.scs").read_text()
    params = ("parameters fs={:.15g} cu={:.15g} nfft={} mfft={} warm={} tempC={} stepmax={}p"
              .format(args.fs, args.cu, args.n, args.m, WARM, TEMPERATURE[args.corner], args.step_ps))
    circuit = replace_block(circuit, "RUN", params)
    if args.fine:
        circuit, count = re.subn(r"\breltol=\S+", "reltol=0.0001", circuit)
        require(count == 1, "Expected one transient tolerance setting")
    if args.mode == "mixed":
        native = HERE / "role_c_export.scs"
        data = native.read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(data).hexdigest() == EXPECTED, "Unexpected Role C netlist revision")
        (run / native.name).write_bytes(data)
        lines = find_models(args.models, args.corner) + ['include "role_c_export.scs"']
        circuit = replace_block(circuit, "ROLE C", "\n".join(lines))
        circuit += "\nsave Xsar.cdac_rst " + " ".join("Xsar.q%d" % i for i in range(10)) + "\n"
    if args.ramp or args.stress:
        circuit = replace_block(circuit, "STIMULUS", stimulus(args))
    for file in re.findall(r'(?m)^ahdl_include "([^"]+)"', circuit):
        shutil.copyfile(str(HERE / file), str(run / file))
    (run / "bench.scs").write_text(circuit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["ideal", "mixed"])
    parser.add_argument("--models", default=os.environ.get("SAR_MODELS"))
    parser.add_argument("--output", type=Path, default=Path.home()/"sar_runs")
    parser.add_argument("--classic", action="store_true", help="Use classic Spectre instead of APS")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--fs", type=float, default=10e6, help="Sample rate in Hz")
    parser.add_argument("--n", type=int, help="FFT record length (default 64)")
    parser.add_argument("--m", type=int, help="Coherent tone bin (default 19)")
    parser.add_argument("--cu", type=capacitance, default="20f", help="Unit capacitance, e.g. 35.60f")
    parser.add_argument("--corner", choices=sorted(TEMPERATURE), default="tt")
    parser.add_argument("--tolerance-mode", choices=["strict", "analog"], default="strict")
    parser.add_argument("--simulate-only", action="store_true", help="Defer PSF export until later")
    parser.add_argument("--fine", action="store_true", help="Check convergence at 1e-4 reltol and smaller maxstep")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ramp", action="store_true")
    group.add_argument("--stress", action="store_true", help="Repeat and reverse 255/0 to reset seven plates at once")
    group.add_argument("--short", action="store_true", help="Use 32 samples and 9 cycles for mixed mode")
    args = parser.parse_args()
    args.step_ps = (5 if args.fine else 10) if args.stress else (20 if args.fine else 200)
    require(not args.short or args.mode == "mixed", "--short is for the mixed run only")
    require(args.threads > 0, "Expected a positive thread count")
    require(math.isfinite(args.fs) and 0 < args.fs < 200e6, "Invalid sampling rate for 100 ps edges")
    if args.short or args.ramp or args.stress:
        require(args.n is None and args.m is None, "Preset stimuli set N/M, omit --n and --m")
        args.n, args.m = (32, 9) if args.short else ((256, 0) if args.ramp else (4, 0))
    else:
        args.n = args.n if args.n is not None else 64
        args.m = args.m if args.m is not None else 19
        require(args.n >= 8 and 0 < 2*args.m < args.n and math.gcd(args.n, args.m) == 1,
                "FFT needs N >= 8, 0 < M < N/2 and coprime N,M")
    exe = shutil.which("spectre")
    require(exe, "Start in a shell with Spectre on PATH")
    os.umask(0o077)
    root = args.output.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    tag = args.mode + ("_ramp_" if args.ramp else "_stress_" if args.stress else "_fft_")
    run = Path(tempfile.mkdtemp(prefix=tag, dir=str(root)))
    print("WORK=" + str(run), flush=True)
    prepare(args, run)
    cmd = [exe, "-64", "bench.scs", "-format", "psfascii", "-raw", "psf", "+log", "spectre.log"]
    if not args.classic and args.mode == "mixed":
        cmd.extend(["+aps", "+mt=%d" % args.threads])
    start = time.monotonic()
    with (run/"console.txt").open("wb") as console:
        rc = subprocess.call(cmd, cwd=str(run), stdout=console, stderr=subprocess.STDOUT)
    seconds = time.monotonic() - start
    log = run / "spectre.log"
    text = (log if log.exists() else run/"console.txt").read_text(errors="replace")
    end = re.search(r"(?i)spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?", text)
    info = dict(mode=args.mode, ramp=args.ramp, short=args.short, stress=args.stress,
                fs_Hz=args.fs, f_clk_Hz=10*args.fs, fin_Hz=args.m*args.fs/args.n,
                n=args.n, m=args.m, warm=WARM, cu_F=args.cu, corner=args.corner,
                temperature_C=TEMPERATURE[args.corner], tolerance_mode=args.tolerance_mode,
                maxstep_ps=args.step_ps, reltol=1e-4 if args.fine else 5e-4,
                exit_code=rc, elapsed_s=seconds,
                engine="APS" if "+aps" in cmd else "Spectre", counts=list(map(int, end.groups())) if end else None)
    (run/"run.json").write_text(json.dumps(info, indent=2)+"\n")
    print(info, flush=True)
    require(rc == 0 and end and int(end.group(1)) == 0, "Simulation failed, see " + str(log))
    if not args.simulate_only:
        subprocess.check_call([sys.executable, str(HERE/"export_samples.py"), str(run)])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
