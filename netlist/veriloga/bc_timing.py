#!/usr/bin/env python3
"""Measure actual crossings from an H2b+C transient, independent of the sampled ADC word."""
import argparse
import csv
import json
from pathlib import Path
import sys

import numpy as np

from export_samples import points, ideal_code, DATA, RAILS, EDGE_PHASES

HERE = Path(__file__).resolve().parent
VDD = 1.8
TH = VDD/2
LO, HI = .18, 1.62


def read_psf(run):
    status = json.loads((run/"run.json").read_text())
    rows = points(run/"psf"/"tran.tran.tran")
    first = next(rows)
    names = list(first)
    dtype = np.dtype([(k, "f8") for k in names])
    data = np.fromiter((tuple(row[k] for k in names) for row in rows), dtype=dtype)
    return np.concatenate((np.array([tuple(first[k] for k in names)], dtype=dtype), data)), status


def edges(t, x, level=TH, rise=None):
    high = x >= level
    mask = high[:-1] != high[1:]
    if rise is not None:
        mask &= high[1:] == rise
    i, = np.where(mask)
    return t[i] + (level-x[i])*(t[i+1]-t[i])/(x[i+1]-x[i])


def only(t, x, level, rise):
    v = edges(t, x, level, rise)
    if len(v) != 1:
        raise ValueError("Expected exactly one edge near %.6f ns, got %d" % (t[0]/1000, len(v)))
    return float(v[0])


def ramp(t, x, rising):
    a, b = (LO, HI) if rising else (HI, LO)
    return only(t, x, b, rising)-only(t, x, a, rising)


def last_ready(t, x, level, high):
    """Last entry into the final band. Ready at start if no crossing in the window."""
    if (x[-1] >= level) != high:
        return None
    hits = edges(t, x, level, high)
    return float(hits[-1]) if len(hits) else float(t[0])


def arrival(t, x, high):
    target = HI if high else LO
    rail = last_ready(t, x, target, high)
    centre = last_ready(t, x, TH, high)
    transitions = edges(t, x)
    slew = None
    if rail is not None and centre is not None and len(transitions):
        start = edges(t, x, LO if high else HI, high)
        start = start[start < centre]
        if len(start):
            slew = float(rail-start[-1])
    return centre, rail, slew, len(transitions)


def integrate(t, y, start, stop):
    i, j = t.searchsorted([start, stop])
    z = np.r_[start, t[i:j], stop]
    v = np.r_[np.interp(start, t, y), y[i:j], np.interp(stop, t, y)]
    return float(np.dot(np.diff(z), (v[:-1]+v[1:])*.5))


def phase_errors(t, wave, status):
    ts = 1e12/status["fs_Hz"]
    warm, n = status["warm"], status["n"]
    start = (warm-.01)*ts
    stop = start+n*ts
    errors = {}
    for name, phases in EDGE_PHASES.items():
        for up, slots in zip((True, False), phases):
            observed = edges(t, wave[name], TH, up)
            observed = observed[(observed >= start) & (observed < stop)]
            targets = np.array([(warm+i+p/1000.)*ts for i in range(n) for p in slots])
            matches = np.searchsorted(observed, targets+.01*ts)-np.searchsorted(observed, targets-.01*ts)
            errors[name+("_rise" if up else "_fall")] = int(np.abs(matches-1).sum()+len(observed)-matches.sum())
    for pin in DATA:
        x = edges(t, wave[pin])
        x = x[(x >= start) & (x < stop)]/ts % 1.
        errors[pin+"_outside_latch"] = int(np.sum((x < .9499) | (x > .96)))
    return errors


def check_beat(w, t, status, reference, frame, j):
    """Time in ps. One actual clk fall, eval pulse, and rising capture per slot."""
    ts = 1e12/status["fs_Hz"]
    nominal = (status["warm"]+frame+.2+.1*j)*ts
    left, right = t.searchsorted([nominal-.004*ts, nominal+.099*ts])
    x = t[left:right]
    z = w[left:right]
    ck_f = only(x, z["clk"], TH, False)
    ck = only(x, z["clk"], TH, True)
    ev = only(x, z["eval"], TH, True)
    ef = only(x, z["eval"], TH, False)
    pre = ck_f-.003*ts
    end = ck-50
    at = lambda key, time: float(np.interp(time, x, z[key]))
    prefix = "vtop_" if status["test"] == "fft" else "cmp_"
    p, n = z[prefix+"p"], z[prefix+"n"]
    diff = (p-n)*1e3
    initial = float(np.interp(pre, x, diff))
    inp = float(np.interp(ev, x, diff))
    cm = float(np.interp(pre, x, (p+n)*.5))
    # Stop before capture initiates the next bottom-plate change.
    mask = (x >= pre) & (x < end)
    variation = np.r_[diff[mask], np.interp(end, x, diff)]-initial
    peak = int(np.argmax(abs(variation)))
    change = float(variation[peak])
    peak_at = float(np.r_[x[mask], end][peak]-ev)
    # This is the bottom-electrode component of the ideal 128-Cu charge balance,
    # evaluated at the actual peak, not an attribution of all motion to B.
    bp_delta = None
    if status["test"] == "fft":
        def movement(pin):
            return at(pin, peak_at+ev)-at(pin, pre)
        bp_delta = sum((movement("bpp%d" % i)-movement("bpn%d" % i)) * (2**i/128.)
                       for i in range(7))*1e3
    active = (x >= pre) & (x < ck)
    a = np.r_[x[active], ck]
    sample = lambda pin: np.r_[z[pin][active], at(pin, ck)]
    decision = int(at("outp", ck) >= TH)
    good = {"outp": bool(decision), "outn": not decision}
    raw_ready = []
    faults = []
    if abs(ck_f-nominal) > .01*ts or abs(ck-nominal-.05*ts) > .01*ts or not ck_f < ev < ck < ef:
        faults.append("clock_order")
    for pin, high in good.items():
        raw = "Xcmp.raw_"+pin[-1]
        if at(raw, pre) > LO:
            faults.append("raw_reset")
        seen = last_ready(a, sample(raw), TH, high)
        if seen is None:
            faults.append("raw_unresolved")
        else:
            raw_ready.append(seen)
    raw = max(raw_ready) if len(raw_ready) == 2 else None
    if raw is not None and raw < ev:
        faults.append("raw_early")
    arrivals = {k: arrival(a, sample(k), high) for k, high in good.items()}
    for pin, high in good.items():
        mid, rail, slew, toggles = arrivals[pin]
        if mid is None or rail is None:
            faults.append(pin+"_invalid")
        if toggles > 1:
            faults.append(pin+"_glitch")
        if toggles and (slew is None or slew > reference["test10_90_ps"]):
            faults.append(pin+"_slew_range")
        low_phase = z[pin][(x >= ck) & (x < nominal+.096*ts)]
        if not len(low_phase) or np.any((low_phase >= TH) != high):
            faults.append(pin+"_hold")
    # D0 only samples P. Both polarities are checked for SR validity on every beat.
    captured = ["outp", "outn"] if j < 7 else ["outp"]
    mids = [arrivals[k][0] for k in captured if arrivals[k][3]]
    rails = [arrivals[k][1] for k in captured]
    bound = reference["lead_ps"]["word0" if j == 7 else "xp_xn"]
    slack = ready = None
    if raw is not None and all(y is not None for y in rails):
        # Conservative extra screen. Wait for the core even if the SR kept its state,
        # and debit the full setup budget after reaching 90/10%, rather than 50%.
        ready = max([raw]+rails)
        slack = ck-ready-bound
        if slack < 0:
            faults.append("setup")
    tx = max(mids) if mids and all(y is not None for y in mids) else None
    post = ck+.035*ts
    paths = [("sp"+str(6-j), decision), ("sn"+str(6-j), 1-decision)] if j < 7 else [("d0", decision)]
    ckq = None
    for pin, level in paths:
        if (at(pin, post) < HI if level else at(pin, post) > LO):
            faults.append(pin+"_capture")
        if (at(pin, ck-50) >= TH) != bool(level):
            moved = edges(x, z[pin], TH, bool(level))
            moved = moved[(moved >= ck) & (moved <= post)]
            if len(moved) != 1:
                faults.append(pin+"_ckq")
            else:
                ckq = float(moved[0]-ck)
    ratio = None
    if ckq is not None:
        # 0xAA has ones on odd bits, 0x55 on even bits. Match the switching
        # output (XP vs XN or D0 rising vs falling) to its own reference.
        word = 170 if (7-j) % 2 == decision else 85
        ratio = ckq / reference["early_ck2q_ps"]["%d:%d" % (word, 7-j)]
        if ratio > 1.10:
            faults.append("ckq_delay")
    if [q for q in range(10) if at("Xsar.q%d" % q, pre) >= TH] != [j+2]:
        faults.append("ring")
    if at("Xsar.cdac_rst", pre) >= TH or at("smp", pre) >= TH:
        faults.append("reset_phase")
    expected = int(initial >= 0)
    if status["vectors"]:
        expected = (status["vectors"][frame][0] >> (7-j)) & 1
        if expected != decision:
            faults.append("test_vector")
    # Probe orientation is from the NOR2 into H2b. ps*A*1000/V = fF.
    c_up = 1e3*integrate(x, z["Vprobe:p"], pre, ck-.003*ts)/VDD
    c_dn = -1e3*integrate(x, z["Vprobe:p"], ck-.003*ts, nominal+.096*ts)/VDD
    return dict(frame=frame, bit=7-j, eval_ns=ev/1000, clk_ns=ck/1000, pre_cm_V=cm,
                pre_mV=initial, eval_mV=inp, expected=expected, sr=decision, polarity_diff=int(expected != decision),
                eval_rise_ps=ramp(x,z["eval"],True), eval_fall_ps=ramp(x,z["eval"],False),
                clk_eval_ps=ev-ck_f, high_ps=ef-ev, cin_up_fF=c_up, cin_down_fF=c_dn,
                raw_ps=raw-ev if raw is not None else None,
                sr50_ps=tx-ev if tx is not None else None,
                outp_slew_ps=arrivals["outp"][2], outn_slew_ps=arrivals["outn"][2],
                setup_ps=bound, window_ps=ck-ev-bound,
                ready_ps=ready-ev if ready is not None else None,
                slack_ps=slack, ckq_ps=ckq, ckq_ratio=ratio, peak_mV=change,
                bp_at_peak_mV=bp_delta, peak_at_ps=peak_at,
                end_mV=float(variation[-1]), faults="|".join(faults))

def summary(rows):
    def take(key, op=max, absolute=False):
        valid = [r for r in rows if r[key] is not None]
        if not valid:
            return None
        r = op(valid, key=lambda a: abs(a[key]) if absolute else a[key])
        return dict(value=r[key], frame=r["frame"], bit=r["bit"])
    res = dict(beats=len(rows), polarity_diffs=sum(r["polarity_diff"] for r in rows),
               sign_diffs_at_eval=sum(r["sr"] != int(r["eval_mV"] >= 0) for r in rows),
               faults=sum(bool(r["faults"]) for r in rows),
               toggled=sum(r["sr50_ps"] is not None for r in rows),
               min_slack_ps=take("slack_ps", min), min_window_ps=take("window_ps", min),
               max_abs_peak_mV=take("peak_mV", absolute=True),
               max_abs_end_mV=take("end_mV", absolute=True),
               mean_pre_cm_V=float(np.mean([r["pre_cm_V"] for r in rows])))
    for key in ("raw_ps", "ready_ps", "sr50_ps", "outp_slew_ps", "outn_slew_ps", "ckq_ps", "ckq_ratio",
                "eval_rise_ps", "eval_fall_ps", "clk_eval_ps"):
        res["max_"+key] = take(key)
    for side in ("up", "down"):
        vals = [r["cin_"+side+"_fF"] for r in rows]
        res["cin_"+side+"_fF"] = dict(mean=float(np.mean(vals)), min=min(vals), max=max(vals))
    return res


def write_csv(path, items):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
        writer.writeheader()
        for row in items:
            writer.writerow({k: ("%.12g" % v if isinstance(v, (float,np.floating)) else v)
                             for k, v in row.items()})


def analyze(wave, status, reference, out):
    if status["exit_code"] or not status["counts"] or status["counts"][0]:
        raise ValueError("No complete Spectre run")
    if (reference["c_sha256"] != status["c_sha256"] or status["corner"] != reference["corner"]
            or reference["counts"][0] or status["mode"] != "mixed"):
        raise ValueError("Incorrect receiver calibration")
    t = wave["time"]*1e12
    n, warm, ts = status["n"], status["warm"], 1e12/status["fs_Hz"]
    if (not np.all(np.diff(t) > 0) or t[0] > (warm-.01)*ts or
            t[-1] < (warm+n-.01)*ts or not all(np.all(np.isfinite(wave[k])) for k in wave.dtype.names)):
        raise ValueError("Invalid waveform or incomplete frame window")
    phase = phase_errors(t, wave, status)
    rows, samples, bad_frames = [], [], []
    for i in range(n):
        group = [check_beat(wave, t, status, reference, i, j) for j in range(8)]
        rows.extend(group)
        f = (warm+i)*ts
        start, stop = t.searchsorted([f, f+ts])
        local = wave[start:stop]
        value = lambda pin, offset: float(np.interp(f+offset*ts, t[start:stop], local[pin]))
        at = f+.99*ts
        data = {pin: value(pin, .99) for pin in DATA}
        code = sum(int(data["d%d" % k] >= TH) << k for k in range(8))
        sr = sum(r["sr"] << r["bit"] for r in group)
        issues = []
        if sr != code:
            issues.append("word_capture")
        if any(LO < v < HI for v in data.values()):
            issues.append("word_voltage")
        for phase_id, fraction in enumerate([.03,.13]):
            if ([j for j in range(10) if value("Xsar.q%d" % j, fraction) >= TH] != [phase_id]
                    or (value("Xsar.cdac_rst", fraction) >= TH) != (phase_id == 1)
                    or value("smp", fraction) < TH):
                issues.append("sample_reset")
        for j, r in enumerate(group):
            if j or i:
                last = rows[(i*8+j)-1]["sr"]
                for pin, bit in (("outp", last), ("outn", 1-last)):
                    if (value(pin, .197+.1*j) >= TH) != bit:
                        issues.append("sr_hold_D%d" % r["bit"])
            if j < 7:
                for side in "pn":
                    expected = (r["sr"] == int(side == "p"))
                    suffix = side+str(6-j)
                    if (value("s"+suffix, .94) >= TH) != expected:
                        issues.append("branch_"+suffix)
                    if (value("bp"+suffix, .94) >= TH) == expected:
                        issues.append("bottom_"+suffix)
        if issues:
            bad_frames.append(dict(frame=i, reasons=issues))
        sample = dict(time=at*1e-12, **data)
        sample.update(code=code, from_sr=sr, faults=len(issues))
        if status["test"] == "fft":
            sample["from_held"] = ideal_code(group[0]["pre_mV"]*.001)
        else:
            sample["command"] = status["vectors"][i][0]
        samples.append(sample)
    start = (warm-.01)*ts
    end = start+n*ts
    power = {k: -1e6*VDD*integrate(t, wave[k], start, end)/(end-start) for k in RAILS}
    info = dict(run=status, points=len(t), power_uW=power, total_uW=sum(power.values()),
                power_window_s=[start*1e-12, end*1e-12], phase_errors=phase,
                all=summary(rows), by_bit={"D%d"%k:summary(rows[7-k::8]) for k in range(7,-1,-1)},
                bad_frames=bad_frames,
                mismatched_words=sum(r["from_sr"] != r["code"] for r in samples),
                mismatched_held=sum(r["from_held"] != r["code"] for r in samples) if status["test"]=="fft" else None)
    info["capture_ok"] = not any(phase.values()) and not bad_frames and not info["all"]["faults"]
    if status["test"] != "fft":
        info["stimulus_mV"] = {str(mv): summary([r for r in rows if status["vectors"][r["frame"]][1] == mv])
                               for mv in sorted(set(v[1] for v in status["vectors"]))}
    info["kick_ok"] = (abs(info["all"]["max_abs_peak_mV"]["value"]) < 1.
                       if status["test"] == "kick" else None)
    info["eval_slew_ok"] = max(info["all"]["max_eval_"+s+"_ps"]["value"]
                                for s in ("rise", "fall")) < 300.
    out.mkdir(exist_ok=True, parents=True)
    write_csv(out/"beats.csv", rows)
    write_csv(out/"samples.csv", samples)
    if (status["test"] == "fft" and status["corner"] == "tt" and status["m"] == 29 and
            status["n"] >= 5 and status["fs_Hz"] == 1e7):
        # Keep the same F4/D2 slice for overlay with the diagnostic controls.
        roi = (t > 669550) & (t < 671810)
        keys = ["time", "eval", "clk", "vtop_p", "vtop_n", "outp", "outn", "Xcmp.raw_p", "Xcmp.raw_n"]
        keys += ["bp"+s+str(k) for s in "pn" for k in range(7)]
        write_csv(out/"trace.csv", [{k: float(row[k]) for k in keys} for row in wave[roi]])
    if status["test"] == "kick" and status["maxstep_ps"] == 10:
        r = max(rows, key=lambda row: abs(row["peak_mV"]))
        offset = t-r["eval_ns"]*1000
        roi = (offset > -450) & (offset < 2100)
        keys = ["eval", "cmp_p", "cmp_n", "outp", "outn", "Xcmp.raw_p", "Xcmp.raw_n"]
        part = []
        for delta, point in zip(offset[roi], wave[roi]):
            item = dict(frame=r["frame"], bit=r["bit"], t_ps=delta,
                        kick_mV=1000*(point["cmp_p"]-point["cmp_n"])-r["pre_mV"])
            item.update({k: float(point[k]) for k in keys})
            part.append(item)
        write_csv(out/"kick_trace.csv", part)
    (out/"timing.json").write_text(json.dumps(info, indent=2, allow_nan=False)+"\n")
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run", type=Path)
    ap.add_argument("--reference", type=Path, default=HERE/"bc_receiver.json")
    args = ap.parse_args()
    wave, status = read_psf(args.run)
    refs = json.loads(args.reference.read_text())
    report = analyze(wave, status, refs[status["corner"]], args.run)
    print("Timing:", report["capture_ok"], "Min slack (ps):", report["all"]["min_slack_ps"],
          "Polarity differences:", report["all"]["polarity_diffs"])
    if not report["capture_ok"] or report["kick_ok"] is False or not report["eval_slew_ok"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
