"""Evaluate a ViVA CSV: time,D7,...,D0 in seconds/volts, or one code per row.

Examples:
  python sim/eval_cadence_csv.py transient.csv --t-start 9.8e-7 --ts 1e-6 --fin-bin 31
  python sim/eval_cadence_csv.py codes.csv --fs 1e6 --fin-bin 293
  python sim/eval_cadence_csv.py uniform_ramp.csv --ramp
"""

import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

if __package__:
    from .fft_metrics import compute_fft_metrics, ramp_metrics
else:
    from fft_metrics import compute_fft_metrics, ramp_metrics


def read_codes(path, *, t_start=None, ts=1e-6, vth=.9, count=None):
    """Interpolate each analog output at t_start + j*ts before thresholding."""
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = [row for row in csv.reader(stream) if any(field.strip() for field in row)]
    if not rows:
        raise ValueError("Empty CSV")
    if count is not None and count <= 0:
        raise ValueError("count must be positive")
    header = [s.strip().lstrip("/").lower() for s in rows[0]]
    if len(header) == 1:
        try:
            float(rows[0][0])
        except ValueError:
            rows = rows[1:]
        if not rows or any(len(row) != 1 for row in rows):
            raise ValueError("Expected one code per row")
        x = np.array([float(row[0]) for row in rows])
        if not np.all(np.isfinite(x) & (x >= 0) & (x <= 255) & (x == np.floor(x))):
            raise ValueError("Codes must be integers from 0 to 255")
        if count is not None and count > len(x):
            raise ValueError("Record is shorter than count")
        return x[:count].astype(np.uint8)

    names = ["time"] + [f"d{k}" for k in range(7, -1, -1)]
    if any(header.count(key) != 1 for key in names):
        raise ValueError("Expected time,D7,D6,D5,D4,D3,D2,D1,D0 (order may vary)")
    data = np.array(rows[1:], dtype=float)
    if data.ndim != 2 or data.shape[1] != len(header):
        raise ValueError("Invalid transient data table")
    data = data[:, [header.index(key) for key in names]]
    times = data[:, 0]
    if not np.all(np.isfinite(data)) or not np.all(np.diff(times) > 0):
        raise ValueError("Expected finite voltages and strictly increasing timestamps")
    start = times[0] if t_start is None else t_start
    if not np.all(np.isfinite([start, ts, vth])) or ts <= 0 or not times[0] <= start <= times[-1]:
        raise ValueError("Invalid sample timing or threshold")
    span = (times[-1] - start) / ts
    available = int(np.floor(span + 8 * np.finfo(float).eps * max(1, span))) + 1
    if count is not None and count > available:
        raise ValueError("Last requested latch time is outside the waveform")
    sample_times = start + ts * np.arange(available if count is None else count)
    codes = np.zeros(len(sample_times), dtype=np.uint8)
    for signal in data[:, 1:].T:
        codes = (codes << 1) | (np.interp(sample_times, times, signal) >= vth).astype(np.uint8)
    return codes


def fft_report(codes, fs, fin_bin, window, path):
    result = compute_fft_metrics(codes, fs, fin_bin, window)
    fig, ax = plt.subplots(figsize=(8, 4.2), layout="constrained")
    ax.vlines(result["freqs"][1:] / 1000, -130, np.maximum(result["psd_dB"][1:], -130),
              lw=.85, color="#17588A")
    ax.set(xlabel="Frequency (kHz)", ylabel="Bin power (dBFS)", ylim=(-130, 6),
           title=f"ADC output spectrum   |   {len(codes)} samples   |   {window}")
    labels = [f"{key[:-3]:4s}  {result[key]:.3f} dB"
              for key in ("SNR_dB", "SNDR_dB", "SFDR_dB", "THD_dB")]
    labels.append(f"ENOB  {result['ENOB']:.4f} bit")
    ax.text(.98, .96, "\n".join(labels), ha="right", va="top", transform=ax.transAxes,
            family="monospace", bbox=dict(facecolor="white", edgecolor="#B7C6CE"))
    fig.savefig(path, dpi=300)
    plt.close(fig)
    print("\n".join(labels), "\nTHD uses fundamental / harmonics (H2..H6).")
    print(f"Saved {path}")
    return result


def demo(directory):
    directory.mkdir(parents=True, exist_ok=True)
    n, m, ts = 1024, 293, 1e-6
    # Independent uniform quantizer. Fractional phase avoids exact thresholds.
    phase = 2 * np.pi * (m * np.arange(n) / n + .023)
    truth = np.floor(128 * (1 + .99 * np.sin(phase))).astype(np.uint8)
    code_csv, bus_csv = directory / "codes.csv", directory / "bus.csv"
    np.savetxt(code_csv, truth, fmt="%d", header="code", comments="")
    with bus_csv.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time", *(f"D{k}" for k in range(7, -1, -1))])
        for j, code in enumerate(truth):
            voltages = [1.8 * ((int(code) >> k) & 1) for k in range(7, -1, -1)]
            for fraction in (.1, .9):
                writer.writerow([(j + fraction)*ts, *voltages])
    bus = read_codes(bus_csv, t_start=.75*ts, ts=ts)
    direct = read_codes(code_csv)
    if not (np.array_equal(bus, truth) and np.array_equal(direct, truth)):
        raise RuntimeError("Decoded ADC words differ from generated reference")
    result = fft_report(bus, 1/ts, m, "rect", directory / "demo_fft.png")
    # Time-domain least-squares sinusoid fit independently verifies FFT SNDR.
    design = np.column_stack([np.ones(n), np.sin(phase), np.cos(phase)])
    fit = design @ np.linalg.lstsq(design, truth, rcond=None)[0]
    sndr = 10*np.log10(np.var(fit) / np.mean((truth-fit)**2))
    if abs(result["ENOB"] - (sndr-1.76)/6.02) > 1e-9:
        raise RuntimeError("FFT ENOB differs from the time-domain reference")
    print(f"PASS: both CSV formats recovered all {n} words and the reference ENOB.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("csv", nargs="?", type=Path)
    p.add_argument("--demo", action="store_true")
    p.add_argument("--t-start", "--t_start", type=float, help="First stable sampling time in seconds")
    time = p.add_mutually_exclusive_group()
    time.add_argument("--ts", "--Ts", type=float, help="Output sample period in seconds (default 1e-6)")
    time.add_argument("--fs", type=float, help="Output sample rate in Hz")
    p.add_argument("--vth", type=float, default=.9)
    p.add_argument("--count", type=int, help="Number of consecutive output codes")
    p.add_argument("--fin-bin", type=int)
    p.add_argument("--window", choices=["rect", "hann"], default="rect")
    p.add_argument("--ramp", action="store_true", help="Static analysis of a uniform full-scale ramp")
    p.add_argument("--output", type=Path, help="Output PNG (demo writes into outputs/demo)")
    args = p.parse_args()
    if args.demo:
        demo(Path(__file__).resolve().parent / "outputs" / "demo")
        return
    if args.csv is None:
        p.error("Supply a CSV or --demo")
    interval = args.fs if args.fs is not None else args.ts
    if interval is not None and (not np.isfinite(interval) or interval <= 0):
        p.error("Sampling period/rate must be finite and positive")
    ts = 1/args.fs if args.fs is not None else (args.ts or 1e-6)
    try:
        codes = read_codes(args.csv, t_start=args.t_start, ts=ts, vth=args.vth, count=args.count)
        suffix = "_dnl_inl.png" if args.ramp else "_fft.png"
        path = args.output or args.csv.with_name(args.csv.stem + suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        if args.ramp:
            result = ramp_metrics(codes)
            fig, axes = plt.subplots(2, 1, sharex=True, layout="constrained")
            for ax, key in zip(axes, ("DNL", "INL")):
                ax.step(np.arange(256), result[key], where="mid")
                ax.set_ylabel(f"{key} (LSB)")
                print(f"{key}: {result[key+'_min']:.4f} to {result[key+'_max']:.4f} LSB")
            axes[-1].set_xlabel("Output code")
            fig.savefig(path, dpi=300)
            plt.close(fig)
            print(f"Missing codes: {result['missing_codes']}. Saved {path}")
        else:
            fft_report(codes, 1/ts, args.fin_bin, args.window, path)
    except (OSError, ValueError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
