"""Welch-type spectra, aperiodic (1/f) separation, stable oscillatory-peak detection and band power.

All thresholds marked PROVISIONAL are engineering choices, not values calibrated on real EEG.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..core.uncertainty import block_indices

BANDS = {"delta": (1.0, 4.0), "theta": (4.0, 8.0), "alpha": (8.0, 13.0), "beta": (13.0, 30.0), "gamma": (30.0, 45.0)}
PEAK_Z = 5.0               # PROVISIONAL: a peak must exceed the aperiodic fit by 1 + PEAK_Z/sqrt(K_eff)
STABILITY_MIN = 0.8        # PROVISIONAL: share of bootstrap resamples that must reproduce the peak within +-0.5 Hz
EXPONENT_MIN = 0.3         # PROVISIONAL: below this, with no stable peak, the spectrum is flat like white noise
FMAX = 50.0


def spectra(segs: np.ndarray, fs: float):
    """segs (n_seg, n_ch, L) -> f, X (rfft, scaled so |X|^2 is a one-sided density in unit^2/Hz), P = |X|^2."""
    L = segs.shape[-1]
    w = np.hanning(L)
    X = np.fft.rfft((segs - segs.mean(axis=-1, keepdims=True)) * w, axis=-1)
    f = np.fft.rfftfreq(L, 1.0 / fs)
    keep = f <= min(FMAX, fs / 2)
    X = X[..., keep] * np.sqrt(2.0 / (fs * np.sum(w ** 2)))
    f = f[keep]
    scale = np.ones_like(f)
    if f[-1] >= fs / 2 - 1e-9:
        X[..., -1] /= np.sqrt(2.0)
    X[..., 0] /= np.sqrt(2.0)
    return f, X, np.abs(X) ** 2


def aperiodic_fit(f, p, lo=2.0, hi=40.0, excl=((47.0, 53.0), (57.0, 63.0))):
    """Straight line in log-log; one-sided sigma clipping removes peaks. Returns (slope, intercept)."""
    m = (f >= lo) & (f <= hi)
    for a, b in excl:
        m &= ~((f >= a) & (f <= b))
    x, y = np.log10(f[m]), np.log10(np.maximum(p[m], 1e-30))
    keep = np.ones(len(x), bool)
    beta = np.array([0.0, float(np.mean(y))])
    for _ in range(8):
        A = np.column_stack([x[keep], np.ones(keep.sum())])
        beta = np.linalg.lstsq(A, y[keep], rcond=None)[0]
        res = y - (beta[0] * x + beta[1])
        sd = max(1.4826 * float(np.median(np.abs(res[keep] - np.median(res[keep])))), 1e-3)
        new = res <= np.median(res[keep]) + 2.5 * sd
        if (new == keep).all():
            break
        keep = new
    return float(beta[0]), float(beta[1])


@dataclass
class Peak:
    freq: float
    ratio: float          # power / aperiodic fit at the peak
    fwhm: float


def find_peaks_ratio(f, p, k_eff, fit=None, fmin=1.0, fmax=40.0, max_peaks=5):
    slope, icpt = fit or aperiodic_fit(f, p)
    base = 10 ** (slope * np.log10(np.maximum(f, 1e-9)) + icpt)
    ratio = p / base
    rs = np.convolve(ratio, [0.25, 0.5, 0.25], "same")
    thr = 1.0 + PEAK_Z / np.sqrt(max(k_eff, 1.0))
    ok = (f >= fmin) & (f <= fmax) & ~((f >= 47) & (f <= 53)) & ~((f >= 57) & (f <= 63))
    peaks = []
    for i in range(1, len(f) - 1):
        if ok[i] and rs[i] >= thr and rs[i] >= rs[i - 1] and rs[i] > rs[i + 1]:
            l0, l1, l2 = np.log(rs[i - 1]), np.log(rs[i]), np.log(rs[i + 1])
            den = l0 - 2 * l1 + l2
            off = 0.5 * (l0 - l2) / den if den < 0 else 0.0
            df = f[1] - f[0]
            half = 1.0 + (rs[i] - 1.0) / 2.0
            a = i
            while a > 0 and rs[a] > half:
                a -= 1
            b = i
            while b < len(f) - 1 and rs[b] > half:
                b += 1
            fw = (f[b] - f[a]) if b > a else df
            peaks.append(Peak(float(f[i] + off * df), float(rs[i]), float(fw)))
    peaks.sort(key=lambda t: -t.ratio)
    return peaks[:max_peaks], slope, thr


def band_masks(f):
    return {b: (f >= lo) & (f < hi) for b, (lo, hi) in BANDS.items()}


def band_powers(P_ch, f):
    """P_ch (n_ch, F) -> (abs (n_ch, 5), rel (n_ch, 5)); integral = sum(P) * df over lo <= f < hi."""
    df = f[1] - f[0]
    m = band_masks(f)
    ab = np.stack([P_ch[:, m[b]].sum(axis=1) * df for b in BANDS], axis=1)
    return ab, ab / np.maximum(ab.sum(axis=1, keepdims=True), 1e-30)


@dataclass
class DominantResult:
    peak: Peak | None
    stable: bool
    stability: float
    freq_interval: tuple[float, float] | None
    ratio_db_interval: tuple[float, float] | None
    fwhm_interval: tuple[float, float] | None
    exponent: float
    exponent_interval: tuple[float, float]
    all_peaks: list
    threshold: float


def dominant_frequency(P: np.ndarray, f, rng, n_boot=200) -> DominantResult:
    """P (n_seg, n_ch, F) per-window spectra. Peak detection on the channel-mean spectrum, bootstrapped over windows."""
    n_seg = P.shape[0]
    k_eff = 0.95 * n_seg
    Pm = P.mean(axis=(0, 1))
    peaks, slope, thr = find_peaks_ratio(f, Pm, k_eff)
    main = peaks[0] if peaks else None
    Pc = P.mean(axis=1)                                   # (n_seg, F)
    fr, rr, wr, er = [], [], [], []
    hit = 0
    for _ in range(n_boot):
        idx = block_indices(n_seg, rng)
        pm = Pc[idx].mean(axis=0)
        pk, sl, _ = find_peaks_ratio(f, pm, k_eff)
        er.append(-sl)
        if main is not None and pk and abs(pk[0].freq - main.freq) <= 0.5:
            hit += 1
            fr.append(pk[0].freq); rr.append(10 * np.log10(pk[0].ratio)); wr.append(pk[0].fwhm)
    stability = hit / n_boot if main is not None else 0.0
    ex_iv = tuple(float(v) for v in np.percentile(er, [2.5, 97.5]))
    if main is None:
        return DominantResult(None, False, 0.0, None, None, None, float(-slope), ex_iv, [], thr)
    pi = lambda a: tuple(float(v) for v in np.percentile(a, [2.5, 97.5])) if len(a) >= 10 else None
    return DominantResult(main, stability >= STABILITY_MIN, stability, pi(fr), pi(rr), pi(wr), float(-slope), ex_iv, peaks, thr)
