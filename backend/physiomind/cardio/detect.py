"""R-peak detection and beat-template statistics."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import butter, filtfilt, find_peaks, iirnotch, sosfiltfilt


def bandpass(x, fs: float, lo: float, hi: float, order: int = 3) -> np.ndarray:
    hi = min(hi, 0.45 * fs)
    if lo >= hi:
        return np.asarray(x, float) - np.mean(x)
    sos = butter(order, [lo, hi], btype="band", fs=fs, output="sos")
    return sosfiltfilt(sos, x)


def detect_r_peaks(x, fs: float) -> np.ndarray:
    """Energy-envelope detector (Pan-Tompkins style) with local refinement on the 0.5-40 Hz signal."""
    y = bandpass(x, fs, 5.0, 15.0)
    d = np.diff(y, prepend=y[0])
    w = max(1, int(0.1 * fs))
    env = np.convolve(d * d, np.ones(w) / w, mode="same")
    p99 = float(np.percentile(env, 99))
    if p99 <= 0:
        return np.array([], dtype=int)
    dist = max(1, int(0.25 * fs))
    pk, _ = find_peaks(env, height=0.3 * p99, distance=dist)
    if len(pk) >= 3:
        pk, _ = find_peaks(env, height=0.3 * float(np.median(env[pk])), distance=dist)
    z = bandpass(x, fs, 0.5, 40.0)
    half = max(1, int(0.06 * fs))
    out: list[int] = []
    for p in pk:
        lo, hi = max(0, p - half), min(len(z), p + half + 1)
        out.append(lo + int(np.argmax(np.abs(z[lo:hi]))))
    res: list[int] = []
    for j in sorted(set(out)):
        if res and j - res[-1] < int(0.2 * fs):
            if abs(z[j]) > abs(z[res[-1]]):
                res[-1] = j
        else:
            res.append(j)
    return np.array(res, dtype=int)


@dataclass
class BeatSet:
    beats: np.ndarray        # (n, L) beat windows from the 0.5-40 Hz signal
    peaks: np.ndarray        # sample index of each used beat's R peak
    r_i: int                 # index of R within each window
    pre_n: int
    post_n: int


def extract_beats(z: np.ndarray, peaks: np.ndarray, fs: float, rr_med_s: float) -> BeatSet | None:
    pre_n = int(round(min(0.30, 0.45 * rr_med_s) * fs))
    post_n = int(round(float(np.clip(rr_med_s - 0.2, 0.25, 0.55)) * fs))
    keep = peaks[(peaks - pre_n >= 0) & (peaks + post_n < len(z))]
    if len(keep) < 3:
        return None
    beats = np.stack([z[p - pre_n: p + post_n + 1] for p in keep])
    return BeatSet(beats, keep, pre_n, pre_n, post_n)


def beat_stats(beats: np.ndarray) -> dict:
    tmpl = np.median(beats, axis=0)
    resid = beats - tmpl
    mad = 1.4826 * float(np.median(np.abs(resid - np.median(resid))))
    t = tmpl - tmpl.mean()
    tn = np.linalg.norm(t)
    corr = np.array([
        0.0 if tn == 0 or np.linalg.norm(b - b.mean()) == 0
        else float(np.dot(t, b - b.mean()) / (tn * np.linalg.norm(b - b.mean())))
        for b in beats
    ])
    var_res = max(float(np.var(resid)), 1e-30)
    return {
        "template": tmpl,
        "corr": corr,
        "corr_median": float(np.median(corr)),
        "noise_sd_template": 1.2533 * mad / np.sqrt(len(beats)),
        "snr_db": 10 * np.log10(max(float(np.var(tmpl)), 1e-30) / var_res),
        # peakedness of the median beat: a QRS complex is a sharp, localised event (sinusoid ~1.4, square ~1)
        "crest": float(np.max(np.abs(tmpl - np.median(tmpl))) / max(float(np.std(tmpl)), 1e-30)),
    }


def notch(x, fs: float, f0: float, q: float = 30.0) -> np.ndarray:
    b, a = iirnotch(f0, q, fs=fs)
    return filtfilt(b, a, x)


def refine_peaks(z: np.ndarray, peaks, fs: float, half_s: float = 0.04) -> np.ndarray:
    """Re-align peaks on the largest deflection of `z`, then drop duplicates closer than 0.2 s."""
    half = max(1, int(half_s * fs))
    out = []
    for p in peaks:
        lo, hi = max(0, int(p) - half), min(len(z), int(p) + half + 1)
        out.append(lo + int(np.argmax(np.abs(z[lo:hi]))))
    res: list[int] = []
    for j in sorted(set(out)):
        if res and j - res[-1] < int(0.2 * fs):
            if abs(z[j]) > abs(z[res[-1]]):
                res[-1] = j
        else:
            res.append(j)
    return np.array(res, dtype=int)


def merge_detections(dets: list[tuple[np.ndarray, float]], fs: float, gap_s: float = 0.15) -> np.ndarray:
    """Consensus of per-lead detections: cluster peaks closer than gap_s; keep the member from the best-quality lead."""
    items = sorted((int(p), q) for pk, q in dets for p in pk)
    gap = int(gap_s * fs)
    out, cluster = [], []
    for p, q in items:
        if cluster and p - cluster[-1][0] > gap:
            out.append(max(cluster, key=lambda t: t[1])[0]); cluster = []
        cluster.append((p, q))
    if cluster:
        out.append(max(cluster, key=lambda t: t[1])[0])
    return np.array(out, dtype=int)
