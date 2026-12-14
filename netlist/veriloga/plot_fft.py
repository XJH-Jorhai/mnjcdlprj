#!/usr/bin/env python3
"""Render the 64-point example with the same decoder and FFT as the team CLI."""
import argparse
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
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve()))
    from sim.eval_cadence_csv import read_codes, compute_fft_metrics

    codes = read_codes(args.csv, ts=1e-7, vth=.9, count=64)
    result = compute_fft_metrics(codes, 1e7, 19, "rect")
    x, y = result["freqs"]/1e6, result["psd_dB"]
    valid = (x > 0) & np.isfinite(y)
    spur = int(np.argmax(np.where(valid & (np.arange(len(x)) != 19), y, -np.inf)))
    mixed = args.mode == "mixed"
    tag = "T2" if mixed else "T1"
    title = "Mixed loop with transistor-level Role C" if mixed else "Ideal Verilog-A loop"
    subtitle = ("SAR logic + two CDAC drivers   /   1,166 BSIM4 devices   /   TT, 27 °C, 1.8 V"
                if mixed else "Behavioral SAR logic + two ideal drivers   /   128 unit capacitors per side")
    color = "#087b72" if mixed else "#17579a"
    ink, muted, pale, orange = "#122c44", "#476175", "#dce5ec", "#b04a0a"
    fig = plt.figure(figsize=(11.2, 6.45), facecolor="white")
    fig.text(.061, .914, tag, size=14, color="white", weight="bold",
             bbox=dict(boxstyle="round,pad=.27", facecolor=color, edgecolor="none"))
    fig.text(.122, .912, title, size=20, color=ink, weight="bold")
    fig.text(.062, .850, subtitle, fontsize=11.5, color=muted)
    ax = fig.add_axes([.089, .222, .637, .535])
    ax.set(xlim=(0, 5.06), ylim=(-90, 6), xlabel="Frequency (MHz)", ylabel="Bin power (dBFS)")
    ax.xaxis.set_major_locator(MultipleLocator(.5))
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
        c = color if j == 19 else (orange if j == spur else "#63839f")
        ax.vlines(x[j], -90, y[j], colors=c, lw=2.6 if j in (19, spur) else 1.7)
        ax.plot(x[j], y[j], "o", color=c, ms=5.3 if j in (19, spur) else 3.8)
    for j, name, yy, c in [(19, "Input tone", -12, color), (spur, "Largest spur", -41, orange)]:
        text = "{}   /   bin {}\n{:.5f} MHz   ·   {:.2f} dBFS".format(name, j, x[j], y[j])
        ax.annotate(text, (x[j], y[j]), (x[j]-.24, yy), color=c, ha="right", va="center",
                    fontsize=10.6, linespacing=1.5, weight="normal",
                    arrowprops=dict(arrowstyle="-", color=c, lw=1.1, shrinkB=5))
    for i, key in enumerate(("ENOB", "SNDR_dB", "SFDR_dB", "SNR_dB")):
        unit = " bit" if not i else " dB"
        value = format(result[key], ".3f" if i else ".4f") + unit
        fig.text(.772, .717-i*.14, key.split("_")[0], size=10.6, color=muted, weight="bold")
        fig.text(.772, .657-i*.14, value, size=16, weight="bold", color=color if not i else ink)
    fig.text(.062, .061, "10 MS/s    ·    N = 64    ·    M = 19    ·    99% FS    ·    Rectangular window",
             size=10.5, color=ink)
    fig.text(.954, .061, "DC and zero-power bins omitted", size=9.4, ha="right", color=muted)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    main()
