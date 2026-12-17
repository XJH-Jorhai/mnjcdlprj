#!/usr/bin/env python3
"""Stream the bench's PSF ASCII file. All FFT words come from measured D7..D0."""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

NS = 1e-9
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


# Phase indices in thousandths of a frame. Inspect the comparator 1% of a
# clock period before capture, and the residue 10% of a clock before eval.
PRE = [190 + 100*j for j in range(8)]
CAPTURE = [249 + 100*j for j in range(8)]
READ = 990
EDGE_PHASES = {"clk": (range(50, 1000, 100), range(0, 1000, 100)),
               "smp": ([950], [150]),
               "eval": (range(200, 1000, 100), range(250, 1000, 100))}


def check_edges(times, phases, warm, n, ts):
    # Match each expected slot locally. A missing pulse must not shift all subsequent comparisons.
    expected = [(warm+i+p/1000)*ts for i in range(n) for p in phases]
    j = missing = 0
    errors = []
    for target in expected:
        while j < len(times) and times[j] <= target-.01*ts:
            j += 1
        if j < len(times) and abs(times[j]-target) < .01*ts:
            errors.append(abs(times[j]-target)/NS)
            j += 1
        else:
            missing += 1
    return dict(missing=missing, extra=len(times)-len(errors), max_abs_error_ns=max(errors, default=0))


def read_wave(run, status):
    n, warm, ts = status["n"], status["warm"], 1/status["fs_Hz"]
    start = (warm - 1 + READ/1000)*ts
    end = start+n*ts
    offsets = sorted([30, 130, READ] + PRE + CAPTURE)
    req = [((warm+i+p/1000)*ts, i, p) for i in range(n) for p in offsets]
    blocks = [{"eval_diff": {}} for _ in range(n)]
    edges = {name: ([], []) for name in EDGE_PHASES}
    energy = {key: 0.0 for key in RAILS}
    keys = list(edges) + DATA
    stress = [[] for _ in range(n)] if status.get("stress") else None
    misplaced = index = 0
    prev = None
    for num, row in enumerate(points(run/"psf"/"tran.tran.tran"), 1):
        t = row["time"]
        if prev is None:
            prev = row
            continue
        t0 = prev["time"]
        delta = t-t0
        if delta <= 0:
            raise ValueError("Non-increasing time in PSF")
        left, right = max(start, t0), min(end, t)
        if right > left:
            if stress is not None:
                f = t/ts-warm
                if 0 <= f < n and (.04 <= f%1 <= .17 or .24 <= f%1 <= .32):
                    stress[int(f)].append(row)
            # Trapezoids clipped at both endpoints. Current is positive into each source.
            mid = ((left+right)/2-t0)/delta
            for k in RAILS:
                energy[k] -= VDD*(right-left)*interpolate(prev, row, mid, k)
            for key in keys:
                if (prev[key] >= VTH) == (row[key] >= VTH):
                    continue
                ratio = (VTH-prev[key])/(row[key]-prev[key])
                at = t0+delta*ratio
                if not start <= at < end:
                    continue
                if key in edges:
                    falling = row[key] < prev[key]
                    edges[key][int(falling)].append(at)
                    if key == "smp" and falling:
                        i = int(round(at/ts - warm - .15))
                        if 0 <= i < n and abs(at/ts - warm - i - .15) < .01:
                            blocks[i]["aperture"] = {k: interpolate(prev, row, ratio, k)
                                                     for k in ("time", "vip", "vin")}
                    if key == "eval" and not falling:
                        f = at/ts - warm
                        i = math.floor(f)
                        j = round(10*(f-i)-2)
                        if 0 <= i < n and 0 <= j < 8 and abs(f-i-.2-.1*j) < .01:
                            blocks[i]["eval_diff"][j] = (interpolate(prev, row, ratio, "vtop_p")
                                                        - interpolate(prev, row, ratio, "vtop_n"))
                elif not .9499 <= (at/ts) % 1 <= .96:
                    misplaced += 1
        while index < len(req) and req[index][0] <= t:
            at, i, phase = req[index]
            if at < t0:
                raise ValueError("Sampling window starts before waveform")
            blocks[i][phase] = {k: interpolate(prev, row, (at-t0)/delta, k) for k in row}
            index += 1
        prev = row
    if index != len(req) or prev["time"] < end:
        raise ValueError("Expected %d complete frames" % n)
    power = {k: e/(end-start)*1e6 for k, e in energy.items()}
    info = dict(raw_points=num, sample_time_s=req[len(offsets)-1][0], sample_interval_s=ts,
                power_window_s=[start, end], rail_uW=power, total_rail_uW=sum(power.values()),
                data_edges_outside_latch=misplaced, timing={})
    for key, (rising, falling) in edges.items():
        up, down = EDGE_PHASES[key]
        a = check_edges(rising, up, warm, n, ts)
        b = check_edges(falling, down, warm, n, ts)
        bad = sum(x["missing"]+x["extra"] for x in (a,b))
        info["timing"][key] = dict(rise_count=len(rising), fall_count=len(falling),
                                   expected_each=len(up)*n, unmatched_edges=bad, ok=not bad,
                                   max_abs_error_ns=max(a["max_abs_error_ns"], b["max_abs_error_ns"]))
    return blocks, info, stress


def stats(values):
    if not values:
        return dict(count=0)
    n = len(values)
    return dict(count=n, mean_V=sum(values)/n, rms_V=math.sqrt(sum(v*v for v in values)/n),
                max_abs_V=max(map(abs, values)), peak_to_peak_V=max(values)-min(values))


def ideal_code(diff):
    return max(0, min(255, int(math.floor(128*(1+diff/VDD)))))


def crossing(rows, key, rising=True):
    result = []
    for a, b in zip(rows, rows[1:]):
        if (a[key] < VTH) == rising and (b[key] >= VTH) == rising:
            f = (VTH-a[key])/(b[key]-a[key])
            result.append({k: interpolate(a,b,f,k) for k in a})
    if len(result) != 1:
        raise ValueError("Expected one {} edge of {} in stress window".format("rising" if rising else "falling",key))
    return result[0]


def entry(rows, error, threshold):
    """Last threshold crossing followed by an uninterrupted in-band interval."""
    if error(rows[-1]) >= threshold:
        return None
    for i in range(len(rows)-2, -1, -1):
        x = error(rows[i])
        if x >= threshold:
            y = error(rows[i+1])
            t = interpolate(rows[i], rows[i+1], (x-threshold)/(x-y), "time")
            return (t-rows[0]["time"])/NS
    return 0.0


def measure(rows, ts):
    """Measure a steady-state 0/255 repeat or reversal, including control delays."""
    def diff(r):
        return r["vtop_p"]-r["vtop_n"]

    def window(a, b):
        return [a]+[r for r in rows if a["time"] < r["time"] < b["time"]]+[b]

    reset = [r for r in rows if r["time"]%ts < .20*ts]
    step = [r for r in rows if r["time"]%ts > .20*ts]
    # The reset window extends through the next clock rise (q2) to smp falling.
    qclk = crossing([r for r in reset if r["time"]%ts < .10*ts], "clk")
    dclk = crossing(step, "clk")
    close, ev = crossing(reset, "smp", False), crossing(step, "eval")
    q, d = window(qclk, close), window(dclk, ev)
    side = "p" if step[0]["outp"] >= VTH else "n"
    # The reset bank belongs to the preceding decision, not the incoming one.
    bank = "p" if reset[0]["bpp6"] < VTH else "n"
    idle = "n" if bank == "p" else "p"
    # Last quiet sample before the switching edge, not a fitted late-time voltage.
    pre = step[0]
    target = diff(pre) + (-1 if side == "p" else 1)*VDD/2
    bp = "bp"+side+"6"
    pins = ["bp"+bank+str(k) for k in range(6,-1,-1)]
    def track(r):
        return abs(diff(r) - (r["vip"]-r["vin"]))

    def top(r):
        return abs(diff(r)-target)

    def deficit(r):
        return VDD-min(r[key] for key in pins)

    def bp6(r):
        return abs(r[bp])

    def clk_delay(key):
        return (crossing(reset,key)["time"]-qclk["time"])/NS

    # Check preconditions on a quiet point, before clock feedthrough.
    initial = max(abs(reset[0][key]) for key in pins)
    valid = (initial < .007 and pre[bp] > 1.793 and
             all(reset[0]["bp"+idle+str(k)] > 1.793 for k in range(7)) and
             all(pre["bp"+s+str(k)] > 1.793 for s in "pn" for k in range(7)))
    peak = max(q, key=lambda r: r["vtop_"+bank])
    return dict(d7_side=side, reset_side=bank, valid_excitation=valid,
                previous_code=255 if bank == "p" else 0, current_code=255 if side == "p" else 0,
                q1_peak_top_V=peak["vtop_"+bank], q1_peak_time_ns=(peak["time"]-qclk["time"])/NS,
                q1_peak_top_above_vdd_V=max(0.0,peak["vtop_"+bank]-VDD),
                reset_initial_max_abs_V=initial, d7_initial_bp6_V=pre[bp],
                d7_clk_s=dclk["time"], d7_to_eval_ns=(ev["time"]-dclk["time"])/NS,
                d7_pre_diff_V=diff(pre), d7_target_diff_V=target, d7_eval_diff_V=diff(ev),
                d7_diff_7mV_ns=entry(d,top,.007), d7_diff_1mV_ns=entry(d,top,.001),
                bp6_7mV_ns=entry(d,bp6,.007), d7_eval_error_mV=top(ev)*1e3,
                q1_clk_s=qclk["time"], q1_to_smp_fall_ns=(close["time"]-qclk["time"])/NS,
                q1_all_high_ns=entry(q,deficit,.007),
                q1_each_high_ns={k:entry(q,lambda r: VDD-r[k],.007) for k in pins},
                q1_track_7mV_ns=entry(q,track,.007), q1_track_1mV_ns=entry(q,track,.001),
                q1_bp_min_at_close_V=VDD-deficit(close), tracking_diff_abs_mV=1e3*track(close),
                tracking_p_mV=1e3*(close["vtop_p"]-close["vip"]),
                tracking_n_mV=1e3*(close["vtop_n"]-close["vin"]),
                **({"clk_to_q1_ns":clk_delay("Xsar.q1"),
                    "clk_to_cdac_rst_ns":clk_delay("Xsar.cdac_rst")} if "Xsar.q1" in reset[0] else {}))


def analyze(run, tolerance_mode=None):
    status = json.loads((run/"run.json").read_text())
    if status["exit_code"] != 0 or not status["counts"] or status["counts"][0] != 0:
        raise ValueError("No error-free Spectre run")
    # Also accept run.json produced by the first release.
    status.setdefault("fs_Hz", 10e6)
    status.setdefault("warm", 2)
    status.setdefault("n", 256 if status["ramp"] else (32 if status["short"] else 64))
    status.setdefault("m", 0 if status["ramp"] else (9 if status["short"] else 19))
    mode = tolerance_mode or status.get("tolerance_mode", "strict")
    n = status["n"]
    blocks, info, stress = read_wave(run, status)
    digital, analog, sequence = [], [], []
    dmin, min_margin, worst_step = VDD, VDD, 0.0
    codes, mismatch, external_mismatch = [], 0, 0
    edge_changes, edge_mismatch = [], 0
    hold_errors = {"p": [], "n": [], "differential": []}
    cm = [[] for _ in PRE]
    with (run/"samples.csv").open("w", newline="") as fh:
        output = csv.writer(fh, lineterminator="\n")
        output.writerow(["time"]+DATA+["code","held_diff_V","from_held","from_cmp","min_margin_V",
                                      "smp_fall_s","input_diff_V","held_minus_input_V"])
        for i, b in enumerate(blocks):
            def check(ok, why, group=digital):
                if not ok:
                    group.append([i, why])
            for phase, dt in enumerate([30,130]+CAPTURE):
                r = b[dt]
                check((r["smp"] >= VTH) == (phase < 2), "smp q%d" % phase, sequence)
                check((r["eval"] >= VTH) == (phase >= 2), "eval q%d" % phase, sequence)
                if status["mode"] == "mixed":
                    check([j for j in range(10) if r["Xsar.q%d" % j] >= VTH] == [phase],
                          "ring q%d" % phase, sequence)
                    check((r["Xsar.cdac_rst"] >= VTH) == (phase == 1), "reset q%d" % phase, sequence)
                if i:
                    check(word(r) == codes[-1], "unstable previous code q%d" % phase)
            vp, vn = b[PRE[0]]["vtop_p"], b[PRE[0]]["vtop_n"]
            held = vp-vn
            predicted = ideal_code(held)
            track = b.get("aperture")
            check(track is not None, "missing smp fall", sequence)
            if track:
                ext = track["vip"]-track["vin"]
                hold_errors["p"].append(vp-track["vip"])
                hold_errors["n"].append(vn-track["vin"])
                hold_errors["differential"].append(held-ext)
            decisions = []
            margin = VDD
            for j in range(8):
                pre, post = b[PRE[j]], b[CAPTURE[j]]
                diff = pre["vtop_p"]-pre["vtop_n"]
                cm[j].append((pre["vtop_p"]+pre["vtop_n"])/2)
                margin = min(margin, abs(diff))
                worst_step = max(worst_step, abs(diff-(vp-vn)))
                check(pre["eval"] < VTH, "precharge", sequence)
                if j:
                    check((pre["outp"] >= VTH) == decisions[-1] and
                          (pre["outn"] >= VTH) != decisions[-1], "SR hold")
                decision = int(post["outp"] >= VTH)
                check(decision == (diff >= 0), "decision %d" % j, analog)
                edge = b["eval_diff"].get(j)
                if edge is not None:
                    if (diff >= 0) != (edge >= 0):
                        edge_changes.append(dict(frame=i, bit=7-j, pre_V=diff, eval_V=edge, outp=decision))
                    edge_mismatch += decision != (edge >= 0)
                check((post["outn"] >= VTH) != decision, "complement")
                for idx in range(7):
                    for side in "pn":
                        state = idx < j and decisions[idx] == int(side == "p")
                        suffix = side + str(6-idx)
                        check((pre["s"+suffix] >= VTH) == state, "SAR "+suffix)
                        check((pre["bp"+suffix] >= VTH) != state, "CDAC "+suffix, analog)
                decisions.append(decision)
                if j < 7:
                    step = VDD/(2**(j+1))
                    if decision:
                        vp -= step
                    else:
                        vn -= step
            assembled = sum(x << (7-j) for j,x in enumerate(decisions))
            r = b[READ]
            code = word(r)
            codes.append(code)
            check(assembled == code, "parallel latch")
            check(predicted == code, "held differential input", analog)
            mismatch += predicted != code
            if track:
                external_mismatch += ideal_code(ext) != code
            if status["ramp"]:
                check(code == i, "code-centre ramp", analog)
            if stress:
                check(code == (0 if ((i+status["warm"])//2)%2 else 255), "stress endpoint", analog)
            dmin = min(dmin, min(abs(r[key]-VTH) for key in DATA))
            min_margin = min(min_margin,margin)
            output.writerow([r["time"]]+[r[k] for k in DATA]+[code,held,predicted,assembled,margin]+
                            ([track["time"],ext,held-ext] if track else ["","",""]))
    edge_faults = sum(x["unmatched_edges"] for x in info["timing"].values())
    timing_faults = edge_faults+len(sequence)+info["data_edges_outside_latch"]
    problems = digital+sequence+(analog if mode == "strict" else [])
    info.update(run=status, n=n, m=status["m"] or None, tolerance_mode=mode,
                frames_checked=n, decisions_checked=n*8, min_data_margin_V=dmin,
                min_comparator_margin_V=min_margin, max_residual_step_error_V=worst_step,
                digital_capture_mismatch_count=len(digital), timing_misalignment_count=timing_faults,
                latch_word_mismatch_count=sum(reason=="parallel latch" for _,reason in digital),
                held_code_mismatch_count=mismatch, external_code_mismatch_count=external_mismatch,
                eval_edges_checked=sum(len(b["eval_diff"]) for b in blocks),
                eval_polarity_mismatch_count=edge_mismatch,
                pre_to_eval_sign_changes=len(edge_changes), first_sign_changes=edge_changes[:20],
                hold_minus_external={k: stats(v) for k,v in hold_errors.items()},
                common_mode_D7_to_D0_mean_V=[sum(v)/len(v) for v in cm],
                analog_discrepancy_count=len(analog), first_analog_discrepancies=analog[:20],
                problem_count=len(problems)+edge_faults+info["data_edges_outside_latch"],
                first_problems=problems[:20])
    if status["ramp"]:
        info["missing_codes"] = sorted(set(range(256))-set(codes))
        info["ordered_ramp"] = codes == list(range(256))
    if stress:
        info["settling"] = [measure(frame, 1/status["fs_Hz"]) for frame in stress]
        tclk_ns = 1/(10*status["fs_Hz"]*NS)
        def within(row, fields, limit):
            return all(row[k] is not None and row[k] < limit for k in fields)
        pairs = {(x["reset_side"], x["d7_side"]) for x in info["settling"]}
        info["settling_ok"] = len(pairs) == 4 and all(
            x["valid_excitation"] and
            within(x, ["d7_diff_7mV_ns", "d7_diff_1mV_ns", "bp6_7mV_ns"],
                   min(.5*tclk_ns, x["d7_to_eval_ns"])) and
            within(x, ["q1_all_high_ns", "q1_track_1mV_ns"], min(tclk_ns, x["q1_to_smp_fall_ns"]))
            for x in info["settling"])
    info["timing_and_conversion_ok"] = info["problem_count"] == 0 and info.get("settling_ok", True)
    (run/"checks.json").write_text(json.dumps(info, indent=2, allow_nan=False)+"\n")
    print("Samples:", run/"samples.csv")
    print("Checks:", run/"checks.json", "Mode:", mode, "Digital:", len(digital),
          "Timing:", timing_faults, "Analog:", len(analog), "OK:", info["timing_and_conversion_ok"])
    if not info["timing_and_conversion_ok"]:
        sys.exit(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--tolerance-mode", choices=["strict", "analog"],
                        help="Override run.json. Analog differences are diagnostic in analog mode.")
    args = parser.parse_args()
    analyze(args.run, args.tolerance_mode)
