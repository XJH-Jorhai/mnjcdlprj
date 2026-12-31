"""Build the two course figures from archived samples, without Spectre."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from run import BASE, EVIDENCE, table, verify, compute_fft_metrics

COLORS = {"tt": "#006e76", "ss": "#bf4c27", "ff": "#495995"}
INK = "#1b3347"


def style(ax):
    ax.grid(axis="y", color="#d8e1eb", lw=.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=6)
    for edge in ax.spines.values():
        edge.set_visible(False)


def plot():
    verify()
    plt.rcParams.update({"font.size": 11, "text.color": INK, "axes.labelcolor": INK,
                         "xtick.color": INK, "ytick.color": INK, "font.family": "DejaVu Sans"})
    samples = table(EVIDENCE / "samples.csv")
    beats = table(EVIDENCE / "beats.csv")
    fig, axes = plt.subplots(2, 1, figsize=(9.3, 5.0), sharex=True, layout="constrained")
    for co, ax in zip(("tt", "ss"), axes):
        c = BASE["cases"][co]
        codes = [int(r["code"]) for r in samples if r["corner"] == co]
        f = compute_fft_metrics(codes, BASE["fs_Hz"], c["m"], "rect")
        x = f["freqs"] / 1e6
        y = f["psd_dB"]
        style(ax)
        ax.vlines(x[1:], -110, y[1:], lw=1.3, color=COLORS[co])
        ax.scatter(x[c["m"]], y[c["m"]], color=COLORS[co], zorder=3, s=29)
        ax.set(xlim=(0, 5.02), ylim=(-110, 5), yticks=[-100, -75, -50, -25, 0], ylabel="dBFS / bin")
        ax.text(.012, .85, f"{co.upper()}  {c['temperature_C']} °C", weight="bold",
                transform=ax.transAxes, color=COLORS[co])
        ax.text(.012, .65, f"SNDR  {f['SNDR_dB']:.2f} dB      SFDR  {f['SFDR_dB']:.2f} dB",
                transform=ax.transAxes)
        ax.text(.885, .86, "4.5703 MHz", ha="right", transform=ax.transAxes)
    axes[-1].set_xlabel("Frequency (MHz)")
    fig.savefig(EVIDENCE / "spectrum.png", dpi=260)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(9.7, 3.45), layout="constrained",
                             gridspec_kw={"width_ratios": [1.25, 1]})
    bits = np.arange(7, -1, -1)
    for ax in axes:
        style(ax)
    for i, co in enumerate(COLORS):
        groups = [[r for r in beats if r["corner"] == co and int(r["bit"]) == k] for k in bits]
        margins = [min(float(r["slack_ps"]) for r in g)/1000 for g in groups]
        axes[0].plot(range(8), margins, "o-", lw=1.8, markersize=5, color=COLORS[co], label=co.upper())
        if co != "ff":
            events = [sum(int(float(r["eval_mV"]) >= 0) != int(r["sr"]) for r in g) for g in groups]
            axes[1].bar(np.arange(8) + (i-.5)*.35, events, .34, color=COLORS[co], label=co.upper())
    axes[0].set(ylabel="Minimum slack (ns)", ylim=(3.2, 4.85))
    axes[1].set(ylabel="Sign differences / 256 frames", ylim=(0, 27))
    for ax in axes:
        ax.set_xticks(range(8), [f"D{b}" for b in bits])
        ax.legend(loc="upper left", ncol=3, frameon=False, handlelength=1, columnspacing=1)
    fig.savefig(EVIDENCE / "capture.png", dpi=260)
    plt.close(fig)


if __name__ == "__main__":
    plot()
