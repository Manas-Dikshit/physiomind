"""Tidal breathing: cycle segmentation, rate, tidal volume, phase durations and variability."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, sosfiltfilt

MIN_CYCLES = 3
BALANCE_MIN = 0.6  # PROVISIONAL: share of cycles whose in/out volumes agree within 30%. Breathing ~1; white/pink noise 0.1-0.25


@dataclass
class Tidal:
    periods: np.ndarray
    pos_dur: np.ndarray
    neg_dur: np.ndarray
    vt_pos: np.ndarray
    vt_neg: np.ndarray
    ac_peak: float
    balanced_share: float
    insp_positive: bool | None      # which phase is inspiration; None = undetermined
    polarity_source: str
    t_start: float
    t_end: float

    @property
    def n(self) -> int:
        return len(self.periods)

    @property
    def vt(self) -> np.ndarray:
        return (self.vt_pos + self.vt_neg) / 2.0


def _crossings(xl, fs, h):
    state, ups, downs = 0, [], []
    for i, v in enumerate(xl):
        if v > h and state != 1:
            if state == -1 or not ups:
                k = i
                while k > 0 and xl[k] > 0:
                    k -= 1
                ups.append((k + (-xl[k]) / (xl[k + 1] - xl[k] + 1e-30)) / fs)
            state = 1
        elif v < -h and state != -1:
            if state == 1:
                k = i
                while k > 0 and xl[k] < 0:
                    k -= 1
                downs.append((k + (-xl[k]) / (xl[k + 1] - xl[k] + 1e-30)) / fs)
            state = -1
    return np.array(ups), np.array(downs)


def analyze_tidal(flow: np.ndarray, fs: float, exp_positive: bool | None) -> tuple[Tidal | None, str]:
    """flow: any sign convention unless exp_positive is given (True: positive flow is expiration)."""
    x = flow - np.mean(flow)
    cut = min(5.0, 0.4 * fs / 2)
    xl = sosfiltfilt(butter(4, cut, fs=fs, output="sos"), x)
    amp = float(np.percentile(np.abs(xl), 95))
    if amp <= 0:
        return None, "flat signal"
    ups, downs = _crossings(xl, fs, 0.1 * amp)
    cyc = []
    for k in range(len(ups) - 1):
        d = downs[(downs > ups[k]) & (downs < ups[k + 1])]
        if len(d) == 1:
            cyc.append((ups[k], d[0], ups[k + 1]))
    if len(cyc) < MIN_CYCLES:
        return None, f"only {len(cyc)} complete breathing cycles found"
    a = xl - np.mean(xl)
    ac = np.correlate(a, a, "full")[len(a) - 1:]
    ac = ac / ac[0]
    lo, hi = int(1.2 * fs), min(int(12 * fs), len(ac) - 1)
    neg = np.where(ac[:hi] < 0)[0]
    start = int(neg[0]) if len(neg) else lo
    ac_peak = float(np.max(ac[max(lo, start):hi + 1])) if hi > max(lo, start) else 0.0   # reported, not a gate
    # net flow over COMPLETE cycles is zero: re-centre on that window (partial end cycles would bias it)
    i_a, i_b = int(round(cyc[0][0] * fs)), int(round(cyc[-1][2] * fs))
    win = flow[i_a:i_b]
    x = flow - (np.mean(win) if len(win) >= 2 else np.mean(flow))   # fall back to the whole segment if the window is degenerate
    per, pd_, nd, vp, vn = [], [], [], [], []
    for u0, d0, u1 in cyc:
        i0, i1, i2 = int(round(u0 * fs)), int(round(d0 * fs)), int(round(u1 * fs))
        per.append(u1 - u0); pd_.append(d0 - u0); nd.append(u1 - d0)
        vp.append(float(np.sum(x[i0:i1]) / fs)); vn.append(float(-np.sum(x[i1:i2]) / fs))
    vt_ = (np.array(vp) + np.array(vn)) / 2
    bal = float(np.mean(np.abs(np.array(vp) - np.array(vn)) / np.maximum(np.abs(vt_), 1e-12) < 0.3))
    if bal < BALANCE_MIN:
        return None, f"cycle volumes are not balanced like breathing (only {bal:.0%} of cycles have in/out volumes within 30%)"
    pd_, nd = np.array(pd_), np.array(nd)
    if exp_positive is not None:
        insp_pos, src = (not exp_positive), "from the forced-manoeuvre flow convention"
    else:
        mp, mn = float(np.mean(pd_)), float(np.mean(nd))
        if abs(mp - mn) / max(mp, mn) > 0.15:
            insp_pos, src = (mp < mn), "assuming inspiration is the shorter phase (quiet-breathing convention)"
        else:
            insp_pos, src = None, "phase durations too similar to tell inspiration from expiration"
    return Tidal(np.array(per), pd_, nd, np.array(vp), np.array(vn), ac_peak, bal, insp_pos, src, float(cyc[0][0]), float(cyc[-1][2])), "ok"
