"""Reproduce the review of 301ec38 from tracked CSVs and the project SAR model.

Run python docs/reviews/2026-12-16/verify_review.py [--plot] from the repo.
No PDK or Spectre is needed. Only --plot writes a file, next to this script.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from sim.fft_metrics import compute_fft_metrics
from sim.sar_model import SARModel

EVIDENCE = ROOT / "docs/assets/role_c"
FS, REF = 10e6, 1.8
LSB = 2 * REF / 256
CM = 0.9 / 2.0 ** np.arange(8)


def require(condition, description):
    if not condition:
        raise ValueError(description)


def read_record(entry):
    sample = entry["samples"]
    path = ROOT / sample["file"]
    data = path.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == sample["git_lf_sha256"], path.name)
    rows = np.genfromtxt(path, delimiter=",", names=True)
    require(len(rows) == entry["N"], "unexpected frame count")
    np.testing.assert_allclose(rows["time"], (299 + np.arange(len(rows)) * 100) * 1e-9,
                               rtol=0, atol=1e-15)
    word = sum((rows[f"d{k}"] >= 0.9).astype(int) << k for k in range(8))
    for column in ("code", "from_held", "from_cmp"):
        np.testing.assert_array_equal(word, rows[column])
    return rows, word


def audit_scope():
    w1 = json.loads((EVIDENCE / "w1_role_c_metrics.json").read_text("utf8"))
    w3 = json.loads((EVIDENCE / "w3_role_c_top_layout.json").read_text("utf8"))
    net = (ROOT / "netlist/veriloga/role_c_export.scs").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(net).hexdigest() == w1["testbench"]["design_sha256"], "C revision")
    print("W1:", w1["status"], w1["gate_results"])
    for corner, items in w1["results"].items():
        t, s = items["T2"], items["T3"]
        print(corner, "T2 logic", t["cycle_logic_pass"], "strict", t["verdict"],
              "T3 clk to bp6 (50%, 7 mV) ns", s["worst_clk_to_bp6_50pct_ns"],
              s["worst_clk_to_bp6_7mV_ns"])
    cells = w3["cells"]
    area = cells["sar_logic_8b_sync"]["area_um2"] + 2 * cells["cdac_drv_7b"]["area_um2"]
    print("C instance area (um^2):", round(area, 2), "signoff:", w3["signoff_complete"])
    adc = SARModel()
    _, _, trace = adc.convert(1.35, 0.45)
    np.testing.assert_allclose(trace[:8].mean(axis=1), CM, rtol=0, atol=1e-14)
    print("D7..D0 common mode (mV):", CM * 1000)
    np.testing.assert_array_equal(adc.codes(np.array([.899999, .900001, 64.5 * LSB])),
                                  [191, 192, 192])


def replay(vdiff, offsets):
    """Independent differential recursion. A positive offset favours a one."""
    r = np.asarray(vdiff, dtype=float).copy()
    word = np.zeros_like(r, dtype=int)
    for j, vos in enumerate(offsets):
        one = r + vos >= 0
        word = 2 * word + one
        if j < 7:
            r -= np.where(one, 1.0, -1.0) * REF / 2 ** (j + 1)
    return word


def widths(offsets):
    """Find the 255 code transitions, then the widths of codes 1 through 254."""
    code = np.arange(1, 256)
    lo = np.full(255, -REF)
    hi = np.full(255, REF)
    for _ in range(50):
        mid = (lo + hi) / 2
        lower = replay(mid, offsets) < code
        lo[lower], hi[~lower] = mid[lower], mid[~lower]
    return np.diff((lo + hi) / 2)


def audit_records():
    results = json.loads((EVIDENCE / "w2_va_mixed_metrics.json").read_text("utf8"))["results"]
    ideal, t1 = read_record(results["T1"])
    mixed, t2 = read_record(results["T2"])
    ramp, words = read_record(results["T2_code_centres"])
    np.testing.assert_array_equal(t1, t2)
    np.testing.assert_array_equal(words, np.arange(256))
    f = compute_fft_metrics(t2, FS, 19, "rect")
    phase = 2 * np.pi * 19 * np.arange(64) / 64
    basis = np.column_stack((np.ones(64), np.cos(phase), np.sin(phase)))
    fit = basis @ np.linalg.lstsq(basis, t2, rcond=None)[0]
    sndr = 10 * np.log10(np.var(fit) / np.mean((t2 - fit) ** 2))
    np.testing.assert_allclose(sndr, f["SNDR_dB"], rtol=0, atol=1e-8)
    for key in ("SNDR_dB", "ENOB", "SFDR_dB"):
        np.testing.assert_allclose(f[key], results["T2"][key], rtol=0, atol=1e-8)
    print(f"CSV hashes 3/3, T1=T2 64/64, ramp 256/256. SNDR {sndr:.4f} dB, "
          f"ENOB {f['ENOB']:.4f}, SFDR {f['SFDR_dB']:.4f} dB")
    margin = 1000 * mixed["min_margin_V"]
    delta = np.max(abs(ideal["held_diff_V"] - mixed["held_diff_V"])) * 1000
    print(f"T2 frames below 2 mV: {sum(margin < 2)}/64. Minimum {min(margin):.4f} mV. "
          f"Max T1-T2 held delta {delta:.4f} mV")

    # A constructed counterexample, not an estimate of transistor offset.
    offsets = 1e-3 * (-0.75 + 7.5 * (CM - CM[-1]) / (CM[0] - CM[-1]))
    for rows, observed in ((mixed, t2), (ramp, words)):
        np.testing.assert_array_equal(replay(rows["held_diff_V"], offsets), observed)
    np.testing.assert_allclose(widths(np.zeros(8)), LSB, atol=1e-13, rtol=0)
    w = widths(offsets)
    dnl = w / LSB - 1
    np.testing.assert_allclose(w[126:128] * 1000, [6.5625, 21.5625], atol=1e-9)
    print("Constructed offset: T2 replay 64/64 and 256/256. Codes 127, 128:",
          "widths (mV)", w[126:128] * 1000, "DNL (LSB)", dnl[126:128])
    return dnl


def parasitic_sweep():
    n, m = 1024, 293
    x = 0.99 * REF * np.sin(2 * np.pi * m * np.arange(n) / n)
    percentages = np.linspace(0, 10, 201)
    values = []
    for percent in percentages:
        ratio = percent / 100
        adc = SARModel(cp_ratio=ratio)
        fixed, reduced = [compute_fft_metrics(adc.codes(y), FS, m, "rect")
                          for y in (x, x / (1 + ratio))]
        cm_last = 0.9 - adc.steps[0].sum() / 2
        values.append((percent, cm_last * 1000, fixed["ENOB"], reduced["ENOB"],
                       fixed["SNDR_dB"], fixed["SFDR_dB"]))
    print("Cp (%)  D0 CM (mV)   ENOB fixed   ENOB reduced  SNDR fixed   SFDR fixed")
    for i in (0, 20, 30, 40, 100, 200):
        print("%6.2f %10.3f %13.4f %13.4f %12.3f %12.3f" % values[i])
    return np.asarray(values).T


def plot(sweep, dnl):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import font_manager
    import matplotlib.pyplot as plt

    fonts = {f.name for f in font_manager.fontManager.ttflist}
    font = next((f for f in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC",
                              "Source Han Sans SC", "PingFang SC") if f in fonts), None)
    require(font, "Plot requires a Chinese sans-serif font")
    navy, blue, green, red = "#172D46", "#245FA0", "#087568", "#B24124"
    plt.rcParams.update({"font.family": font, "font.size": 11, "text.color": navy,
                         "axes.labelcolor": navy, "axes.unicode_minus": False,
                         "xtick.color": navy, "ytick.color": navy})
    fig, (left, right) = plt.subplots(1, 2, figsize=(13.2, 5.35))
    fig.subplots_adjust(left=.068, right=.98, top=.77, bottom=.22, wspace=.25)
    fig.text(.027, .915, "固定输入与码宽复核", fontsize=19, weight="bold")
    fig.text(.97, .92, "8 bit   /   10 MS/s     ·     Python 行为模型", ha="right", fontsize=11)
    for ax in (left, right):
        ax.grid(axis="y", color="#DCE4EB", linewidth=.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        for edge in ("bottom", "left"):
            ax.spines[edge].set_color("#9AAEBF")
    pct, _, fixed, reduced, _, _ = sweep
    left.set_title("顶板寄生对 ENOB 的影响", loc="left", pad=13, fontsize=13, weight="bold")
    left.plot(pct, reduced, c=green, lw=2.2)
    left.plot(pct, fixed, c=blue, lw=2.6)
    left.axhline(7.6, color=red, ls="--", lw=1.2)
    left.text(9.8, 7.69, "前仿目标 7.6", color=red, ha="right", va="bottom", fontsize=10)
    left.text(9.8, 8.11, "按有效范围缩幅", color=green, ha="right", va="bottom", fontsize=10)
    left.text(4.7, 6.55, "固定 3.564 Vpp", color=blue)
    for i in (40, 100, 200):
        x, y = pct[i], fixed[i]
        left.scatter(x, y, c=blue, s=29, zorder=3, clip_on=False)
        left.annotate(f"{y:.2f}", (x, y), xytext=(-10, 7) if i == 200 else (9, -5),
                      textcoords="offset points", ha="right" if i == 200 else "left", color=blue)
    left.set(xlim=(0, 10), ylim=(4, 8.65), xlabel="每侧顶板寄生 / 阵列电容（%）", ylabel="ENOB（bit）")
    right.set_title("共模相关失调可以改变码宽", loc="left", pad=13, fontsize=13, weight="bold")
    codes = np.arange(122, 134)
    values = dnl[codes - 1]
    right.bar(codes, values, color=np.where(abs(values) > .5, red, blue), width=.72)
    for y in (-.5, .5):
        right.axhline(y, color=red, ls="--", lw=1.2)
    right.axhline(0, color=navy, lw=1)
    for code, shift in ((127, -17), (128, 7)):
        y = dnl[code - 1]
        right.annotate(f"{y:+.3f}", (code, y), xytext=(0, shift), textcoords="offset points",
                       color=red, ha="center", weight="bold")
    right.set(ylim=(-.73, .73), yticks=[-.5, -.25, 0, .25, .5], xticks=codes,
              ylabel="DNL（LSB）", xlabel="输出码")
    right.tick_params(axis="x", labelsize=9)
    fig.text(.068, .05, "对称、线性寄生，N = 1024，M = 293。其余误差设为零。", fontsize=10)
    fig.text(.575, .05, "构造反例，重放 T2 保持电压。64 个正弦码和 256 个码中心全部一致。", fontsize=10)
    fig.savefig(HERE / "review_checks.png", dpi=170, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    audit_scope()
    error = audit_records()
    sweep = parasitic_sweep()
    if args.plot:
        plot(sweep, error)
