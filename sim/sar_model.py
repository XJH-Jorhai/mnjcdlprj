"""Charge-conserving 8-bit SAR. Voltages in V, capacitances in F."""

import numpy as np


class SARModel:
    weights = (64, 32, 16, 8, 4, 2, 1)
    bits = 8

    def __init__(self, *, vref=1.8, vcm=0.9, cu=20e-15, sigma_cu=0.0,
                 cp_ratio=0.0, v_os=0.0, sigma_noise=0.0, seed=None):
        values = (vref, vcm, cu, sigma_cu, cp_ratio, v_os, sigma_noise)
        if not np.all(np.isfinite(values)) or min(vref, cu) <= 0:
            raise ValueError("Expected finite parameters and positive vref and cu")
        if min(sigma_cu, cp_ratio, sigma_noise) < 0:
            raise ValueError("Standard deviations and parasitic ratio must be nonnegative")
        self.vref = self.vdd = vref
        self.vcm, self.cu = vcm, cu
        self.lsb = 2 * vref / 256
        self.v_os, self.sigma_noise = v_os, sigma_noise
        self.rng = np.random.default_rng(seed)
        # Each row represents a fabricated array. Column 7 is the termination.
        groups = (*self.weights, 1)
        units = (self.rng.normal(1, sigma_cu, (2, sum(groups))) if sigma_cu
                 else np.ones((2, sum(groups))))
        if np.any(units <= 0):
            raise ValueError("Nonphysical sampled unit capacitance")
        counts = np.add.reduceat(units, np.cumsum((0, *groups[:-1])), axis=1)
        self.capacitances = cu * counts
        self.cp_top = cp_ratio * self.capacitances.sum(axis=1)
        # Form ratios in unit-capacitance coordinates to preserve binary weights.
        self.steps = vref * (counts[:, :-1] / counts.sum(axis=1)[:, None]) / (1 + cp_ratio)

    def _convert(self, vip, vin, record):
        vp, vn = np.broadcast_arrays(np.asarray(vip, float), np.asarray(vin, float))
        if not np.all(np.isfinite(vp)) or not np.all(np.isfinite(vn)):
            raise ValueError("Nonfinite input voltage")
        code = np.zeros(vp.shape, dtype=np.uint8)
        bits, trace = [], []
        if record:
            trace.append((float(vp), float(vn)))
        for k in range(self.bits):
            diff = vp - vn + self.v_os
            if self.sigma_noise:
                diff = diff + self.rng.normal(0, self.sigma_noise, vp.shape)
            bit = diff >= 0
            code = (code << 1) | bit.astype(np.uint8)
            if k < len(self.weights):
                vp = vp - bit * self.steps[0, k]
                vn = vn - (~bit) * self.steps[1, k]
            if record:
                bits.append(int(bit))
                trace.append((float(vp), float(vn)))
        return code, bits, trace

    def convert(self, vip, vin):
        """Return integer code, bits D7..D0, and sampled + 8 post-decision pairs."""
        code, bits, trace = self._convert(float(vip), float(vin), True)
        return int(code), bits, np.array(trace)

    def codes(self, vdiff):
        """Convert a scalar or array of differential voltages at fixed common mode."""
        half = np.asarray(vdiff, float) / 2
        return self._convert(self.vcm + half, self.vcm - half, False)[0]
