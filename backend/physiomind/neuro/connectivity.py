"""Channel-to-channel relationships from windowed cross-spectra.

Magnitude-squared coherence is bias-corrected for the finite number of windows. It is NOT a measure of neural
connectivity: volume conduction and a shared reference make nearby scalp channels coherent. The absolute imaginary part
of coherence is reported alongside because instantaneous (zero-lag) mixing contributes nothing to it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..core.uncertainty import block_indices
from .spectra import BANDS

MAX_CHANNELS = 24


@dataclass
class Cross:
    f: np.ndarray
    Sxx: np.ndarray        # (n_seg, n_ch, F)
    Sxy: np.ndarray        # (n_seg, n_pair, F) complex
    pairs: list
    labels: list


def cross_spectra(X: np.ndarray, f, labels) -> Cross:
    """X (n_seg, n_ch, F) scaled FFTs. Uses at most MAX_CHANNELS channels (evenly spaced)."""
    n_ch = X.shape[1]
    sel = np.unique(np.linspace(0, n_ch - 1, min(n_ch, MAX_CHANNELS)).round().astype(int))
    Xs = X[:, sel, :]
    pairs = [(a, b) for a in range(len(sel)) for b in range(a + 1, len(sel))]
    Sxy = np.stack([Xs[:, a, :] * np.conj(Xs[:, b, :]) for a, b in pairs], axis=1)
    return Cross(f, np.abs(Xs) ** 2, Sxy, pairs, [labels[i] for i in sel])


def _stats(cr: Cross, w: np.ndarray, k_eff: float):
    """Weighted (resampled) coherence per pair/frequency: returns (coh_bias_corrected, abs_imag_coh)."""
    w = w / w.sum()
    Sxy = np.tensordot(w, cr.Sxy, axes=(0, 0))                 # (pair, F)
    Sxx = np.tensordot(w, cr.Sxx, axes=(0, 0))                 # (ch, F)
    a = np.array([p[0] for p in cr.pairs]); b = np.array([p[1] for p in cr.pairs])
    den = np.maximum(Sxx[a] * Sxx[b], 1e-30)
    coh = np.abs(Sxy) ** 2 / den
    coh_c = np.maximum(coh - (1.0 - coh) ** 2 / k_eff, 0.0)
    imag = np.abs(Sxy.imag) / np.sqrt(den)
    return coh_c, imag


def band_means(cr: Cross, w, k_eff):
    coh, imag = _stats(cr, w, k_eff)
    out = {}
    for b, (lo, hi) in BANDS.items():
        m = (cr.f >= lo) & (cr.f < hi)
        out[b] = (float(coh[:, m].mean()), float(imag[:, m].mean()))
    return out


def effective_k(w: np.ndarray) -> float:
    """Effective number of independent windows for weights w (50%-overlap Hann windows are ~5% correlated)."""
    return 0.95 * float(w.sum() ** 2 / np.sum(w ** 2))


def coherence_bands(cr: Cross, rng, n_boot=200, subset: np.ndarray | None = None):
    """Point estimate and bootstrap intervals per band. `subset` selects windows (e.g. one half of the recording)."""
    n = cr.Sxx.shape[0]
    base = np.ones(n) if subset is None else subset.astype(float)
    idx_base = np.where(base > 0)[0]
    pt = band_means(cr, base, effective_k(base))
    reps = {b: ([], []) for b in BANDS}
    m = len(idx_base)
    for _ in range(n_boot):
        pick = idx_base[block_indices(m, rng)]
        w = np.bincount(pick, minlength=n).astype(float)
        r = band_means(cr, w, effective_k(w))
        for b in BANDS:
            reps[b][0].append(r[b][0]); reps[b][1].append(r[b][1])
    out = {}
    for b in BANDS:
        ci = tuple(float(v) for v in np.percentile(reps[b][0], [2.5, 97.5]))
        ii = tuple(float(v) for v in np.percentile(reps[b][1], [2.5, 97.5]))
        out[b] = dict(coh=pt[b][0], coh_ci=ci, imag=pt[b][1], imag_ci=ii)
    return out
