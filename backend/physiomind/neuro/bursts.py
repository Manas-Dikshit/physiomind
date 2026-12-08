"""Band-limited amplitude bursts, defined relative to the recording's own median envelope."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

BURST_FACTOR = 4.0          # PROVISIONAL: envelope must exceed 4x the recording's median envelope
MERGE_GAP_S = 0.3
EDGE_S = 1.0                # filter edge effects trimmed


@dataclass
class Burst:
    start: float
    end: float
    n_channels: int
    contrast: float        # peak envelope / median envelope
    hf_suspect: bool = False


def _runs(b):
    d = np.diff(np.r_[0, b.astype(int), 0])
    return np.where(d == 1)[0], np.where(d == -1)[0]


def envelope(x, fs, band):
    sos = butter(4, band, btype="band", fs=fs, output="sos")
    fc = 0.5 * (band[0] + band[1])
    env = np.abs(hilbert(sosfiltfilt(sos, x)))
    w = max(1, int(fs / fc))
    return np.convolve(env, np.ones(w) / w, "same")


def detect_bursts(x: np.ndarray, fs: float, band: tuple[float, float], mask: np.ndarray, hf_band=(30.0, 45.0)) -> tuple[list[Burst], float]:
    """x (n_ch, n); mask True where data are clean. Returns (events merged across channels, clean minutes)."""
    n = x.shape[1]
    fc = 0.5 * (band[0] + band[1])
    min_len = max(3.0 / fc, 0.2)
    edge = int(EDGE_S * fs)
    ok = mask.copy(); ok[:edge] = False; ok[n - edge:] = False
    use_hf = fs / 2 > hf_band[1] + 2
    raw = []
    for c in range(x.shape[0]):
        env = envelope(x[c], fs, band)
        base = float(np.median(env[ok])) if ok.any() else 0.0
        if base <= 0:
            continue
        hf = envelope(x[c], fs, hf_band) if use_hf else None
        hf_base = float(np.median(hf[ok])) if use_hf else 0.0
        above = (env > BURST_FACTOR * base) & ok
        for a, b in zip(*_runs(above)):
            if (b - a) / fs >= min_len:
                sus = bool(use_hf and hf_base > 0 and np.mean(hf[a:b]) > 2.0 * hf_base)
                raw.append((a / fs, b / fs, c, float(env[a:b].max() / base), sus))
    raw.sort()
    merged: list[Burst] = []
    chans: list[set] = []
    for s, e, c, k, sus in raw:
        if merged and s <= merged[-1].end + MERGE_GAP_S:
            m = merged[-1]
            m.end = max(m.end, e); m.contrast = max(m.contrast, k); m.hf_suspect |= sus
            chans[-1].add(c)
            m.n_channels = len(chans[-1])
        else:
            merged.append(Burst(s, e, 1, k, sus)); chans.append({c})
    return merged, float(ok.sum() / fs / 60.0)
