"""Run from any directory with python sim/run_behavioral_sim.py."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

if __package__:
    from .fft_metrics import compute_dnl_inl, compute_fft_metrics
    from .sar_model import SARModel
else:
    from fft_metrics import compute_dnl_inl, compute_fft_metrics
    from sar_model import SARModel

OUTPUT = Path(__file__).resolve().parent / "outputs"
FS = 1e6
SEED = 18008
BLUE, GREEN, ORANGE = "#17588A", "#14796F", "#AF5024"


def sine(n, m, vref):
    return 0.99 * vref * np.sin(2 * np.pi * m * np.arange(n) / n)


def scalar_metrics(result):
    return {key: value for key, value in result.items() if np.isscalar(value)}


def save(fig, filename):
    fig.savefig(OUTPUT / filename, dpi=300, facecolor="white")
    plt.close(fig)


def convergence(model):
    vip, vin = 1.35, 0.45
    code, bits, trace = model.convert(vip, vin)
    # First two clocks track. Each comparison updates the DAC at its ending edge.
    states = np.vstack([trace[[0, 0]], trace])
    fig, ax = plt.subplots(figsize=(8.8, 4.1), layout="constrained")
    ax.axvspan(0, 2, color="#E8EDF1")
    for data, name, color, style in (
        (states[:, 0], "P top plate", BLUE, "-"),
        (states[:, 1], "N top plate", GREEN, "--"),
        (states[:, 0] - states[:, 1], "Differential residue", ORANGE, "-.")):
        ax.step(range(11), data, where="post", label=name, color=color, ls=style, lw=1.9)
    ax.text(1, 1.53, "Track", ha="center")
    for i, bit in enumerate(bits):
        ax.text(i + 2.5, 1.53, f"D{7-i}={bit}", ha="center", fontsize=9)
    ax.set(xlim=(0, 10), ylim=(-0.52, 1.7), xticks=range(11),
           xlabel="Elapsed master-clock periods (100 ns each)", ylabel="Voltage (V)",
           title=f"Monotonic conversion   |   Differential input +0.900 V   |   Code {code}")
    ax.legend(loc="upper right", bbox_to_anchor=(1, .82), ncol=3, fontsize=9)
    save(fig, "fig1_sar_convergence.png")
    return dict(vip_V=vip, vin_V=vin, code=code, bits=bits, trace_V=trace.tolist())


def ideal_fft(model):
    fig, axes = plt.subplots(2, 1, figsize=(8, 6.8), layout="constrained")
    results = {}
    for ax, (n, m) in zip(axes, [(1024, 293), (128, 31)]):
        result = compute_fft_metrics(model.codes(sine(n, m, model.vref)), FS, m)
        results[f"N{n}_M{m}"] = scalar_metrics(result)
        # Clip only the displayed floor. Metrics use all unrounded bin powers.
        ax.vlines(result["freqs"][1:] / 1e3, -125, np.maximum(result["psd_dB"][1:], -125),
                  color=BLUE, lw=0.8)
        ax.set(xlim=(0, 500), ylim=(-125, 5), ylabel="Bin power (dBFS)",
               title=f"N = {n}   |   M = {m}   |   Input {FS*m/n/1000:.3f} kHz")
        label = "\n".join(f"{key:<4}  {result[key+'_dB']:.2f} dB"
                          for key in ("SNR", "SNDR", "SFDR"))
        ax.text(.02, .95, label + f"\nENOB  {result['ENOB']:.3f} bit", va="top",
                transform=ax.transAxes, family="monospace", fontsize=9,
                bbox=dict(facecolor="white", edgecolor="#B7C6CE", alpha=.96))
    axes[-1].set_xlabel("Frequency (kHz)")
    save(fig, "fig2_ideal_fft.png")
    return results


def sweeps():
    stim = sine(1024, 293, 1.8)
    def enob(model):
        return compute_fft_metrics(model.codes(stim), FS, 293)["ENOB"]

    levels = [0, .002, .005, .01, .02, .03, .05]
    samples = [[enob(SARModel(sigma_cu=level, seed=[SEED, 1, i, j]))
                for j in range(30)] for i, level in enumerate(levels)]
    means, stds = np.mean(samples, axis=1), np.std(samples, axis=1, ddof=1)
    noise_mv = np.arange(16)
    noisy = [enob(SARModel(sigma_noise=mv/1000, seed=[SEED, 2])) for mv in noise_mv]
    ratios = np.linspace(0, .2, 21)
    # Sum of all seven same-side DAC steps, normalized to the zero-parasitic die.
    base = SARModel().steps[0].sum()
    attenuation = [100 * (1 - SARModel(cp_ratio=r).steps[0].sum()/base) for r in ratios]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), layout="constrained")
    a, b, c = axes
    a.errorbar(np.array(levels)*100, means, yerr=stds, fmt="o-", capsize=4, color=BLUE)
    a.set(title="(a)  Unit-capacitor mismatch", xlabel="Unit mismatch, 1 SD (%)",
          ylabel="ENOB (bit)")
    a.text(.04, .08, "30 dies per point\nMean ± 1 SD", transform=a.transAxes, fontsize=9)
    b.plot(noise_mv, noisy, "o-", ms=4, color=GREEN)
    b.set(title="(b)  Comparator noise", xlabel="Input-referred noise (mV RMS)",
          ylabel="ENOB (bit)")
    c.plot(100*ratios, attenuation, color=ORANGE, lw=2)
    c.set(title="(c)  Top-plate parasitic", xlabel="Parasitic / array capacitance (%)",
          ylabel="Effective DAC span loss (%)")
    save(fig, "fig3_nonideality_sweep.png")
    # Locate the 127->128 decision by bisection for a static-offset measurement.
    offsets = [-15, -5, 0, 5, 15]
    transitions = []
    for mv in offsets:
        adc = SARModel(v_os=mv/1000)
        lo, hi = -adc.vref, adc.vref
        for _ in range(48):
            mid = (lo + hi) / 2
            if adc.codes(mid) >= 128:
                hi = mid
            else:
                lo = mid
        transitions.append((lo + hi) * 500)
    return dict(mismatch=dict(sigma_cu=levels, dies=30, mean_ENOB=means.tolist(),
                              sample_sd_ENOB=stds.tolist(), ENOB=samples),
                comparator_noise=dict(rms_mV=noise_mv.tolist(), ENOB=noisy),
                parasitic=dict(cp_ratio=ratios.tolist(), dac_span_loss_pct=attenuation),
                comparator_offset=dict(v_os_mV=offsets, midscale_transition_mV=transitions))


def static_plot(model):
    points = 256 * 512
    result = compute_dnl_inl(model.codes, points)
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(8, 5.6), layout="constrained")
    for ax, key, color in zip(axes, ("DNL", "INL"), (BLUE, GREEN)):
        values = result[key]
        ax.step(np.arange(256), values, where="mid", color=color, lw=1.15)
        ax.set(xlim=(-.5, 255.5), ylabel=f"{key} (LSB)",
               title=f"Max |{key}| = {np.max(abs(values)):.4f} LSB")
    axes[-1].set_xlabel("Output code")
    fig.suptitle("Static linearity   |   1% unit-capacitor mismatch")
    save(fig, "fig4_dnl_inl.png")
    return dict(sigma_cu=.01, ramp_points=points, **scalar_metrics(result),
                DNL=result["DNL"].tolist(), INL=result["INL"].tolist())


def main():
    OUTPUT.mkdir(exist_ok=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": .16, "axes.axisbelow": True})
    model = SARModel()
    summary = dict(seed=SEED, fs_Hz=FS, clock_Hz=10*FS, vref_V=model.vref,
                   vcm_V=model.vcm, cu_F=model.cu, lsb_V=model.lsb, sine_peak_FS=.99,
                   convergence=convergence(model), ideal_fft=ideal_fft(model),
                   sweeps=sweeps(), static=static_plot(SARModel(sigma_cu=.01, seed=[SEED, 3])))
    ideal = summary["ideal_fft"]["N1024_M293"]
    passed = 7.90 <= ideal["ENOB"] <= 8.05 and 49.3 <= ideal["SNDR_dB"] <= 50.2
    summary["ideal_acceptance_passed"] = passed
    (OUTPUT / "metrics_summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not passed:
        raise RuntimeError(f"Ideal FFT outside acceptance limits: {ideal}")
    print(f"PASS: SNDR {ideal['SNDR_dB']:.5f} dB, ENOB {ideal['ENOB']:.5f} bit")
    print(f"Four figures and metrics_summary.json written to {OUTPUT}")


if __name__ == "__main__":
    main()
