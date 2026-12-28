#!/usr/bin/env python3
"""Run the B+C regression, keeping all waveforms private and exporting small reports."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SUITE = [("direct_"+c, ["direct", "--corner", c]) for c in ("ss", "tt", "ff")]
SUITE += [("kick_"+c, ["kick", "--corner", c]) for c in ("ss", "tt", "ff")]
SUITE += [("fft_"+c, ["fft", "--corner", c]) for c in ("tt", "ss", "ff")]
SUITE += [("tone19", ["fft", "--m", "19"]), ("high_cu", ["fft", "--corner", "ss", "--cu", "40.87f"])]
DIAG = [(name, ["fft", "--fine", "--prefix-frames", "16"]+option)
        for name, option in (("fine", []), ("isolated", ["--isolate"]), ("stiff", ["--stiff-bp"]))]
DIAG += [("refine_"+c, ["kick", "--corner", c, "--fine"]) for c in ("tt", "ff", "ss")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostics", action="store_true", help="Add 16-frame controls and refined kickback runs")
    parser.add_argument("--output", type=Path, default=Path.home()/"sar_runs")
    parser.add_argument("--b-netlist", type=Path)
    parser.add_argument("--b-sha256")
    parser.add_argument("--models", type=Path)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    root = args.output.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix="bc_suite_", dir=str(root)))
    print("SUITE="+str(dest), flush=True)
    opts = ["--threads", str(args.threads)]
    for flag in ("models", "b_netlist", "b_sha256"):
        val = getattr(args, flag)
        if val:
            opts += ["--"+flag.replace("_", "-"), str(val)]
    failed = []
    for label, case in SUITE+(DIAG if args.diagnostics else []):
        print("Running", label, flush=True)
        folder = dest/"raw"/label
        cmd = [sys.executable, str(HERE/"run_bc.py")]+case+opts+["--output", str(folder)]
        rc = subprocess.call(cmd)
        files = list(folder.glob("*/timing.json"))
        if len(files) == 1:
            target = dest/"results"/label
            target.mkdir(parents=True)
            for item in ("timing.json", "beats.csv", "samples.csv", "trace.csv", "kick_trace.csv"):
                path = files[0].parent/item
                if path.is_file():
                    shutil.copyfile(str(path), str(target/item))
        if rc or not files:
            failed.append(label)
            if not files:
                break
    print("Results:", dest/"results", "Failed:", failed)
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
