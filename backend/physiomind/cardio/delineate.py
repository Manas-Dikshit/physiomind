"""Template delineation. Boundary definitions (stated as assumptions in provenance):
QRS on/offset: first sustained (>= 8 ms) fall of |slope| below max(5% of peak slope, 5 robust-sigma slope noise).
P onset / T end: where the wave returns to 15% of its peak amplitude relative to the PR-segment baseline.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import savgol_filter

AMP_FRAC = 0.15


def _cross(s, i0, level, step, base, limit):
    """Fractional index where |s-base| first falls below `level`, walking from i0 by `step`
    and giving up at index `limit` (so a wave that never returns to baseline is not forced)."""
    i = i0
    while i != limit and 0 <= i + step < len(s):
        a, b = abs(s[i] - base), abs(s[i + step] - base)
        if b < level <= a:
            return i + step * (a - level) / (a - b)
        i += step
    return None


def delineate(template: np.ndarray, fs: float, r_i: int, noise_sd: float) -> dict:
    n = len(template)
    win = max(5, int(0.012 * fs) | 1)
    s = savgol_filter(template, win if win < n else (n - 1) | 1, 3)
    d = np.gradient(s) * fs
    out: dict = {k: None for k in ("qrs_on", "qrs_off", "p_on", "p_amp", "t_end", "t_amp", "r_amp")}

    core = np.arange(max(0, r_i - int(0.06 * fs)), min(n, r_i + int(0.06 * fs) + 1))
    kmax = int(core[np.argmax(np.abs(d[core]))])
    maxslope = abs(d[kmax])
    mad_d = 1.4826 * float(np.median(np.abs(d - np.median(d))))
    thr = max(0.05 * maxslope, 5 * mad_d)
    minrun = max(2, int(0.008 * fs))
    reach = int(0.15 * fs)

    def scan(step):
        run = 0
        for i in range(kmax, kmax + step * reach, step):
            if not 0 <= i < n:
                return None
            run = run + 1 if abs(d[i]) < thr else 0
            if run >= minrun:
                return i - step * (minrun - 1)
        return None

    on, off = scan(-1), scan(+1)
    if on is None or off is None or off <= on:
        return out
    out["qrs_on"], out["qrs_off"] = (on - r_i) / fs, (off - r_i) / fs

    iso_hi = on - int(0.01 * fs)
    iso_lo = max(0, on - int(0.04 * fs))
    if iso_hi <= iso_lo:
        return out
    base = float(np.median(s[iso_lo:iso_hi]))
    out["r_amp"] = float(s[r_i] - base)

    # P wave
    p_lo, p_hi = max(0, on - int(0.30 * fs)), on - int(0.03 * fs)
    if p_hi - p_lo > int(0.06 * fs):
        seg = np.abs(s[p_lo:p_hi] - base)
        pi = p_lo + int(np.argmax(seg))
        amp = float(s[pi] - base)
        if abs(amp) / max(noise_sd, 1e-30) >= 3 and pi - p_lo > int(0.015 * fs):
            c = _cross(s, pi, AMP_FRAC * abs(amp), -1, base, p_lo)
            if c is not None:
                out["p_on"], out["p_amp"] = (c - r_i) / fs, amp

    # T wave
    t_lo, t_hi = off + int(0.04 * fs), n - 1
    if t_hi - t_lo > int(0.06 * fs):
        seg = np.abs(s[t_lo:t_hi] - base)
        ti = t_lo + int(np.argmax(seg))
        amp = float(s[ti] - base)
        if abs(amp) / max(noise_sd, 1e-30) >= 3 and t_hi - ti > int(0.015 * fs):
            c = _cross(s, ti, AMP_FRAC * abs(amp), +1, base, t_hi)
            if c is not None:
                out["t_end"], out["t_amp"] = (c - r_i) / fs, amp
    return out
