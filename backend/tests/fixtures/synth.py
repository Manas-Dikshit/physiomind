"""Known-truth synthetic signal generators and file writers (test fixtures)."""
from __future__ import annotations

import math

import numpy as np


P_ON_REL_R = -0.16 - 1.95 * 0.025   # analytic P onset: 15%-of-peak contour of the P Gaussian
T_END_REL_R = 0.25 + 1.95 * 0.045    # analytic T end: 15%-of-peak contour of the T Gaussian
_WAVES = [(-0.16, 0.025, 0.12), (-0.025, 0.008, -0.10), (0.0, 0.010, 1.0), (0.025, 0.009, -0.20), (0.25, 0.045, 0.30)]


def synth_ecg(fs=250, duration=30.0, hr=60.0, seed=0, noise_mv=0.01, rr_sd_ms=0.0, scale=1.0, noise_seed=None,
              beat_times=None):
    """Gaussian-component ECG. Returns (signal_mV, truth). Beat times depend on `seed`, noise on `noise_seed`."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * duration)) / fs
    if beat_times is None:
        rr = 60.0 / hr
        n = int((duration - 1.0) / rr) + 1
        beat_times = 0.5 + np.cumsum(np.r_[0.0, rng.normal(rr, rr_sd_ms / 1000.0, n - 1)]) if rr_sd_ms else 0.5 + rr * np.arange(n)
        beat_times = beat_times[beat_times < duration - 0.6]
    sig = np.zeros_like(t)
    for bt in beat_times:
        for off, w, a in _WAVES:
            sig += a * np.exp(-0.5 * ((t - bt - off) / w) ** 2)
    sig *= scale
    nrng = np.random.default_rng(seed + 7919 if noise_seed is None else noise_seed)
    sig = sig + nrng.normal(0, noise_mv, t.shape)
    rr_real = np.diff(beat_times)
    return sig, {"hr_bpm": 60.0 / float(np.mean(rr_real)), "rr_ms": float(np.mean(rr_real)) * 1000, "beat_times": beat_times,
                 "n_beats": len(beat_times), "fs": fs}


def synth_limb_leads(angle_deg, fs=250, duration=40.0, hr=70.0, seed=0, noise_mv=0.01, leads=("I", "aVF"), beat_times=None):
    """Leads whose QRS projects onto the frontal-plane axis `angle_deg` (I 0, II 60, III 120, aVF 90 degrees)."""
    ang = {"I": 0, "II": 60, "III": 120}
    out, truth = {}, None
    for k, name in enumerate(leads):
        # Einthoven/Goldberger: aVF = (II + III)/2 = (sqrt3/2) sin(theta) for a unit frontal vector
        sc = float(np.sqrt(3) / 2 * np.sin(np.deg2rad(angle_deg))) if name == "aVF" else float(np.cos(np.deg2rad(angle_deg - ang[name])))
        out[name], truth = synth_ecg(fs, duration, hr, seed, noise_mv, scale=sc, noise_seed=seed * 100 + 13 + k, beat_times=beat_times)
    return out, truth


def synth_eeg(fs=256, duration=60.0, n_ch=4, alpha_hz=10.0, alpha_uv=20.0, noise_uv=5.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * duration)) / fs
    data = np.stack([alpha_uv * np.sin(2 * math.pi * alpha_hz * t + rng.uniform(0, 6.28))
                     + rng.normal(0, noise_uv, t.shape) for _ in range(n_ch)])
    return data, {"alpha_hz": alpha_hz, "alpha_uv": alpha_uv, "fs": fs}


def noise(fs=250, duration=30.0, seed=0, n_ch=1, scale=1.0):
    return np.random.default_rng(seed).normal(0, scale, (n_ch, int(fs * duration)))


def _f8(v: float) -> str:
    s = f"{v:.6g}"
    if len(s) > 8:
        s = f"{v:.2e}"
    return s.ljust(8)[:8]


def write_edf(path, data, fs: int, labels, dim="mV", bdf=False, plus=False):
    data = np.atleast_2d(np.asarray(data, dtype=np.float64))
    ns, n = data.shape
    n_rec = math.ceil(n / fs)
    pad = n_rec * fs - n
    if pad:
        data = np.concatenate([data, np.repeat(data[:, -1:], pad, axis=1)], axis=1)
    dmin, dmax = (-8388608, 8388607) if bdf else (-32768, 32767)
    cols = {k: [] for k in ("label", "trans", "dim", "pmin", "pmax", "dmin", "dmax", "pre", "nsamp", "res")}
    digital = []
    for i in range(ns):
        lo, hi = float(data[i].min()), float(data[i].max())
        if hi == lo:
            hi = lo + 1.0
        span = hi - lo
        lo, hi = float(_f8(lo - 1e-3 * span)), float(_f8(hi + 1e-3 * span))
        gain = (hi - lo) / (dmax - dmin)
        digital.append(np.clip(np.round((data[i] - lo) / gain + dmin), dmin, dmax).astype(np.int32))
        cols["label"].append(labels[i].ljust(16)[:16]); cols["trans"].append(" " * 80)
        cols["dim"].append(dim.ljust(8)[:8]); cols["pmin"].append(_f8(lo)); cols["pmax"].append(_f8(hi))
        cols["dmin"].append(str(dmin).ljust(8)); cols["dmax"].append(str(dmax).ljust(8))
        cols["pre"].append(" " * 80); cols["nsamp"].append(str(fs).ljust(8)); cols["res"].append(" " * 32)
    head = (b"\xffBIOSEMI" if bdf else b"0       ")
    head += b" " * 160 + b"01.01.2600.00.00" + str(256 * (ns + 1)).ljust(8).encode()
    head += (("EDF+C" if plus else "").ljust(44)).encode() + str(n_rec).ljust(8).encode() + b"1       " + str(ns).ljust(4).encode()
    assert len(head) == 256, len(head)
    sig = b"".join("".join(cols[k]).encode() for k in ("label", "trans", "dim", "pmin", "pmax", "dmin", "dmax", "pre", "nsamp", "res"))
    body = bytearray()
    for r in range(n_rec):
        for i in range(ns):
            seg = digital[i][r * fs:(r + 1) * fs]
            if bdf:
                body += np.stack([seg & 255, (seg >> 8) & 255, (seg >> 16) & 255], axis=-1).astype(np.uint8).tobytes()
            else:
                body += seg.astype("<i2").tobytes()
    with open(path, "wb") as f:
        f.write(head + sig + bytes(body))


def write_csv(path, columns: dict[str, np.ndarray], delim=","):
    names = list(columns)
    n = len(next(iter(columns.values())))
    with open(path, "w") as f:
        f.write(delim.join(names) + "\n")
        for i in range(n):
            f.write(delim.join(f"{columns[k][i]:.6g}" for k in names) + "\n")


# ---------------------------------------------------------------------------------------------------
# Respiratory generators with analytic truth
# ---------------------------------------------------------------------------------------------------
def _forced_flow(s, pef_scale, tau_r, w, tau1, tau2, t_exp):
    s = np.maximum(s, 0.0)
    f = pef_scale * (1 - np.exp(-s / tau_r)) * (w * np.exp(-s / tau1) + (1 - w) * np.exp(-s / tau2))
    return np.where((s >= 0) & (s < t_exp), f, 0.0)


def synth_forced(fs=100, pef=8.0, tau_r=0.04, w=1.0, tau1=0.55, tau2=1.5, t_exp=12.0, t_on=1.5, n_blow=1, gap=4.0,
                 noise=0.02, offset=0.0, seed=0, insp=False, pif=5.0, sign=1, blow_scale=None, tail=3.0):
    """Expiratory-positive flow (L/s) with forced manoeuvres. Truth is computed on a 0.1 ms grid."""
    rng = np.random.default_rng(seed)
    fine = np.arange(0, t_exp, 1e-4)
    f0 = _forced_flow(fine, 1.0, tau_r, w, tau1, tau2, t_exp)
    scale0 = pef / f0.max()
    flow_f = scale0 * f0
    vol_f = np.cumsum(flow_f) * 1e-4
    fvc0 = float(vol_f[-1])
    truth_blows, events = [], []
    t_cursor = t_on
    for b in range(n_blow):
        k = 1.0 if blow_scale is None else blow_scale[b]
        v = vol_f * k
        fvc = fvc0 * k
        ipk = int(np.argmax(flow_f))                       # ATS back-extrapolation on the noiseless fine grid
        t0_ats = (ipk - v[ipk] / (pef * k) / 1e-4) * 1e-4
        i0 = int(round(t0_ats / 1e-4))
        fev1 = float(v[i0 + int(1.0 / 1e-4)] - v[i0])
        fev1_onset = float(v[int(1.0 / 1e-4)])
        i25, i75, i50 = (int(np.searchsorted(v, q * fvc)) for q in (0.25, 0.75, 0.5))
        truth_blows.append({"pef": pef * k, "fvc": fvc, "fev1": fev1, "fev1_onset": fev1_onset, "bev": float(v[i0]), "fev1_fvc": fev1 / fvc,
                            "fef25_75": 0.5 * fvc / ((i75 - i25) * 1e-4), "fef50": float(flow_f[i50] * k), "t_on": t_cursor,
                            "pif": pif if insp else None})
        events.append((t_cursor, k))
        t_cursor += t_exp + (0.3 + (fvc * np.pi / (2 * pif)) if insp else 0) + gap
    total = t_cursor + tail
    t = np.arange(int(total * fs)) / fs
    flow = np.zeros_like(t)
    for (t0, k), tb in zip(events, truth_blows):
        flow += k * scale0 * _forced_flow(t - t0, 1.0, tau_r, w, tau1, tau2, t_exp)
        if insp:
            ti = tb["fvc"] * np.pi / (2 * pif)
            s = t - (t0 + t_exp + 0.3)
            flow -= np.where((s >= 0) & (s < ti), pif * np.sin(np.pi * s / ti), 0.0)
    vol_true = np.cumsum(flow) / fs
    flow_n = flow + offset + rng.normal(0, noise, flow.shape)
    return sign * flow_n, t, truth_blows, sign * vol_true


def synth_tidal(fs=50, duration=90.0, rate=15.0, vt=0.5, insp_frac=0.4, cv_period=0.0, noise=0.01, seed=0, sign=1,
                resistance=None, compliance=None, peep=5.0, p_noise=0.05):
    """Ventilator-convention flow (inspiration positive) from half-sine phases; optional pressure
    P = V/C + R*flow + PEEP. Returns (flow, volume, pressure|None, t, truth)."""
    rng = np.random.default_rng(seed)
    n = int(duration * fs)
    flow = np.zeros(n)
    t0, periods, ti_l, te_l, vts = 0.3, [], [], [], []
    while True:
        T = 60.0 / rate * (1 + rng.normal(0, cv_period)) if cv_period else 60.0 / rate
        if t0 + T > duration - 0.1:
            break
        ti, te = insp_frac * T, (1 - insp_frac) * T
        for (ta, tb, sgn) in ((t0, t0 + ti, +1), (t0 + ti, t0 + T, -1)):
            i0, i1 = int(round(ta * fs)), int(round(tb * fs))
            m = np.arange(i1 - i0)
            half = np.sin(np.pi * (m + 0.5) / max(i1 - i0, 1))
            flow[i0:i1] += sgn * half * (vt * np.pi / (2 * (tb - ta)))
        periods.append(T); ti_l.append(ti); te_l.append(te); vts.append(vt)
        t0 += T
    vol = np.cumsum(flow) / fs
    t = np.arange(n) / fs
    pres = None
    if resistance is not None:
        pres = vol / compliance + resistance * flow + peep + rng.normal(0, p_noise, n)
    flow_n = flow + rng.normal(0, noise, n)
    mean = lambda a: float(np.mean(a)) if len(a) else float("nan")
    truth = {"rate": 60.0 / mean(periods) if periods else float("nan"), "vt": vt, "ti": mean(ti_l), "te": mean(te_l),
             "n_cycles": len(periods), "R": resistance, "C": compliance, "peep": peep}
    return sign * flow_n, sign * vol, pres, t, truth


# ---------------------------------------------------------------------------------------------------
# EEG generators with analytic truth
# ---------------------------------------------------------------------------------------------------
EEG_BANDS = {"delta": (1.0, 4.0), "theta": (4.0, 8.0), "alpha": (8.0, 13.0), "beta": (13.0, 30.0), "gamma": (30.0, 45.0)}


def synth_eeg_multi(fs=256, duration=120.0, sines=((2.5, 10.0), (10.0, 20.0), (20.0, 6.0)), noise_uv=5.0, n_ch=4, seed=0, gains=None):
    """Sinusoids (freq, amplitude uV) plus white noise. Truth band power = A^2/2 per sinusoid + sigma^2 * bw/(fs/2)."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * duration)) / fs
    g = np.ones(n_ch) if gains is None else np.asarray(gains, float)
    data = np.empty((n_ch, len(t)))
    for c in range(n_ch):
        x = rng.normal(0, noise_uv, len(t))
        for f0, a in sines:
            x += g[c] * a * np.sin(2 * np.pi * f0 * t + rng.uniform(0, 2 * np.pi))
        data[c] = x
    ab = {b: float(np.mean([sum((g[c] * a) ** 2 / 2 for f0, a in sines if lo <= f0 < hi) + noise_uv ** 2 * (hi - lo) / (fs / 2)
                            for c in range(n_ch)])) for b, (lo, hi) in EEG_BANDS.items()}
    per_ch = [{b: sum((g[c] * a) ** 2 / 2 for f0, a in sines if lo <= f0 < hi) + noise_uv ** 2 * (hi - lo) / (fs / 2) for b, (lo, hi) in EEG_BANDS.items()}
              for c in range(n_ch)]
    rel = {b: float(np.mean([pc[b] / sum(pc.values()) for pc in per_ch])) for b in EEG_BANDS}
    return data, {"abs": ab, "rel": rel, "fs": fs, "sines": sines}


def synth_eeg_1f(fs=256, duration=120.0, exponent=1.5, rms_uv=20.0, n_ch=1, seed=0):
    """Gaussian noise with PSD proportional to f^-exponent (exact in the Fourier domain)."""
    rng = np.random.default_rng(seed)
    n = int(fs * duration)
    f = np.fft.rfftfreq(n, 1 / fs)
    out = np.empty((n_ch, n))
    for c in range(n_ch):
        X = np.fft.rfft(rng.normal(0, 1, n))
        amp = np.zeros_like(f)
        amp[1:] = f[1:] ** (-exponent / 2.0)
        x = np.fft.irfft(X * amp, n)
        out[c] = x / np.std(x) * rms_uv
    return out, {"exponent": exponent}


def synth_bursts(fs=256, duration=120.0, onsets=(15.0, 40.0, 70.0, 95.0), dur=1.0, f0=10.0, amp=25.0, noise_uv=5.0, n_ch=3, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(fs * duration)) / fs
    data = rng.normal(0, noise_uv, (n_ch, len(t)))
    env = np.zeros_like(t)
    for o in onsets:
        m = (t >= o) & (t < o + dur)
        k = int(m.sum())
        ramp = np.minimum(1.0, np.minimum(np.arange(k), np.arange(k)[::-1]) / (0.1 * fs))   # 0.1 s linear taper
        env[m] = ramp
    for c in range(n_ch):
        data[c] += amp * env * np.sin(2 * np.pi * f0 * t + rng.uniform(0, 6.28))
    return data, {"onsets": list(onsets), "dur": dur, "f0": f0}


def synth_coherent(fs=256, duration=120.0, n_ch=2, src_rms=8.0, noise_rms=5.0, band=(6.0, 15.0), seed=0, lag_s=0.0):
    """Shared band-limited source (brick-wall in the Fourier domain) + independent white noise per channel.
    Truth magnitude-squared coherence inside the band interior = (S/(S+N))^2, S = src var/bandwidth, N = noise var/(fs/2)."""
    rng = np.random.default_rng(seed)
    n = int(fs * duration)
    f = np.fft.rfftfreq(n, 1 / fs)
    X = np.fft.rfft(rng.normal(0, 1, n))
    X[(f < band[0]) | (f > band[1])] = 0
    s = np.fft.irfft(X, n)
    s = s / np.std(s) * src_rms
    data = np.empty((n_ch, n))
    for c in range(n_ch):
        shift = int(round(lag_s * fs * c))
        data[c] = np.roll(s, shift) + rng.normal(0, noise_rms, n)
    S = src_rms ** 2 / (band[1] - band[0])
    N = noise_rms ** 2 / (fs / 2)
    return data, {"coh": (S / (S + N)) ** 2, "band": band}
