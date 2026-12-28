#!/usr/bin/env python3
"""Recheck the receiver on a 500 ps full-swing ramp using all eight actual capture paths."""
import argparse
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import tempfile

import numpy as np
import run_closedloop as base
from export_samples import points

# First group is the early reference. Duplicate words exercise D7, alternating
# groups exercise both D0 Q transitions. Compare each lane with its own reference.
LEADS = [2500, 500, 350, 300, 275, 250, 225, 200, 175, 150]
WORDS = [170, 170, 85, 85]


def pwl():
    a = [(0, 1)]
    for i, lead in enumerate([2500]*base.WARM + [x for x in LEADS for _ in WORDS]):
        code = WORDS[(i-base.WARM) % len(WORDS)]
        for j in range(8):
            at = i*100000 + 25000 + j*10000 - lead
            bit = (code >> (7-j)) & 1
            if bit != a[-1][1]:
                a.extend([(at-250, a[-1][1]), (at+250, bit)])
    return "\n".join("V{0} (out{0} dgnd) vsource type=pwl wave=[{1}]".format(
        side, " ".join("{}p {}".format(t, 1.8*(v ^ inv)) for t, v in a))
        for inv, side in enumerate("pn"))


def arrivals(t, x, rise):
    high = x >= .9
    i, = np.where((high[:-1] != high[1:]) & (high[1:] == rise))
    return t[i]+(.9-x[i])*(t[i+1]-t[i])/(x[i+1]-x[i])


def check(run, corner, counts):
    names = ["time", "clk", "d0"] + ["s"+s+str(j) for s in "pn" for j in range(7)]
    raw = np.array([[r[k] for k in names] for r in points(run/"psf"/"tran.tran.tran")])
    a = dict(zip(names, raw.T))
    t = a["time"]*1e12
    clocks = arrivals(t, a["clk"], True)
    reference, rows = {}, []
    for n, lead in enumerate(LEADS):
        worst = {"xp_xn": 0., "word0": 0.}
        bad = {"xp_xn": 0, "word0": 0}
        for k, code in enumerate(WORDS):
            f = base.WARM + n*len(WORDS)+k
            for j in range(8):
                bit = (code >> (7-j)) & 1
                typ = "word0" if j == 7 else "xp_xn"
                at = clocks[f*10+2+j]
                sample = t.searchsorted(at+3500)
                if j < 7:
                    target = "s"+("p" if bit else "n")+str(6-j)
                    other = "s"+("n" if bit else "p")+str(6-j)
                    ok = a[target][sample] > 1.62 and a[other][sample] < .18
                    rise = True
                else:
                    target = "d0"
                    ok = (a[target][sample] > 1.62 if bit else a[target][sample] < .18)
                    rise = bool(bit)
                    if (WORDS[k-1] & 1) == bit:
                        bad[typ] += int(not ok)
                        continue
                i = t.searchsorted(at-100)
                crossings = arrivals(t[i:sample], a[target][i:sample], rise)
                if not ok or len(crossings) != 1:
                    bad[typ] += 1
                    continue
                delay = float(crossings[0]-at)
                if not n:
                    reference[k,j] = delay
                ratio = delay/reference[k,j]
                worst[typ] = max(worst[typ], ratio)
                bad[typ] += int(ratio > 1.1)
        if not n and (sum(bad.values()) or len(reference) != 30):
            raise ValueError("Early reference invalid")
        rows.append(dict(lead_ps=lead, failures=bad, max_ck2q_ratio=worst))
    bounds = {}
    for typ in ("word0", "xp_xn"):
        for row in rows[1:]:
            if row["failures"][typ]:
                break
            bounds[typ] = row["lead_ps"]
        if typ not in bounds:
            raise ValueError("No verified setup lead on "+typ)
    return dict(corner=corner, ramp_ps=500, test10_90_ps=400, c_sha256=base.EXPECTED,
                counts=counts, frames=len(LEADS)*len(WORDS), lead_ps=bounds, sweep=rows,
                early_ck2q_ps={"%d:%d" % (WORDS[k],7-j): value for (k,j),value in reference.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corner", choices=sorted(base.TEMPERATURE), required=True)
    parser.add_argument("--models", default=os.environ.get("SAR_MODELS"))
    parser.add_argument("--output", type=Path, default=Path.home()/"sar_runs")
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    os.umask(0o077)
    args.mode, args.fs, args.cu = "mixed", 1e7, 35.60e-15
    args.n, args.m, args.step_ps = len(WORDS)*len(LEADS), 0, 80
    args.ramp = args.stress = args.fine = False
    args.output.mkdir(exist_ok=True, parents=True)
    run = Path(tempfile.mkdtemp(prefix="cal_"+args.corner+"_", dir=str(args.output.resolve())))
    print("WORK="+str(run), flush=True)
    base.prepare(args, run)
    path = run/"bench.scs"
    text = base.replace_block(path.read_text(), "STIMULUS",
                              "VIP (vip agnd) vsource dc=vcm\nVIN (vin agnd) vsource dc=vcm")
    text = text.replace('ahdl_include "comp_ideal.va"', '')
    text, n = re.subn(r'(?m)^Xcmp .* strong_arm_comp$', lambda _: pwl(), text)
    base.require(n == 1, "Comparator still present")
    path.write_text(text.split("saveOptions")[0] + "saveOptions options save=selected\n"
                    "save clk d0 sp6 sp5 sp4 sp3 sp2 sp1 sp0 sn6 sn5 sn4 sn3 sn2 sn1 sn0\n")
    with (run/"console.txt").open("wb") as log:
        subprocess.check_call([shutil.which("spectre"), "-64", "bench.scs", "-format", "psfascii",
                               "-raw", "psf", "+log", "spectre.log", "+aps", "+mt=%d" % args.threads],
                              cwd=str(run), stdout=log, stderr=subprocess.STDOUT)
    end = re.search(r"(?i)spectre completes with (\d+) errors?, (\d+) warnings?, and (\d+) notices?",
                    (run/"spectre.log").read_text(errors="replace"))
    base.require(end and int(end.group(1)) == 0, "Simulation incomplete")
    report = check(run, args.corner, list(map(int, end.groups())))
    (run/"receiver.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report["lead_ps"], report["counts"], flush=True)


if __name__ == "__main__":
    main()
