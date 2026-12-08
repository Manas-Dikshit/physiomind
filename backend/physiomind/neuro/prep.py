"""EEG preparation: units, bad channels, mains notch, windowing and artefact-window rejection."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import filtfilt, iirnotch

from ..core.quality import fill_nan, flatline_fraction, line_noise
from ..probe.readers.types import Channel

UNIT_TO_UV = {"uv": 1.0, "µv": 1.0, "μv": 1.0, "mv": 1e3, "v": 1e6}
ABS_ARTEFACT_UV = 500.0     # PROVISIONAL: any |amplitude| above this within a window marks it as artefact (calibrated only)
REL_ARTEFACT = 6.0          # PROVISIONAL: window peak-to-peak above 6x the channel median peak-to-peak marks it as artefact
MIN_CLEAN_WINDOWS = 5
VAR_OUTLIER_LOG10 = 1.7     # PROVISIONAL: variance more than 50x the median channel's (and robust z > 5) excludes a channel


def uv_factor(unit: str | None) -> float | None:
    return UNIT_TO_UV.get(re.sub(r"[\s\.]", "", (unit or "").lower()))


@dataclass
class EegPrep:
    x: np.ndarray                       # (n_good, n) demeaned, in uV when calibrated
    labels: list[str]                   # good channels
    fs: float
    calibrated: bool
    excluded: dict = field(default_factory=dict)     # label -> reason
    seg_len: int = 0
    hop: int = 0
    starts: np.ndarray = field(default_factory=lambda: np.zeros(0, int))
    clean: np.ndarray = field(default_factory=lambda: np.zeros(0, bool))    # per window
    mains: float | None = None
    missing_fraction: float = 0.0
    flags: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def n(self) -> int:
        return self.x.shape[1]

    @property
    def n_clean(self) -> int:
        return int(self.clean.sum())

    def segments(self) -> np.ndarray:
        """(n_clean, n_good, seg_len)"""
        idx = self.starts[self.clean]
        return np.stack([self.x[:, s:s + self.seg_len] for s in idx]) if len(idx) else np.zeros((0, len(self.labels), self.seg_len))

    def sample_mask(self) -> np.ndarray:
        """True where a sample belongs to at least one clean window."""
        m = np.zeros(self.n, bool)
        for s in self.starts[self.clean]:
            m[s:s + self.seg_len] = True
        return m


def prepare_eeg(channels: list[Channel], duration_s: float) -> EegPrep | None:
    fs = max(set(c.fs for c in channels if c.fs), key=lambda f: sum(1 for c in channels if c.fs == f))
    group = [c for c in channels if c.fs and abs(c.fs - fs) < 1e-9]
    flags, notes, excluded = [], [], {}
    for c in channels:
        if c not in group:
            excluded[c.label] = "different sampling rate"
    n = min(len(c.data) for c in group)
    facs = [uv_factor(c.unit) for c in group]
    calibrated = all(f is not None for f in facs)
    if not calibrated:
        flags.append("voltage_unit_undeclared")
    miss, rows = [], []
    for c, f in zip(group, facs):
        v, m = fill_nan(c.data[:n]); miss.append(m)
        rows.append(v * (f if calibrated else 1.0))
    X = np.array(rows)
    good = []
    for i, c in enumerate(group):
        if np.ptp(X[i]) == 0 or flatline_fraction(X[i], fs) > 0.5:
            excluded[c.label] = "flat-lined"
        else:
            good.append(i)
    if len(good) >= 6:                     # variance outliers (needs enough channels for a robust reference)
        lv = np.log10(np.var(X[good], axis=1) + 1e-30)
        z = (lv - np.median(lv)) / max(1.4826 * np.median(np.abs(lv - np.median(lv))), 0.05)
        for k, i in enumerate(list(good)):
            # Both a robust z and a large absolute ratio (>=50x in variance): a channel with a strong physiological rhythm
            # (e.g. 4-25x alpha power) must stay in; only grossly noisy or saturated channels are dropped.
            if abs(z[k]) > 5 and abs(lv[k] - np.median(lv)) > VAR_OUTLIER_LOG10:
                excluded[group[i].label] = f"variance outlier (robust z {z[k]:.1f})"
                good.remove(i)
    if not good:
        return None
    X = X[good]
    labels = [group[i].label for i in good]
    ln = [line_noise(X[k], fs) for k in range(len(good))]
    mains = None
    r, f0 = max(ln, key=lambda t: t[0])
    if r > 10:
        mains = f0
        b, a = iirnotch(f0, 30.0, fs=fs)
        X = filtfilt(b, a, X, axis=1)
        flags.append(f"mains_interference_{int(f0)}hz_notched")
        notes.append(f"{int(f0)} Hz mains interference was detected and removed with a zero-phase notch filter.")
    X = X - X.mean(axis=1, keepdims=True)
    seg_len = int(round((4.0 if duration_s >= 30 else 2.0) * fs))
    hop = seg_len // 2
    starts = np.arange(0, n - seg_len + 1, hop)
    ptp = np.array([[np.ptp(X[k, s:s + seg_len]) for s in starts] for k in range(len(good))])   # (ch, win)
    bad = np.zeros(len(starts), bool)
    if len(starts) >= 8:
        med = np.median(ptp, axis=1, keepdims=True)
        bad |= (ptp > REL_ARTEFACT * np.maximum(med, 1e-12)).any(axis=0)
    if calibrated:
        bad |= np.array([np.abs(X[:, s:s + seg_len]).max() for s in starts]) > ABS_ARTEFACT_UV
    if bad.mean() > 0.5:
        flags.append("majority_of_windows_rejected_as_artefact")
    elif bad.any():
        flags.append("artefact_windows_rejected")
    return EegPrep(x=X, labels=labels, fs=fs, calibrated=calibrated, excluded=excluded, seg_len=seg_len, hop=hop,
                   starts=starts, clean=~bad, mains=mains, missing_fraction=float(np.mean(miss)), flags=flags, notes=notes)
