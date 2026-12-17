#!/usr/bin/env python3
"""Render an exported coherent record with the same decoder and FFT as the team CLI."""
import argparse
import json
import math
from run_closedloop import capacitance, TEMPERATURE
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["ideal", "mixed"])
    parser.add_argument("csv", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    here = Path(__file__).resolve().parent
    parser.add_argument("--repo", type=Path, default=here if (here/"sim").is_dir() else here.parent.parent)
    parser.add_argument("--fs", type=float)
    parser.add_argument("--n", type=int)
    parser.add_argument("--m", type=int)
    parser.add_argument("--cu", type=capacitance)
    parser.add_argument("--corner", choices=sorted(TEMPERATURE))
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve()))
    from sim.eval_cadence_csv import read_codes, compute_fft_metrics

    meta = args.csv.with_name("run.json")
    data = json.loads(meta.read_text()) if meta.is_file() and args.csv.name == "samples.csv" else {}
    if data.get("stress") or data.get("ramp") or data.get("mode", args.mode) != args.mode:
        parser.error("Select an FFT run of the requested mode")
    fs = args.fs if args.fs is not None else data.get("fs_Hz", 10e6)
    n = args.n if args.n is not None else data.get("n", 32 if data.get("short") else 64)
    m = args.m if args.m is not None else data.get("m", 9 if data.get("short") else 19)
    cu = args.cu if args.cu is not None else data.get("cu_F", 20e-15)
    corner = args.corner or data.get("corner", "tt")
    if not (math.isfinite(fs) and fs > 0 and n >= 8 and 0 < 2*m < n and math.gcd(n,m) == 1):
        parser.error("Check fs, N and coherent input bin M")
    for key, value in dict(fs_Hz=fs, n=n, m=m, corner=corner).items():
        if key in data and value != data[key]:
            parser.error("Parameter disagrees with run.json: " + key)
    if "cu_F" in data and not math.isclose(cu, data["cu_F"]):
        parser.error("Cu disagrees with run.json")
    codes = read_codes(args.csv, ts=1/fs, vth=.9, count=n)
    result = compute_fft_metrics(codes, fs, m, "rect")
    x, y = result["freqs"]/1e6, result["psd_dB"]
    valid = (x > 0) & np.isfinite(y)
    other = valid & (np.arange(len(x)) != m)
    spur = int(np.argmax(np.where(other, y, -np.inf))) if other.any() else None
    mixed = args.mode == "mixed"
    tag = "T2" if mixed else "T1"
    title = "Mixed loop with transistor-level Role C" if mixed else "Ideal Verilog-A loop"
    kind = "1,166 BSIM4 devices   /   "+corner.upper() if mixed else "Behavioral logic and drivers"
    subtitle = "{}   /   {} °C, 1.8 V   /   128 × {:g} fF per side   /   {:.5f} MHz input".format(
        kind, TEMPERATURE[corner], cu*1e15, fs*m/n/1e6)
    color = "#087b72" if mixed else "#17579a"
    ink, muted, pale, orange = "#122c44", "#476175", "#dce5ec", "#b04a0a"
    fig = plt.figure(figsize=(11.2, 6.45), facecolor="white")
    fig.text(.061, .914, tag, size=14, color="white", weight="bold",
             bbox=dict(boxstyle="round,pad=.27", facecolor=color, edgecolor="none"))
    fig.text(.122, .912, title, size=20, color=ink, weight="bold")
    fig.text(.062, .850, subtitle, fontsize=11.5, color=muted)
    ax = fig.add_axes([.089, .222, .637, .535])
    ax.set(xlim=(0, fs/2e6*1.012), ylim=(-90, 6), xlabel="Frequency (MHz)", ylabel="Bin power (dBFS)")
    ax.xaxis.set_major_locator(MultipleLocator(fs/2e6/10))
    ax.yaxis.set_major_locator(MultipleLocator(15))
    ax.grid(axis="y", color=pale, linewidth=.85)
    ax.set_axisbelow(True)
    for side, spine in ax.spines.items():
        spine.set_visible(side in ("bottom", "left"))
        spine.set_color("#a3b5c3")
    ax.tick_params(colors=muted, labelsize=10)
    for label in (ax.xaxis.label, ax.yaxis.label):
        label.set_color(ink)
        label.set_size(11)
    for j in np.nonzero(valid)[0]:
        c = color if j == m else (orange if j == spur else "#63839f")
        ax.vlines(x[j], -90, y[j], colors=c, lw=2.6 if j in (m, spur) else 1.7)
        ax.plot(x[j], y[j], "o", color=c, ms=5.3 if j in (m, spur) else 3.8)
    for j, name, yy, c in [(m, "Input tone", -15, color), (spur, "Largest spur", -39, orange)]:
        if j is None:
            continue
        sign = 1 if x[j] < .48*fs/2e6 else -1
        text = "{}   /   bin {}\n{:.5f} MHz   ·   {:.2f} dBFS".format(name, j, x[j], y[j])
        ax.annotate(text, (x[j], y[j]), (x[j]+sign*.05*fs/2e6, yy), color=c,
                    ha="left" if sign>0 else "right", va="center",
                    fontsize=10.6, linespacing=1.5, weight="normal",
                    arrowprops=dict(arrowstyle="-", color=c, lw=1.1, shrinkB=5))
    for i, key in enumerate(("ENOB", "SNDR_dB", "SFDR_dB", "SNR_dB")):
        unit = " bit" if not i else " dB"
        value = format(result[key], ".3f" if i else ".4f") + unit
        fig.text(.772, .717-i*.14, key.split("_")[0], size=10.6, color=muted, weight="bold")
        fig.text(.772, .657-i*.14, value, size=16, weight="bold", color=color if not i else ink)
    fig.text(.062, .061, "{:g} MS/s    ·    N = {}    ·    M = {}    ·    99% FS    ·    Rectangular window".format(fs/1e6, n, m),
             size=10.5, color=ink)
    fig.text(.954, .061, "DC and zero-power bins omitted", size=9.4, ha="right", color=muted)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    main()
