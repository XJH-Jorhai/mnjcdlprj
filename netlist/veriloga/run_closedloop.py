#!/usr/bin/env python3
"""Run the shared Spectre bench in a new private directory with no library writes."""
import argparse
import hashlib
import json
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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def replace_block(text, tag, replacement):
    pattern = r"(?ms)^// BEGIN " + tag + r"$.*?^// END " + tag + r"$"
    out, count = re.subn(pattern, lambda m: replacement, text)
    require(count == 1, "Missing or duplicate block " + tag)
    return out


def find_models(arg):
    if arg:
        root = Path(arg).expanduser().resolve()
    else:
        found = list((Path.home() / "Tech").glob("*/rf/models/spectre/cor_std_mos.scs"))
        require(len(found) == 1, "Specify the course Spectre model directory with --models")
        root = found[0].parent
    result = []
    for name, section in [("cor_std_mos.scs", "tt"), ("cr018gpii_v1d0.scs", "stat_noise")]:
        path = root / name
        require(path.is_file() and not re.search(r'["\r\n]', str(path)), "Check --models")
        result.append('include "{}" section={}'.format(path, section))
    return result


def prepare(args, run):
    circuit = (HERE / "tb_sar_va_closedloop.scs").read_text()
    if args.mode == "mixed":
        native = HERE / "role_c_export.scs"
        data = native.read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(data).hexdigest() == EXPECTED, "Unexpected Role C netlist revision")
        (run / native.name).write_bytes(data)
        lines = find_models(args.models) + ['include "role_c_export.scs"']
        circuit = replace_block(circuit, "ROLE C", "\n".join(lines))
        circuit += "\nsave Xsar.cdac_rst " + " ".join("Xsar.q%d" % i for i in range(10)) + "\n"
    if args.ramp:
        # One input point at each of the 256 code centres. First measured hold at 215 ns.
        v = ["VIP (vip agnd) vsource type=pwl wave=[0 0.003515625 215n 0.003515625 25715n 1.796484375]",
             "VIN (vin agnd) vsource type=pwl wave=[0 1.796484375 215n 1.796484375 25715n 0.003515625]"]
        circuit = replace_block(circuit, "STIMULUS", "\n".join(v))
        circuit = circuit.replace("nfft=64 mfft=19", "nfft=256 mfft=0")
    elif args.short:
        circuit = circuit.replace("nfft=64 mfft=19", "nfft=32 mfft=9")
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
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ramp", action="store_true")
    group.add_argument("--short", action="store_true", help="Use 32 samples and 9 cycles for mixed mode")
    args = parser.parse_args()
    require(not args.short or args.mode == "mixed", "--short is for the mixed run only")
    require(args.threads > 0, "Expected a positive thread count")
    exe = shutil.which("spectre")
    require(exe, "Start in a shell with Spectre on PATH")
    os.umask(0o077)
    root = args.output.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    tag = args.mode + ("_ramp_" if args.ramp else "_fft_")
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
    info = dict(mode=args.mode, ramp=args.ramp, short=args.short, exit_code=rc, elapsed_s=seconds,
                engine="APS" if "+aps" in cmd else "Spectre", counts=list(map(int, end.groups())) if end else None)
    (run/"run.json").write_text(json.dumps(info, indent=2)+"\n")
    print(info, flush=True)
    require(rc == 0 and end and int(end.group(1)) == 0, "Simulation failed, see " + str(log))
    export = HERE/"export_samples.py"
    subprocess.check_call([sys.executable, str(export), str(run)])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
