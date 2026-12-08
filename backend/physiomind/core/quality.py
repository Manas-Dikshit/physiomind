"""Channel-level signal quality measurements."""
from __future__ import annotations

import numpy as np
from scipy.signal import welch


def fill_nan(x) -> tuple[np.ndarray, float]:
    x = np.asarray(x, float).copy()
    bad = ~np.isfinite(x)
    frac = float(bad.mean()) if x.size else 1.0
    if bad.all():
        return np.zeros_like(x), 1.0
    if bad.any():
        idx = np.arange(len(x))
        x[bad] = np.interp(idx[bad], idx[~bad], x[~bad])
    return x, frac


def flatline_fraction(x, fs: float, win_s: float = 0.5) -> float:
    w = max(2, int(win_s * fs))
    n = len(x) // w
    if n == 0:
        return 0.0
    seg = np.asarray(x[: n * w]).reshape(n, w)
    return float(np.mean(np.ptp(seg, axis=1) == 0))


def line_noise(x, fs: float) -> tuple[float, float | None]:
    """Return (peak-to-neighbour power ratio, mains frequency) for 50/60 Hz, or (0, None)."""
    if len(x) < 4 * fs:
        return 0.0, None
    f, p = welch(x - np.mean(x), fs=fs, nperseg=min(len(x), int(4 * fs)))
    best, bf = 0.0, None
    for f0 in (50.0, 60.0):
        if f0 + 8 >= fs / 2:
            continue
        band = np.abs(f - f0) <= 1.0
        side = (np.abs(f - f0) > 3) & (np.abs(f - f0) <= 8)
        if band.any() and side.any():
            r = float(np.mean(p[band]) / max(np.median(p[side]), 1e-30))
            if r > best:
                best, bf = r, f0
    return best, bf
