"""Channel roles, unit conversion, flow/volume derivation and zero-flow offset estimation."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import savgol_filter

from ..core.quality import fill_nan
from ..probe.readers.types import Channel
from .units import factor

_FLOW = re.compile(r"flow", re.I)
_VOL = re.compile(r"volume|\bvol\b|fvc", re.I)
_PRES = re.compile(r"pressure|\bpaw\b|\bpao\b|\bpes\b", re.I)


@dataclass
class Prepared:
    fs: float
    flow: np.ndarray | None          # L/s if calibrated (else native), sign as in the file
    vol: np.ndarray | None           # L if calibrated (else native), sign as in the file
    pres: np.ndarray | None          # cmH2O
    calibrated: bool                 # flow/volume unit known
    flow_src: str                    # "channel" | "derived_from_volume"
    vol_src: str                     # "channel" | "integrated" | "none"
    labels: dict = field(default_factory=dict)
    missing_fraction: float = 0.0
    flags: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def n(self) -> int:
        return len(self.flow)


def _odd(n: int) -> int:
    return n if n % 2 else n + 1


def cumtrapz(f: np.ndarray, fs: float) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum((f[1:] + f[:-1]) / 2.0) / fs])


def prepare(channels: list[Channel]) -> Prepared | None:
    pick = {}
    for kind, rx in (("flow", _FLOW), ("vol", _VOL), ("pres", _PRES)):
        for c in channels:
            if rx.search(c.label) and c.fs and kind not in pick and c not in pick.values():
                pick[kind] = c
    if "flow" not in pick and "vol" not in pick:
        return None
    ref = pick.get("flow") or pick["vol"]
    fs = ref.fs
    flags, notes = [], []
    n = min(len(c.data) for c in pick.values() if abs(c.fs - fs) < 1e-6)
    use = {k: c for k, c in pick.items() if abs(c.fs - fs) < 1e-6}
    for k, c in pick.items():
        if k not in use:
            flags.append(f"{k}_channel_ignored_different_rate")
    miss = []

    def load(c, kind):
        x, m = fill_nan(c.data[:n]); miss.append(m)
        f = factor(kind, c.unit)
        return x * (f if f else 1.0), f is not None

    flow = vol = pres = None
    fl_ok = vl_ok = False
    if "flow" in use:
        flow, fl_ok = load(use["flow"], "flow")
    if "vol" in use:
        vol, vl_ok = load(use["vol"], "vol")
    if "pres" in use:
        pres, pr_ok = load(use["pres"], "pres")
        if not pr_ok:
            flags.append("pressure_unit_undeclared")
    flow_src = "channel"
    if flow is None or (not fl_ok and vl_ok):       # derive flow from the calibrated volume channel
        w = _odd(max(5, int(0.08 * fs)))
        flow = savgol_filter(vol, w, 3, deriv=1, delta=1.0 / fs)
        fl_ok, flow_src = vl_ok, "derived_from_volume"
        notes.append("flow was derived by differentiating the volume channel (Savitzky-Golay, ~80 ms)")
    vol_src = "channel" if vol is not None and (vl_ok or not fl_ok) else "none"
    if vol is not None and not vl_ok and fl_ok:
        vol, vol_src = None, "none"
        flags.append("volume_channel_ignored_unit_undeclared")
    if vol is None:
        vol_src = "none"
    calibrated = bool(fl_ok)
    if not calibrated:
        flags.append("flow_unit_undeclared")
    return Prepared(fs=fs, flow=flow, vol=vol, pres=pres, calibrated=calibrated, flow_src=flow_src, vol_src=vol_src,
                    labels={k: c.label for k, c in use.items()}, missing_fraction=float(np.mean(miss)) if miss else 0.0,
                    flags=flags, notes=notes)


def smooth(x: np.ndarray, fs: float, win_s: float = 0.03) -> np.ndarray:
    w = max(1, int(win_s * fs))
    return x if w == 1 else np.convolve(x, np.ones(w) / w, mode="same")


def quiet_window(f: np.ndarray, fs: float):
    """Zero-flow baseline from the quiet period BEFORE the first strong flow rise: (median, sd, n) or None.
    Deliberately not searched elsewhere: the slow tail of a manoeuvre can look quiet and would bias the offset."""
    sm = smooth(f, fs)
    mx = float(np.max(np.abs(sm)))
    if mx <= 0:
        return None
    first = int(np.argmax(np.abs(sm) >= 0.1 * mx))
    seg = f[int(0.05 * fs): first - int(0.1 * fs)]
    if len(seg) < max(8, int(0.4 * fs)):
        return None
    med, sd = float(np.median(seg)), float(np.std(seg))
    if abs(med) > 0.05 * mx or sd > 0.03 * mx:
        return None
    return med, sd, len(seg)


def expiratory_sign(flow: np.ndarray, fs: float) -> tuple[int, bool]:
    """Forced manoeuvre: the largest-magnitude flow excursion is taken to be expiratory.
    Returns (sign of expiration, ambiguous) - ambiguous when the opposite peak is >=90% as large."""
    sm = smooth(flow, fs)
    i = int(np.argmax(np.abs(sm)))
    s = 1 if sm[i] >= 0 else -1
    opp = float(np.max(-s * sm))
    return s, opp >= 0.9 * abs(sm[i])


def breathlike(flow: np.ndarray, fs: float) -> tuple[bool, dict]:
    """Rejects noise: breathing flow is band-limited; white noise spreads power over the whole band."""
    from scipy.signal import welch
    x = flow - np.mean(flow)
    if np.std(x) == 0:
        return False, {"reason": "constant signal"}
    f, p = welch(x, fs=fs, nperseg=min(len(x), int(8 * fs)))
    cut = min(10.0, 0.5 * fs / 2)
    frac = float(np.sum(p[f <= cut]) / np.sum(p))
    return frac >= 0.85, {"low_band_fraction": frac, "cutoff_hz": cut}


def flow_noise_sd(x: np.ndarray) -> float:
    """Robust white-noise sd from the second difference (insensitive to slow breathing flow)."""
    d = np.diff(x, 2)
    return float(1.4826 * np.median(np.abs(d - np.median(d))) / np.sqrt(6.0))
