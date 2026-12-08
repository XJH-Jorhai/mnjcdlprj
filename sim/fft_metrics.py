"""Dynamic and uniform-ramp static metrics for an unsigned 8-bit ADC."""

import numpy as np


def _db_ratio(numerator, denominator):
    if denominator == 0:
        return float("inf")
    return float(10 * np.log10(numerator / denominator))


def compute_fft_metrics(codes, fs, fin_bin=None, window=None):
    """One-sided spectrum, 0 dBFS = a bin-centred sine of 128-code peak.

    psd_dB is tone power per bin (dBFS, not dBFS/Hz). A periodic Hann
    spreads a coherent tone into three bins, integrated for power ratios.
    THD_dB follows the task's positive fundamental/harmonics convention
    (orders 2 through 6). Folded duplicates are counted only once.
    """
    x = np.asarray(codes, float)
    if x.ndim != 1 or x.size < 8 or not np.all(np.isfinite(x)):
        raise ValueError("Expected at least eight finite samples in a 1-D record")
    if not np.isfinite(fs) or fs <= 0:
        raise ValueError("Sampling rate must be finite and positive")
    if window not in (None, "rect", "hann"):
        raise ValueError("window must be rect or hann")
    n = x.size
    radius = int(window == "hann")
    w = np.hanning(n + 1)[:-1] if radius else np.ones(n)
    power = np.abs(np.fft.rfft((x - x.mean()) * w) / w.sum()) ** 2
    power[1:(None if n % 2 else -1)] *= 2
    if power[1:].max() == 0:
        raise ValueError("No AC component for FFT analysis")
    if fin_bin is None:
        fin_bin = int(np.argmax(power[1:]) + 1)
    if not isinstance(fin_bin, (int, np.integer)) or not 1 <= fin_bin < power.size:
        raise ValueError("fin_bin must be a positive one-sided FFT bin")

    bins = np.arange(power.size)
    fund = (abs(bins - fin_bin) <= radius) & (bins != 0)
    other = (bins > 0) & ~fund
    harm = np.zeros(power.size, dtype=bool)
    for order in range(2, 7):
        alias = order * fin_bin % n
        centre = min(alias, n - alias)
        if centre and not fund[centre]:
            harm |= abs(bins - centre) <= radius
    harmonics = harm & other
    signal = power[fund].sum()
    if signal == 0:
        raise ValueError("Selected fundamental has zero power")
    spur_power = np.where(other, power, 0)
    peak = int(np.argmax(spur_power))
    spur = spur_power[abs(bins - peak) <= radius].sum()
    sndr = _db_ratio(signal, power[other].sum())
    with np.errstate(divide="ignore"):
        spectrum = 10 * np.log10(power / (128**2 / 2))
    return dict(SNR_dB=_db_ratio(signal, power[other & ~harmonics].sum()),
                SNDR_dB=sndr, SFDR_dB=_db_ratio(signal, spur),
                THD_dB=_db_ratio(signal, power[harmonics].sum()),
                ENOB=(sndr - 1.76) / 6.02,
                freqs=np.fft.rfftfreq(n, 1 / fs), psd_dB=spectrum)


def ramp_metrics(codes):
    """Code density for a uniform full-range ramp. INL at each upper edge."""
    x = np.asarray(codes)
    if (x.ndim != 1 or x.size < 256 or not np.all(np.isfinite(x))
            or np.any((x < 0) | (x > 255) | (x != np.floor(x)))):
        raise ValueError("Expected a full-range ramp of at least 256 unsigned 8-bit codes")
    counts = np.bincount(x.astype(int), minlength=256)
    dnl = counts / (x.size / 256) - 1
    inl = np.cumsum(dnl)
    return dict(DNL=dnl, INL=inl, DNL_min=float(dnl.min()), DNL_max=float(dnl.max()),
                INL_min=float(inl.min()), INL_max=float(inl.max()),
                missing_codes=bool(np.any(counts == 0)))


def compute_dnl_inl(adc_func, num_points=256*32, *, vref=1.8):
    """adc_func(vdiff) returns an unsigned code. Use equal-width cell midpoints."""
    if not isinstance(num_points, (int, np.integer)) or num_points < 256:
        raise ValueError("num_points must be an integer >= 256")
    if not np.isfinite(vref) or vref <= 0:
        raise ValueError("vref must be positive")
    ramp = ((np.arange(num_points) + 0.5) * (2 / num_points) - 1) * vref
    # Scalar converters are supported as well as array-native models.
    try:
        codes = np.asarray(adc_func(ramp))
        if codes.shape != ramp.shape:
            raise ValueError("Scalar converter")
    except (TypeError, ValueError):
        codes = np.array([adc_func(value) for value in ramp])
    return ramp_metrics(codes)
