"""Forced-expiration extraction (FVC, FEV1, PEF, FEF, back-extrapolation) with definition-sensitivity intervals.

Time zero is the back-extrapolated start (tangent at peak flow). Intervals are the min/max over a fixed set of
analysis variants (time-zero definition x end-of-test tolerance), widened by two stated error floors: the
zero-flow offset uncertainty integrated over the test, and one-sample time resolution.
All thresholds here are PROVISIONAL and not yet calibrated on real spirometry.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import find_peaks

from .signals import smooth

MAX_RISE_S = 0.35          # onset-to-peak time for a forced manoeuvre (tidal flow peaks later)
MIN_PEF_LS = 1.5           # only applied when flow is calibrated in L/s
MIN_VOL_L = 0.3            # exhaled volume needed to call a segment a forced manoeuvre (calibrated)
VARIANTS = [("bev", 0.03, 0.025), ("thr", 0.01, 0.025), ("thr", 0.05, 0.025), ("bev", 0.03, 0.05), ("bev", 0.01, 0.025),
            ("bev", 0.03, 0.01)]


@dataclass
class Manoeuvre:
    ip: int
    start: int
    end: int
    plateau: bool
    rise_s: float
    pef: float
    fvc: float
    fev1: float | None
    fef2575: float | None
    fef50: float | None
    bev: float
    fet: float
    onset_s: float
    ranges: dict = field(default_factory=dict)
    floors: dict = field(default_factory=dict)
    concavity: float | None = None
    flags: list = field(default_factory=list)


def _onset(sm, ip, thr):
    i = ip
    while i > 0 and sm[i] >= thr:
        i -= 1
    return i


def _insp_start(sm, ip, thr, fs, lim):
    w = max(2, int(0.05 * fs))
    neg = (sm[ip:lim + 1] < -thr).astype(int)
    if len(neg) < w:
        return lim
    run = np.convolve(neg, np.ones(w, int), "valid")
    hit = np.where(run == w)[0]
    return ip + int(hit[0]) if len(hit) else lim


def _end(V, fs, ip, tol, lim):
    one = int(round(fs))
    for k in range(ip + max(1, int(0.3 * fs)), lim):
        if k + one > lim:
            break
        if V[k + one] - V[k] < tol:
            return k + one, True   # volume at the end of the examined 1 s plateau window
    return lim, False


def _crossing(Vm, base, target, i0):
    """Fractional index (relative to array start i0) where running-max volume first reaches `target`."""
    k = int(np.searchsorted(Vm, target))
    if k <= 0 or k >= len(Vm):
        return None
    a, b = Vm[k - 1], Vm[k]
    return i0 + (k - 1) + ((target - a) / (b - a) if b > a else 0.0)


def _measure(sm, V, fs, ip, pef, start, mode, tol, lim):
    """FVC: total volume exhaled from flow onset. FEV1: volume in the first second from time zero (ATS convention)."""
    n = len(V)
    idx = np.arange(n)
    Vs = float(V[start])
    t0 = max(float(start), ip - (V[ip] - Vs) / pef * fs) if mode == "bev" else float(start)
    V0 = float(np.interp(t0, idx, V))
    j, plateau = _end(V, fs, ip, tol, lim)
    fvc = float(V[j] - Vs)
    if fvc <= 0:
        return None
    if t0 + fs <= j:
        fev1 = float(np.interp(t0 + fs, idx, V) - V0)
    elif plateau:
        fev1 = float(V[j] - V0)
    else:
        fev1 = None
    seg = np.maximum.accumulate(V[start:j + 1])
    t25, t50, t75 = (_crossing(seg, Vs, Vs + q * fvc, start) for q in (0.25, 0.50, 0.75))
    fef2575 = 0.5 * fvc / ((t75 - t25) / fs) if t25 is not None and t75 is not None and t75 > t25 else None
    fef50 = float(np.interp(t50, idx, sm)) if t50 is not None else None
    return dict(t0=t0, V0=V0, j=j, plateau=plateau, fvc=fvc, fev1=fev1, fef2575=fef2575, fef50=fef50, t25=t25, t50=t50, t75=t75,
                bev=V0 - Vs, fet=(j - t0) / fs)


def _concavity(sm, V, ip, j):
    Vp, Ve = V[ip], V[j]
    if Ve - Vp <= 0 or j - ip < 5:
        return None
    Vm = np.maximum.accumulate(V[ip:j + 1])
    Vu, ui = np.unique(Vm, return_index=True)
    if len(Vu) < 5:
        return None
    grid = np.linspace(Vp, Ve, 200)
    curve = np.interp(grid, Vu, sm[ip:j + 1][ui])
    chord = sm[ip] * (Ve - grid) / (Ve - Vp)
    den = np.trapezoid(chord, grid)
    return float(np.trapezoid(chord - curve, grid) / den) if den > 0 else None


def analyze_forced(f_e, V, fs, calibrated, quiet) -> list[Manoeuvre]:
    """f_e: expiration-positive baseline-corrected flow; V: expiration-positive cumulative volume (same units)."""
    sm = smooth(f_e, fs)
    mx = float(sm.max())
    if mx <= 0:
        return []
    qsd = quiet[1] if quiet else 0.0
    pk, _ = find_peaks(sm, height=0.5 * mx, distance=int(3 * fs))
    n = len(f_e)
    starts = [_onset(sm, int(p), max(0.03 * sm[p], 4 * qsd)) for p in pk]
    out: list[Manoeuvre] = []
    for k, ip in enumerate(pk):
        ip = int(ip)
        pef_s = float(sm[ip])
        thr = max(0.03 * pef_s, 4 * qsd)
        start = starts[k]
        rise = (ip - start) / fs
        nxt = starts[k + 1] - 1 if k + 1 < len(pk) else n - 1
        lim = min(_insp_start(sm, ip, thr, fs, min(nxt, n - 1)), nxt, n - 1)
        if rise > MAX_RISE_S or (calibrated and pef_s < MIN_PEF_LS):
            continue
        vol_unit_scale = 1.0 if calibrated else max(float(np.max(V) - np.min(V)), 1e-12)
        res = []
        for mode, frac, tol in VARIANTS:
            st = _onset(sm, ip, max(frac * pef_s, 4 * qsd))
            t = tol if calibrated else (tol / 5.0) * vol_unit_scale   # unit-free: tolerance as a share of the volume excursion
            m = _measure(sm, V, fs, ip, pef_s, st, mode, t, lim)
            if m:
                res.append(m)
        if not res or (calibrated and res[0]["fvc"] < MIN_VOL_L):
            continue
        p = res[0]
        rng = {}
        for key in ("fvc", "fev1", "fef2575", "fef50", "bev", "fet"):
            vals = [r[key] for r in res if r[key] is not None]
            rng[key] = (min(vals), max(vals)) if len(vals) == len(res) else None
        pef_raw = float(np.max(f_e[max(0, ip - int(0.1 * fs)): ip + int(0.1 * fs) + 1]))
        floors = {}
        one = int(round(fs))
        j = int(p["j"])
        # Tail truncation: any plateau rule stops while a slow tail is still flowing. Estimate the volume still to come
        # from the geometric decay of the last two 1 s volume increments; if there is no decay, fall back to 9x the last.
        if j - 2 * one >= 0:
            d1, d2 = float(V[j] - V[j - one]), float(V[j - one] - V[j - 2 * one])
            r = float(np.clip(d1 / d2, 0.0, 0.9)) if d2 > 0 and d1 > 0 else (0.9 if d1 > 0 else 0.0)
            floors["fvc_up"] = max(d1, 0.0) * r / (1 - r)
        # FEF landmarks: a two-sample timing error moves a flow value by (local slope x error), and the 25-75% mean flow by
        # its relative timing error over the landmark spacing.
        if p["t50"] is not None and p["fef50"] is not None:
            floors["fef50"] = 2.0 / fs * abs(float(np.gradient(sm)[int(round(p["t50"]))]) * fs)
        if p["t25"] is not None and p["t75"] is not None and p["fef2575"] is not None:
            floors["fef2575"] = p["fef2575"] * 2.0 / max(p["t75"] - p["t25"], 1.0)
        if quiet:
            se = 1.96 * quiet[1] / np.sqrt(max(quiet[2], 1))   # 95% half-width of the zero-flow offset estimate
            fe = float(sm[min(n - 1, int(p["j"]))]) / fs
            floors["fvc"] = se * max(p["fet"] + (p["t0"] - start) / fs, 1.0) + fe
            floors["fev1"] = se * 1.0 + float(sm[min(n - 1, int(p["t0"] + fs))]) / fs
        flags = []
        if not quiet:
            flags.append("baseline_offset_unverified")
        if not p["plateau"]:
            flags.append("no_volume_plateau")
            if p["fet"] < 6.0:
                flags.append("early_termination_possible")
        if p["plateau"]:
            k_plat = int(p["j"]) - one
            if sm[max(0, k_plat - int(0.1 * fs))] > 0.05 * pef_s:   # flow still >5% of peak just before the "plateau"
                flags.append("abrupt_end_of_expiration")
        if calibrated and p["bev"] > max(0.15, 0.05 * p["fvc"]):
            flags.append("slow_start_large_back_extrapolated_volume")
        w = sm[ip: ip + int(1.5 * fs) + 1]
        if len(w) > 5 and len(find_peaks(w, prominence=0.15 * pef_s)[0]):
            flags.append("cough_like_dip_after_peak")
        out.append(Manoeuvre(ip=ip, start=start, end=int(p["j"]), plateau=p["plateau"], rise_s=rise, pef=pef_raw,
                             fvc=p["fvc"], fev1=p["fev1"], fef2575=p["fef2575"], fef50=p["fef50"], bev=p["bev"], fet=p["fet"],
                             onset_s=p["t0"] / fs, ranges=rng, floors=floors, concavity=_concavity(sm, V, ip, p["j"]), flags=flags))
    return out


def find_pif(f_e, fs, m: Manoeuvre, calibrated, quiet):
    """Largest inspiratory flow in a contiguous inspiratory segment adjacent to the manoeuvre (+-10 s)."""
    sm = smooth(f_e, fs)
    thr = max(0.03 * float(sm[m.ip]), 4 * (quiet[1] if quiet else 0.0))
    best = None
    for lo, hi in ((m.end, min(len(f_e), m.end + int(10 * fs))), (max(0, m.start - int(10 * fs)), m.start)):
        neg = sm[lo:hi] < -thr
        i = 0
        while i < len(neg):
            if neg[i]:
                j = i
                while j < len(neg) and neg[j]:
                    j += 1
                vol = float(np.sum(-f_e[lo + i:lo + j]) / fs)
                if (not calibrated or vol >= 0.5 * m.fvc) and j - i >= max(2, int(0.1 * fs)):
                    pk = float(np.max(-f_e[lo + i:lo + j]))
                    best = pk if best is None or pk > best else best
                i = j
            else:
                i += 1
    return best
