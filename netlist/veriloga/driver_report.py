#!/usr/bin/env python3
"""Audit WO-C-11 runs and reduce the data into portable CSV and JSON."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import numpy as np

import driver_sweep as sweep
from driver_sweep import HERE, TESTS, SIZES, base, run_bc
from driver_metrics import compute_fft_metrics, bc

ASSETS = HERE.parents[1]/"docs"/"assets"/"role_c"


def read_json(f):
    return json.loads(f.read_text(encoding="utf-8"))


def read_csv(f):
    with f.open(encoding="utf-8",newline="") as fp:
        return list(csv.DictReader(fp))


def clean(run):
    if run["exit_code"] != 0 or run["counts"][:2] != [0,0]:
        raise ValueError("Incomplete run or simulator warning")
    return {k:run[k] for k in ("counts","exit_code","bsim4")}


def name(case):
    c,m,cu = TESTS[case]
    return "fft_%s_m%d_%d" % (c,m,round(cu*100))


def key(r):
    return int(r["frame"]),int(r["bit"])


def digest(tag):
    frozen = (HERE/"role_c_export.scs").read_text()
    prefix = frozen.split("subckt cdac_drv_7b ")[0]
    return hashlib.sha256((prefix+sweep.resize(tag)).encode("ascii")).hexdigest()


def audit(meta,tag,case):
    c,m,cu = TESTS[case]
    assert meta["engine"] == "Spectre APS" and meta["bsim4"] == 1191
    assert meta["b_sha256"] == run_bc.B_HASH and meta["c_sha256"] == base.EXPECTED
    assert meta["variant_sha256"] == digest(tag)
    assert meta["corner"] == meta["mom"] == c and meta["temperature_C"] == base.TEMPERATURE[c]
    assert meta["fs_Hz"] == 1e7 and meta["warm"] == 2 and abs(meta["cu_F"]*1e15-cu)<1e-6
    if meta["stimulus_V"]:
        assert meta["stimulus_V"] == sweep.STEPS[:6] and meta["maxstep_ps"] == 10
    elif meta["condition"].startswith("probe_"):
        assert meta["n"]==6 and meta["fin_Hz"]==1e7*m/64 and meta["m"]==m
        assert meta["maxstep_ps"]==10 and meta["reltol"]==1e-4
    else:
        assert meta["m"] == m and meta["n"] == 64 and meta["maxstep_ps"] == 80
    return clean(meta)


def wave_info(folder,tag,case):
    s = read_json(folder/"summary.json")
    meta = s["run"]
    report = audit(meta,tag,case)
    beats = read_csv(folder/"beats.csv")
    samples = read_csv(folder/"samples.csv")
    settle = read_csv(folder/"settling.csv")
    assert len(samples)==len(settle)==meta["n"] and len(beats)==8*len(samples)
    assert all(key(b)==(i//8,7-i%8) and int(b["polarity_diff"])==
               int((float(b["pre_mV"])>=0)!=bool(int(b["sr"]))) for i,b in enumerate(beats))
    fault = Counter(k for b in beats for k in b["faults"].split("|") if k)
    assert sum(int(x["code"])!=int(x["from_sr"]) for x in samples)==s["mismatched_words"]
    result = dict(simulator=report, points=s["points"], beats=len(beats),
                  polarity=sum(int(b["polarity_diff"]) for b in beats),
                  word_capture_errors=s["mismatched_words"], phase_errors=sum(s["phase_errors"].values()),
                  frame_faults=len(s["bad_frames"]), fault_types=dict(fault),
                  capture_ok=s["capture_ok"], min_slack_ps=s["all"]["min_slack_ps"]["value"],
                  max_ckq_ratio=s["all"]["max_ckq_ratio"]["value"], held_code_diffs=s["mismatched_held"],
                  peak_code_error=s["peak_code_error"], rails_uW=s["power_uW"], total_uW=s["total_uW"])
    assert result["polarity"]==s["all"]["polarity_diffs"]
    assert abs(sum(s["power_uW"].values())-s["total_uW"])<1e-6
    assert abs(s["power_window_s"][0]-1.99e-7)<1e-15
    assert abs(s["power_window_s"][1]-(meta["n"]+1.99)*1e-7)<1e-15
    fields = ["bp6_7_ps","bp6_1_ps","top7_ps","top1_ps","step_error_mV","tail_pp_mV"]
    if meta["stimulus_V"]:
        assert s["full_reset_frames"] == list(range(4))
        assert set(z["reset_bank"] for z in settle)=={"p","n"}
        fields += ["reset_all7_ps","q1_track1_ps","q1_end_mV","top_peak_V"]
    else:
        fft = compute_fft_metrics([int(r["code"]) for r in samples],meta["fs_Hz"],meta["m"],"rect")
        assert all(abs(fft[k]-v)<1e-6 for k,v in s["fft"].items())
        result["fft"]=s["fft"]
        # Diagnostic fit only. The FFT above always uses actual uncorrected words.
        x=np.array([float(r["pre_mV"])*128/1800 for r in beats[::8]])
        y=np.array([int(r["code"])-127.5 for r in samples])
        gain,offset=np.polyfit(x,y,1)
        result["held_fit"]=dict(gain_error_pct=float(100*(gain-1)), offset_LSB=float(offset),
            rms_LSB=float(np.sqrt(np.mean((y-x)**2))),
            residual_rms_LSB=float(np.sqrt(np.mean((y-gain*x-offset)**2))))
    result["worst"] = {}
    for field in fields:
        values = [abs(float(z[field])) for z in settle if z[field]]
        assert len(values)==len(settle), (tag,case,field,"threshold never reached")
        result["worst"][field]=max(values)
    result["ideal_7mV_misses"]=sum(not z["ideal_step7_ps"] for z in settle)
    return result,beats,samples,settle


def align(control,candidate,tag,case):
    old = control[1]
    new = candidate[1]
    samples = candidate[2]
    details = []
    counts = Counter(dict(removed=0,persisted=0,added=0,prefix_changed=0,removed_same_prefix=0,
                          removed_stable_sign=0,persisted_flipped_sign=0))
    for i,(a,b) in enumerate(zip(old,new)):
        assert key(a)==key(b)
        f,bit=key(a)
        previous = slice(8*f,i)
        same = all(x["sr"]==y["sr"] for x,y in zip(old[previous],new[previous]))
        counts["prefix_changed"]+=int(not same)
        change = {(0,0):"clear",(1,0):"removed",(1,1):"persisted",(0,1):"added"}[
            int(a["polarity_diff"]),int(b["polarity_diff"])]
        if change!="clear":
            counts[change]+=1
        if change=="removed" and same:
            counts["removed_same_prefix"]+=1
        stable=(float(a["pre_mV"])>=0)==(float(b["pre_mV"])>=0)
        if change=="removed" and stable:
            counts["removed_stable_sign"]+=1
        if change=="persisted" and not stable:
            counts["persisted_flipped_sign"]+=1
        details.append(dict(tag=tag,case=case,frame=f,bit=bit,event=change,same_prefix=int(same),
                            old_pre_mV=a["pre_mV"],old_sr=a["sr"],same_sign=int(stable),
                            pre_mV=b["pre_mV"],sr=b["sr"],polarity_diff=b["polarity_diff"],
                            peak_mV=b["peak_mV"],bp_at_peak_mV=b["bp_at_peak_mV"],
                            slack_ps=b["slack_ps"],faults=b["faults"]))
    counts["changed_codes"]=sum(a["code"]!=b["code"] for a,b in zip(control[2],samples))
    assert counts["removed"]+counts["persisted"]==control[0]["polarity"]
    assert counts["added"]+counts["persisted"]==candidate[0]["polarity"]
    return details,dict(counts)


def reduce(root,out):
    out.mkdir(parents=True,exist_ok=True)
    c10 = read_csv(ASSETS/"bc_beats.csv")
    tests = read_json(ASSETS/"w2_bc_metrics.json")["tests"]
    assert digest("stock")==base.EXPECTED
    history = {}
    original = set()
    for case in TESTS:
        old = wave_info(root/"baseline"/("stock_fft_"+case),"stock",case)
        published = [r for r in c10 if r["case"]==name(case)]
        assert len(published)==512
        for a,b in zip(published,old[1]):
            assert key(a)==key(b) and a["sr"]==b["sr"] and abs(float(a["pre_mV"])-float(b["pre_mV"]))<.001
            if int(a["polarity_diff"]):
                original.add((case,)+key(a))
        assert abs(old[0]["total_uW"]-tests[name(case)]["total_uW"])<.001
        history[case]=old
    assert len(original)==66
    z,review,zchecks,checks = [],[],{},{}
    for corner in ("tt","ss","ff"):
        d=root/"zdata"/("z_"+corner)
        zchecks[corner]=clean(read_json(d/"run.json"))
        z.extend(read_csv(d/"z.csv"))
    for case in TESTS:
        d=root/"replay"/case
        checks[case]=clean(read_json(d/"run.json"))
        review.extend(read_csv(d/"review.csv"))
    index={(r["tag"],r["corner"],r["state"],int(r["bit"]),float(r["freq_Hz"])):r for r in z}
    assert len(index)==len(z)==len(SIZES)*3*14*5
    assert len(review)==len(original)*len(SIZES)
    variants={}
    for tag in SIZES:
        runs = [r for r in review if r["tag"]==tag]
        assert all(int(r["valid"]) for r in runs)
        assert set((r["case"],)+key(r) for r in runs)==original
        for a in runs:
            f,b=key(a)
            ref=history[a["case"]][1][f*8+7-b]
            assert abs(float(a["original_pre_mV"])-float(ref["pre_mV"]))<1e-5
            assert int(a["old_sr"])==int(ref["sr"])
            assert (float(a["pre_mV"])>=0)!=bool(int(a["old_sr"]))
            assert int(a["diff"])==int((float(a["pre_mV"])>=0)!=bool(int(a["op"])))
        cnt=sum(int(r["diff"]) for r in runs)
        assert tag!="stock" or cnt==66
        v = dict(widths_um=sweep.widths(tag),variant_sha256=digest(tag),remaining_fixed=cnt,
                 removed_fixed=66-cnt,fixed_peak_abs_mV=max(abs(float(r["peak_mV"])) for r in runs),
                 R64_ohm={c:{s:float(index[tag,c,s,6,1.]["real_ohm"]) for s in "NP"}
                          for c in ("tt","ss","ff")})
        variants[tag]=v
    bc.write_csv(out/"driver_zout.csv",z)
    bc.write_csv(out/"driver_replay.csv",review)
    tests_out = {"stock":{}}
    detail,samples,stress,sanity,traces = [],[],[],{},[]
    for case,old in history.items():
        tests_out["stock"][case] = old[0]
    cases = [(tag,case,root/"runs"/(tag+"_fft_"+case)) for tag in SIZES for case in TESTS]
    for tag,case,d in cases:
        if tag=="stock":
            run=history[case]
            if (d/"summary.json").exists():
                check=wave_info(d,tag,case)
                sanity[case]=dict(simulator=check[0]["simulator"],
                    changed_codes=sum(a["code"]!=b["code"] for a,b in zip(run[2],check[2])),
                    sign_events_changed=sum(a["polarity_diff"]!=b["polarity_diff"] for a,b in zip(run[1],check[1])),
                    power_delta_uW=check[0]["total_uW"]-run[0]["total_uW"])
        elif (d/"summary.json").exists():
            run=wave_info(d,tag,case)
        else:
            continue
        aligned,events=align(history[case],run,tag,case)
        detail.extend(aligned)
        val=dict(run[0],events=events)
        if case=="tt29":
            # Same physical F4/D2 segment used in WO-C-10. Retain the
            # simulator time points, referenced to clk falling at 670 ns.
            path=(root/"baseline"/"stock_fft_tt29" if tag=="stock" else d)/"trace.csv"
            raw=read_csv(path)
            mv=[(float(r["vtop_p"])-float(r["vtop_n"]))*1000 for r in raw]
            val["F4_D2"]=dict(min_mV=min(mv),max_mV=max(mv),sr=int(run[1][37]["sr"]),
                              pre_mV=float(run[1][37]["pre_mV"]))
            t=np.array([float(r["time"])*1e12-670000 for r in raw])
            assert t.min() <= -300 and t.max() > 1500
            def motion(pin):
                v=np.array([float(r[pin]) for r in raw])
                return 1e3*(v-np.interp(-300,t,v))
            weighted=sum((motion("bpp%d"%i)-motion("bpn%d"%i))*(2**i/128.) for i in range(7))
            val["F4_D2"]["max_positive_weighted_bp_mV"]=float(max(weighted))
            val["F4_D2"]["bp6_delta_at_clk_fall_plus_300ps_mV"]={
                pin:float(np.interp(300,t,motion(pin))) for pin in ("bpp6","bpn6")}
            for r,x in zip(raw,mv):
                traces.append(dict(tag=tag,t_ps=float(r["time"])*1e12-670000,vin_diff_mV=x,
                                   eval_V=r["eval"],outp_V=r["outp"],outn_V=r["outn"],
                                   **{k:v for k,v in r.items() if k.startswith("bp")}))
        tests_out.setdefault(tag,{})[case]=val
        for i,r in enumerate(run[2]):
            samples.append(dict(tag=tag,case=case,frame=i,code=r["code"],from_sr=r["from_sr"],
                                from_held=r["from_held"],bp6_7_ps=run[3][i]["bp6_7_ps"],
                                top1_ps=run[3][i]["top1_ps"],step_error_mV=run[3][i]["step_error_mV"]))
    for tag in SIZES:
        d=root/"runs"/(tag+"_stress_sshi")
        if not (d/"summary.json").exists():
            continue
        data=wave_info(d,tag,"sshi")
        variants[tag]["stress_sshi"]=data[0]
        stress.extend(dict(tag=tag,**r) for r in data[3])
    if stress:
        bc.write_csv(out/"driver_reset.csv",stress)
    bc.write_csv(out/"driver_d2.csv",traces)
    bc.write_csv(out/"driver_beats.csv",detail)
    bc.write_csv(out/"driver_codes.csv",samples)
    totals={}
    for tag,group in tests_out.items():
        def avg(what):
            return sum(what(r) for r in group.values())/len(group)
        stats=dict(cases=list(group),beats=sum(r["beats"] for r in group.values()),
                   remaining=sum(r["polarity"] for r in group.values()),
                   originally=sum(history[c][0]["polarity"] for c in group),
                   power_uW=avg(lambda r:r["total_uW"]),
                   C_power_uW=avg(lambda r:r["rails_uW"]["VD:p"]+r["rails_uW"]["VR:p"]),
                   baseline_uW=sum(history[c][0]["total_uW"] for c in group)/len(group),
                   min_ENOB=min(r["fft"]["ENOB"] for r in group.values()),
                   mean_fit_gain_error_pct=avg(lambda r:r["held_fit"]["gain_error_pct"]),
                   mean_fit_residual_LSB=avg(lambda r:r["held_fit"]["residual_rms_LSB"]),
                   min_slack_ps=min(r["min_slack_ps"] for r in group.values()),
                   held_code_diffs=sum(r["held_code_diffs"] for r in group.values()),
                   peak_code_error=max(r["peak_code_error"] for r in group.values()),
                   word_capture_errors=sum(r["word_capture_errors"] for r in group.values()),
                   phase_errors=sum(r["phase_errors"] for r in group.values()),
                   capture_ok=all(r["capture_ok"] for r in group.values()))
        for field in ("removed","persisted","added","removed_same_prefix","removed_stable_sign",
                      "persisted_flipped_sign","changed_codes","prefix_changed"):
            stats[field]=sum(r["events"][field] for r in group.values())
        stats["net_reduction"]=stats["originally"]-stats["remaining"]
        stats["power_delta_uW"]=stats["power_uW"]-stats["baseline_uW"]
        totals[tag]=stats
    precise={}
    probe_rows=[]
    for folder in sorted((root/"runs").glob("*_probe_*")):
        if not (folder/"summary.json").is_file():
            continue
        tag,case=folder.name.split("_probe_")
        probe=read_json(folder/"summary.json")
        run_checked=audit(probe["run"],tag,case)
        normal=root/"runs"/(tag+"_fft_"+case)
        old=read_csv(normal/"beats.csv")[:48]
        fine=read_csv(folder/"beats.csv")
        assert len(fine)==len(old)==48 and [key(x) for x in old]==[key(x) for x in fine]
        changed=sum(a["polarity_diff"]!=b["polarity_diff"] for a,b in zip(old,fine))
        precise[folder.name]=dict(simulator=run_checked,beats=len(fine),
            sign_events_changed=changed,changed_sr=sum(a["sr"]!=b["sr"] for a,b in zip(old,fine)),
            original_count=sum(int(a["polarity_diff"]) for a in old),
            fine_count=probe["all"]["polarity_diffs"],capture_ok=probe["capture_ok"])
        for a,b in zip(old,fine):
            probe_rows.append(dict(tag=tag,case=case,frame=a["frame"],bit=a["bit"],
                pre80_mV=a["pre_mV"],pre10_mV=b["pre_mV"],peak80_mV=a["peak_mV"],peak10_mV=b["peak_mV"],
                sr80=a["sr"],sr10=b["sr"],event80=a["polarity_diff"],event10=b["polarity_diff"]))
    if probe_rows:
        bc.write_csv(out/"driver_precision.csv",probe_rows)
    new_runs=list(zchecks.values())+list(checks.values())
    new_runs += [test["simulator"] for test in precise.values()]
    new_runs += [x["stress_sshi"]["simulator"] for x in variants.values() if "stress_sshi" in x]
    new_runs += [test["simulator"] for tag,group in tests_out.items() if tag!="stock" for test in group.values()]
    new_runs += [control["simulator"] for control in sanity.values()]
    coverage=dict(new_spectre_runs=len(new_runs),errors=sum(x["counts"][0] for x in new_runs),
        warnings=sum(x["counts"][1] for x in new_runs),notices=sum(x["counts"][2] for x in new_runs),
        baselines_reanalyzed=len(history),ac_points=len(z),fixed_input_decisions=len(review),
        full_loop_conditions={t:len(g) for t,g in tests_out.items()},
        stress_variants=[k for k in variants if "stress_sshi" in variants[k]])
    report=dict(order_id="WO-C-11",coverage=coverage,
                model="Spectre schematic pre-layout; ideal switches and linear floating capacitors",
                source=dict(B=run_bc.B_HASH,C=base.EXPECTED,source_cases={c:name(c) for c in TESTS}),
                nominal=dict(VDD_V=1.8,fs_Hz=10000000,clock_Hz=100000000,warmup=2,n=64,
                             temperature_C=base.TEMPERATURE,geometry="W in um, array order 0..6, L=0.18 um"),
                methods=dict(power="VD+VR+VA, 199..6599 ns for FFT, arithmetic mean over reported cases",
                    compare="key=condition/frame/bit. Reference=sign(Vtop_p-Vtop_n) 300 ps before clk falling",
                    settling="From actual clk rising to last entry. Top dynamic target is differential at 29.7 ns; step_error compares this value to nominal 900 mV step.",
                    replay="Only 66 historical disagreements. Fixed prior bits, pre-eval voltage and CM; 44/42 fF SR loads. Does not test new events.",
                    held_fit="Per record fit code minus 127.5 vs 128*differential input before D7/1.8. Not used to correct FFT.",
                    Z="Unloaded rail, 1 A AC probe. N pulls low, P pulls high. R64 is real part at 1 Hz."),
                ac_runs=zchecks,replay_runs=checks,precision=precise,
                max_replay_error_mV={k:max(abs(float(r[k])) for r in review) for k in ("delta_pre_mV","delta_cm_mV")},
                variants=variants,control_repeat=sanity,full_loop=tests_out,totals=totals)
    (out/"w2_driver_sweep.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    print(json.dumps(reduce(args.root,args.out)["totals"],indent=2))
