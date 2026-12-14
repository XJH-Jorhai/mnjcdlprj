#!/usr/bin/env python3
"""Stream the bench's PSF ASCII file. All FFT words come from measured D7..D0."""
import csv
import json
import math
from pathlib import Path
import sys

NS = 1e-9
TS = 100*NS
VDD = 1.8
VTH = VDD/2
DATA = ["d%d" % k for k in range(7, -1, -1)]
RAILS = ("VD:p", "VR:p", "VA:p")


def points(path):
    with path.open("rb") as f:
        for line in f:
            if line.strip() == b"VALUE":
                break
        else:
            raise ValueError("Missing PSF ASCII VALUE section")
        row = {}
        for line in f:
            if line.strip() == b"END":
                if row:
                    yield row
                return
            if not line.strip():
                continue
            key, value = line.split()
            key = key.strip(b'"').decode("ascii")
            if key == "time" and row:
                yield row
                row = {}
            row[key] = float(value)
    raise ValueError("Truncated transient file")


def interpolate(a, b, ratio, key):
    return a[key] + ratio*(b[key]-a[key])


def word(row):
    return sum(int(row[name] >= VTH) << (7-i) for i, name in enumerate(DATA))


def read_wave(run, count):
    # Reset releases at 2 ns. clk rises at 5+10k ns. Discard two complete frames.
    # Include start/end events as exact interpolated endpoints of the supply integral.
    start, end = 199*NS, (199+count*100)*NS
    offsets = [3, 13, 99] + [19+10*k for k in range(8)] + [24+10*k for k in range(8)]
    req = [((200+i*100+t)*NS, i, t) for i in range(count) for t in sorted(offsets)]
    samples = [{} for i in range(count)]
    edges = {name: {"+": [], "-": []} for name in ("clk", "smp", "eval")}
    energy = {key: 0.0 for key in RAILS}
    misplaced = 0
    index = 0
    ts = 0
    prev = None
    for row in points(run/"psf"/"tran.tran.tran"):
        ts += 1
        t = row["time"]
        if prev is None:
            prev = row
            continue
        t0 = prev["time"]
        delta = t - t0
        if delta <= 0:
            raise ValueError("Non-increasing time in PSF")
        left, right = max(start, t0), min(end, t)
        if right > left:
            lo, hi = (left-t0)/delta, (right-t0)/delta
            for k in RAILS:
                # Spectre reports current entering the positive terminal of the source.
                energy[k] -= VDD*(right-left)*interpolate(prev, row, .5*(lo+hi), k)
            for key in ["clk", "smp", "eval"] + DATA:
                if (prev[key] >= VTH) == (row[key] >= VTH):
                    continue
                at = t0 + delta*(VTH-prev[key])/(row[key]-prev[key])
                if not start <= at < end:
                    continue
                if key in edges:
                    edges[key]["+" if row[key] > prev[key] else "-"].append(at/NS)
                else:
                    # A data transition is allowed only just after q9 -> q0.
                    phase_ns = (at/NS) % 100
                    if not 94.99 <= phase_ns <= 96.0:
                        misplaced += 1
        while index < len(req) and req[index][0] <= t:
            at, i, phase = req[index]
            if at < t0:
                raise ValueError("Sampling window starts before waveform")
            samples[i][phase] = {k: interpolate(prev, row, (at-t0)/delta, k) for k in row}
            index += 1
        prev = row
    if index != len(req) or prev["time"] < end:
        raise ValueError("Expected %d complete frames" % count)
    power = {k: e/(end-start)*1e6 for k, e in energy.items()}
    info = dict(raw_points=ts, sample_time_s=299*NS, sample_interval_s=TS,
                power_window_s=[start, end], rail_uW=power, total_rail_uW=sum(power.values()),
                data_edges_outside_latch=misplaced)
    expected = {"clk": [5+10*i for i in range(10)], "smp": [95],
                "eval": [20+10*i for i in range(8)]}
    timing = {}
    for key, pattern in expected.items():
        rising = edges[key]["+"]
        falling = edges[key]["-"]
        targets = [200+100*i+dt for i in range(count) for dt in pattern]
        errors = [abs(a-b) for a, b in zip(rising, targets)]
        falling_targets = [200+100*i+dt for i in range(count) for dt in
                           ({"clk": range(0,100,10), "smp": [15], "eval": range(25,100,10)}[key])]
        errors += [abs(a-b) for a, b in zip(falling, falling_targets)]
        timing[key] = dict(rise_count=len(rising), fall_count=len(falling),
                           expected_each=len(targets), max_abs_error_ns=max(errors, default=None),
                           ok=len(rising)==len(falling)==len(targets) and max(errors)<1.0)
    info["timing"] = timing
    return samples, info


def analyze(run):
    status = json.loads((run/"run.json").read_text())
    if status["exit_code"] != 0 or not status["counts"] or status["counts"][0] != 0:
        raise ValueError("No error-free Spectre run")
    n = 256 if status["ramp"] else (32 if status["short"] else 64)
    blocks, info = read_wave(run, n)
    problems = []
    dmin, min_margin, worst_step = 1.8, 1.8, 0.0
    codes = []
    with (run/"samples.csv").open("w", newline="") as fh:
        output = csv.writer(fh)
        output.writerow(["time"]+DATA+["code","held_diff_V","from_held","from_cmp","min_margin_V"])
        for i, b in enumerate(blocks):
            def check(ok, why):
                if not ok:
                    problems.append([i,why])
            for phase, dt in enumerate([3,13]+[24+10*k for k in range(8)]):
                r = b[dt]
                check((r["smp"] >= VTH) == (phase < 2), "smp q%d" % phase)
                check((r["eval"] >= VTH) == (phase >= 2), "eval q%d" % phase)
                if status["mode"] == "mixed":
                    check([j for j in range(10) if r["Xsar.q%d" % j] >= VTH] == [phase], "ring q%d" % phase)
                    check((r["Xsar.cdac_rst"] >= VTH) == (phase == 1), "cdac_rst q%d" % phase)
                if i:
                    check(word(r)==codes[-1], "unstable previous code q%d" % phase)
            vp, vn = b[19]["vtop_p"], b[19]["vtop_n"]
            held = vp-vn
            predicted = max(0, min(255, int(math.floor(128*(1+held/VDD)))))
            decisions = []
            margin = VDD
            for j in range(8):
                pre = b[19+10*j]
                post = b[24+10*j]
                diff = pre["vtop_p"]-pre["vtop_n"]
                margin = min(margin, abs(diff))
                worst_step = max(worst_step, abs(diff-(vp-vn)))
                check(pre["eval"] < VTH, "precharge")
                if j:
                    check((pre["outp"] >= VTH) == decisions[-1] and
                          (pre["outn"] >= VTH) != decisions[-1], "SR hold")
                decision = int(post["outp"] >= VTH)
                check(decision == (diff >= 0), "decision %d" % j)
                check((post["outn"] >= VTH) != decision, "complement")
                for idx in range(7):
                    for side in "pn":
                        state = idx < j and decisions[idx] == int(side == "p")
                        suffix = side + str(6-idx)
                        check((pre["s"+suffix] >= VTH)==state, "SAR "+suffix)
                        check((pre["bp"+suffix] >= VTH)!=state, "CDAC "+suffix)
                decisions.append(decision)
                if j < 7:
                    step = VDD/(2**(j+1))
                    if decision:
                        vp -= step
                    else:
                        vn -= step
            assembled = sum(x << (7-j) for j,x in enumerate(decisions))
            r = b[99]
            code = word(r)
            codes.append(code)
            check(assembled == code, "parallel latch")
            check(predicted == code, "held differential input")
            if status["ramp"]:
                check(code == i, "code-centre ramp")
            dmin = min(dmin, min(abs(r[key]-VTH) for key in DATA))
            min_margin = min(min_margin,margin)
            output.writerow([r["time"]]+[r[k] for k in DATA]+[code,held,predicted,assembled,margin])
    info.update(run=status, n=n, m=None if status["ramp"] else (9 if status["short"] else 19),
                frames_checked=n, decisions_checked=n*8, min_data_margin_V=dmin,
                min_comparator_margin_V=min_margin, max_residual_step_error_V=worst_step,
                problem_count=len(problems), first_problems=problems[:20])
    if status["ramp"]:
        info["missing_codes"] = sorted(set(range(256))-set(codes))
        info["ordered_ramp"] = codes == list(range(256))
    info["timing_and_conversion_ok"] = (not problems and info["data_edges_outside_latch"]==0 and
                                         all(x["ok"] for x in info["timing"].values()))
    (run/"checks.json").write_text(json.dumps(info, indent=2, allow_nan=False)+"\n")
    print("Samples:", run/"samples.csv")
    print("Checks:", run/"checks.json", "Timing and conversion:",info["timing_and_conversion_ok"])
    if not info["timing_and_conversion_ok"]:
        sys.exit(2)


if __name__ == "__main__":
    analyze(Path(sys.argv[1]))
