#!/usr/bin/env python3
"""Collect one suite's exported tables. No waveform or model directory is required."""
import argparse
import csv
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from bc_timing import write_csv
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"sim"))
from eval_cadence_csv import read_codes
from fft_metrics import compute_fft_metrics

COLORS = {"tt":"#12608c", "ss":"#bc551a", "ff":"#008677"}
INK = "#152e44"


def label(run):
    name = "{}_{}".format(run["test"], run["corner"])
    if run["test"] == "fft":
        name += "_m%d_%d" % (run["m"], round(run["cu_F"]*1e17))
    if run["maxstep_ps"] == 10:
        name += "_fine"
    if run.get("isolate"):
        name += "_iso"
    if run.get("stiff_bp"):
        name += "_bp"
    return name


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def use_axes(ax, title, y):
    ax.set_title(title, loc="left", fontweight="bold", fontsize=12, color=INK, pad=11)
    ax.set_ylabel(y)
    ax.grid(axis="y", color="#dce4eb", lw=.7)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#c8d4dd")
    ax.set_axisbelow(True)


def overview(data, spectra, dest):
    group = {k: data.get("fft_"+k+"_m29_3560") for k in COLORS}
    if not all(group.values()) or not all("direct_"+k in data for k in COLORS):
        return
    if any(v["run"]["n"] != 64 or v["run"]["fs_Hz"] != 1e7 for v in group.values()):
        return
    fig, axes = plt.subplots(2,2,figsize=(13,8.2))
    fig.subplots_adjust(top=.84, bottom=.125, left=.075, right=.972, hspace=.48, wspace=.25)
    fig.text(.055,.937,"H2b + SAR   /   Timing and conversion", fontsize=20, weight="bold", color=INK)
    fig.text(.055,.89,"Spectre APS     1.8 V   ·   10 MS/s   ·   100 MHz clock   ·   ideal sampler + 128 × 35.60 fF per side   ·   64 samples at 4.53125 MHz", fontsize=11, color="#385c74")
    for ax,title,y in zip(axes.ravel(),["A    Minimum setup margin","B    Decision before capture",
                       "C    Floating top plates during evaluation","D    Coherent output spectrum"],
                       ["Margin (ns)","Core + SR ready (ns)","Max. |Δ differential| (mV)","Power (dBFS / bin)"]):
        use_axes(ax,title,y)
    ticks = ["D%d"%k for k in range(7,-1,-1)]
    for index, (corner, color) in enumerate(COLORS.items()):
        case = group[corner]
        legend = corner.upper()+(" 85 °C" if corner=="ss" else " 27 °C")
        for ax, metric, scale in zip(axes.ravel()[:3],["min_slack_ps","max_ready_ps","max_abs_peak_mV"],[.001,.001,1]):
            vals = [abs(case["bits"][k][metric])*scale for k in ticks]
            ax.plot(ticks, vals, "o-", ms=5, lw=2, label=legend,color=color)
        spec = spectra["fft_"+corner+"_m29_3560"]
        freq = spec["freqs"][1:]/1e6
        level = np.maximum(-110,spec["psd_dB"][1:])
        axes[1,1].vlines(freq, -110, level, color=color, lw=1, alpha=.5)
        axes[1,1].plot(freq, level, ["o","s","^"][index], ms=4, color=color,
                       label="{}   {:.3f} bit".format(corner.upper(),spec["ENOB"]))
    axes[0,0].legend(frameon=False,loc="lower left",ncol=3,fontsize=9)
    axes[0,0].set_ylim(0,5)
    axes[0,1].set_ylim(bottom=0)
    axes[1,0].set_ylim(bottom=0)
    axes[1,1].set(xlim=(0,5.1),ylim=(-110,6),xlabel="Frequency (MHz)")
    axes[1,1].legend(frameon=False,ncol=1,loc="upper left",fontsize=9)
    fig.text(.055,.04,"A–C use real B+C in the floating-array loop. Panel C includes driver motion, distinct from the isolated 2.56 pF comparator test.",color="#385c74",fontsize=10)
    fig.savefig(dest/"bc_timing_fft.png", dpi=185, facecolor="white")
    plt.close(fig)


def overlay(traces, dest):
    keys = ["fft_tt_m29_3560_fine"+x for x in ("","_bp","_iso")]
    if not all(k in traces for k in keys):
        return
    fig, (a,b,c) = plt.subplots(3,1,figsize=(11,8.5),sharex=True)
    fig.subplots_adjust(top=.855,bottom=.123,left=.10,right=.969,hspace=.45)
    fig.text(.065,.94,"Decision polarity   /   Frame 4 · D2",weight="bold",color=INK,fontsize=19)
    fig.text(.065,.90,"TT 27 °C   ·   4.53125 MHz   ·   10 ps maximum step   ·   all traces aligned to the falling clock edge at 670 ns",fontsize=10.5,color="#385c74")
    for ax,title,y in [(a,"A   Differential voltage at the comparator input","mV"),
                       (b,"B   Peak motion in the original circuit","Change (mV)"),
                       (c,"C   SR output in each run","outp (V)")]:
        use_axes(ax,title,y)
        ax.axvline(0,ls=":",lw=1,color=INK)
    for i,(key,name,color) in enumerate(zip(keys,["Real B+C","Stiff bottom plates","Isolated B input"],
                                             ["#bc551a","#008677","#12608c"])):
        trace = traces[key]
        v = lambda k: np.array([float(row[k]) for row in trace])
        x = v("time")*1e12-670000
        y = (v("vtop_p")-v("vtop_n"))*1e3
        a.plot(x,y,lw=2,color=color,label=name)
        c.plot(x,v("outp"),lw=2,color=color,ls=["-","--",":"][i])
        if not i:
            bottom = sum((v("bpp%d"%j)-v("bpn%d"%j))*2**j/128 for j in range(7))*1e3
            b.plot(x,y-np.interp(-300,x,y),color=color,lw=2.4,label="Top differential")
            b.plot(x,bottom-np.interp(-300,x,bottom),color="#12608c",lw=1.5,ls="--",label="Weighted bottom differential")
    a.axhline(0,color="#6b7786",ls="--",lw=.85)
    a.set_ylim(-7.5,10)
    a.legend(loc="upper right",frameon=False,ncol=3,fontsize=9)
    b.legend(loc="upper right",frameon=False,fontsize=9)
    c.set(xlim=(-380,1550),xlabel="Time from clk falling through 0.9 V (ps)",ylim=(-.2,2.0))
    fig.text(.065,.034,"Unity buffers are diagnostic controls. They alter loading, and are excluded from all performance and power results.",fontsize=10,color="#385c74")
    fig.savefig(dest/"bc_d2_interaction.png",dpi=190,facecolor="white")
    plt.close(fig)

def kick_plot(data, traces, dest):
    if not all("kick_"+c+"_fine" in traces for c in COLORS):
        return
    fig, (a,b) = plt.subplots(1,2,figsize=(13,5.5))
    fig.subplots_adjust(top=.75,bottom=.23,left=.075,right=.98,wspace=.22)
    fig.text(.055,.915,"H2b   /   Isolated differential kickback",fontsize=19,weight="bold",color=INK)
    fig.text(.055,.84,"2.56 pF per input   ·   10 ps maximum step   ·   144 decisions per corner   ·   0.1, 0.5 and 2 mV differential input",fontsize=11,color="#385c74")
    use_axes(a,"A    Worst absolute transient by bit","Peak magnitude (mV)")
    use_axes(b,"B    Worst event per corner","Signed change (mV)")
    ticks = ["D%d" % k for k in range(7,-1,-1)]
    for c,color in COLORS.items():
        case = "kick_"+c+"_fine"
        r = traces[case]
        a.plot(ticks,[abs(data[case]["bits"][k]["max_abs_peak_mV"]) for k in ticks], "o-", lw=2,
               color=color,label=c.upper())
        b.plot([float(row["t_ps"]) for row in r], [float(row["kick_mV"]) for row in r],
               color=color,lw=1.7,label="{}  F{} D{}".format(c.upper(),r[0]["frame"],r[0]["bit"]))
    for ax in a,b:
        ax.axhline(1,color=INK,ls="--",lw=1)
        ax.legend(frameon=False,ncol=3,fontsize=9,loc="lower center")
    b.axhline(-1,color=INK,ls="--",lw=1)
    b.axvline(0,color=INK,ls=":",lw=.85)
    b.set(xlim=(-150,1380),ylim=(-1.8,1.4),xlabel="Time from eval rising through 0.9 V (ps)")
    a.set_ylim(0,1.25)
    fig.text(.055,.057,"Dashed lines mark the 1 mV limit. Each waveform uses its own pre-evaluation baseline. Frame numbers start at zero.",fontsize=10,color="#385c74")
    fig.savefig(dest/"bc_kickback.png",dpi=185,facecolor="white")
    plt.close(fig)


def collect(root, dest):
    results, spectra, traces = {}, {}, {}
    beat_table, frame_table, trace_table, kick_table = [], [], [], []
    refs = json.loads((HERE/"bc_receiver.json").read_text())
    signatures = set()
    for file in sorted(root.rglob("timing.json")):
        info = json.loads(file.read_text())
        run = info["run"]
        name = label(run)
        if name in results:
            raise ValueError("Repeated condition "+name+" (use one results directory per revision)")
        signatures.add((run["b_sha256"],run["c_sha256"],run["fs_Hz"]))
        if len(signatures) > 1:
            raise ValueError("B/C revisions or clock rates differ")
        if run["n"] < 1 or run["counts"][0] or run["exit_code"]:
            raise ValueError("Incomplete Spectre run "+name)
        folder = file.parent
        beats = table(folder/"beats.csv")
        samples = table(folder/"samples.csv")
        if (len(beats)!=8*run["n"] or len(samples)!=run["n"] or
                any(int(v["frame"])*8+7-int(v["bit"])!=i for i,v in enumerate(beats))):
            raise ValueError("Incomplete beat export "+name)
        beat_table.extend(dict(case=name,**r) for r in beats)
        for i,r in enumerate(samples):
            frame_table.append(dict(case=name,frame=i,**r))
        if (folder/"trace.csv").is_file():
            traces[name] = table(folder/"trace.csv")
            trace_table.extend(dict(case=name,**r) for r in traces[name])
        if (folder/"kick_trace.csv").is_file():
            traces[name] = table(folder/"kick_trace.csv")
            kick_table.extend(dict(case=name,**r) for r in traces[name])
        case = {k:info[k] for k in ("points","capture_ok","kick_ok","eval_slew_ok","phase_errors",
                  "bad_frames","mismatched_words","mismatched_held","power_window_s","all")}
        case["run"] = {k:v for k,v in run.items() if k!="vectors"}
        case["bits"] = {k:{metric:(obj["value"] if isinstance(obj,dict) and "value" in obj else obj)
                            for metric,obj in stats.items() if not metric.startswith("cin_")}
                        for k,stats in info["by_bit"].items()}
        if "stimulus_mV" in info:
            case["stimulus_mV"] = {}
            for mv,group in info["stimulus_mV"].items():
                case["stimulus_mV"][mv] = {k:group[k] for k in
                     ("beats","polarity_diffs","max_abs_peak_mV","max_sr50_ps","min_slack_ps")}
        if run["test"]=="kick":
            case["kick_limit_hits"] = sum(abs(float(r["peak_mV"]))>=1 for r in beats)
        if run["test"]!="fft":
            at2 = [float(r["sr50_ps"]) for r in beats if r["bit"]=="7" and r["sr50_ps"]
                   and run["vectors"][int(r["frame"])][1]==2.]
            case["d7_2mV_max_ps"] = max(at2) if at2 else None
            if run["test"]=="direct":
                case["d7_2mV_under_1ns"] = bool(at2) and max(at2) < 1000.
        diagnostic = run.get("isolate") or run.get("stiff_bp") or run.get("tone_n",run["n"])!=run["n"]
        if not diagnostic:
            case.update(power_uW=info["power_uW"], total_uW=info["total_uW"])
        if run["test"]=="fft" and not diagnostic:
            case["worst_held_code_error"] = max(abs(int(s["code"])-int(s["from_held"])) for s in samples)
            codes = read_codes(folder/"samples.csv", ts=1/run["fs_Hz"], count=run["n"])
            if not np.array_equal(codes,[int(r["code"]) for r in samples]):
                raise ValueError("D-bus re-decode disagreement "+name)
            spec = compute_fft_metrics(codes,run["fs_Hz"],run["m"],"rect")
            spectra[name] = spec
            case["fft"] = {k:float(spec[k]) for k in ("ENOB","SNDR_dB","SFDR_dB","SNR_dB")}
        results[name] = case
    if not results:
        raise ValueError("No timing.json found under "+str(root))
    dest.mkdir(parents=True,exist_ok=True)
    overview(results,spectra,dest)
    overlay(traces,dest)
    kick_plot(results,traces,dest)
    write_csv(dest/"bc_beats.csv",beat_table)
    columns = list(dict.fromkeys(k for row in frame_table for k in row))
    write_csv(dest/"bc_samples.csv", [{k:r.get(k,"") for k in columns} for r in frame_table])
    if trace_table:
        write_csv(dest/"bc_d2_trace.csv",trace_table)
    if kick_table:
        write_csv(dest/"bc_kick_trace.csv",kick_table)
    info = dict(order_id="WO-C-10", supply_V=1.8, simulator="Spectre APS", edge_ps=100,
                baseline="Frozen H2b + SR, SAR + dual drivers, ideal track switches and 128 linear Cu per side",
                scope="No extracted parasitics, mismatch, transient noise or transistor-level A",
                receiver_lead_ps={k:v["lead_ps"] for k,v in refs.items()},
                definitions=dict(slack_ps="clk rise minus max(raw valid, last relevant SR 90/10% valid) minus tested lead",
                                 sr50_ps="eval 50% to last switching receiving input at 50%; blank on repeats",
                                 polarity_diffs="SR vs differential sign 0.03 clock periods before clk fall",
                                 peak_mV="signed peak differential change from pre to 50 ps before capture",
                                 cin_up_fF="integrated B-side eval current over rising half-cycle / 1.8 V",
                                 power_order=["VA:p = B", "VD:p = C logic", "VR:p = drivers and reference"]),
                tests=results)
    (dest/"w2_bc_metrics.json").write_text(json.dumps(info,indent=2,allow_nan=False)+"\n")
    for k,x in results.items():
        print(k,"capture",x["capture_ok"],"kick",x["kick_ok"],"D7_1ns",x.get("d7_2mV_under_1ns"),
              "review",x["all"]["polarity_diffs"],
              "ENOB",x.get("fft",{}).get("ENOB"))
    return all(x["capture_ok"] and x["kick_ok"] is not False and x["eval_slew_ok"] and
               x.get("d7_2mV_under_1ns", True) for x in results.values())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("results", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    sys.exit(0 if collect(args.results,args.output) else 2)
