"""CardioMind analysis: signal characteristics, rhythm timing, delineation, axis, inverse-problem limits."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .. import __version__
from ..core.provenance import Ledger
from ..core.quality import fill_nan, flatline_fraction, line_noise
from ..core.schema import (EvidenceStatus as S, Finding, FileProbe, Identifiability as I, Interval, Parameter)
from ..core.uncertainty import (block_bootstrap, circular_interval, circular_mean_deg, percentile_interval, wrap_deg)
from ..probe.modality import norm_label
from ..probe.readers.types import Channel
from .delineate import delineate
from .detect import (bandpass, beat_stats, detect_r_peaks, extract_beats, merge_detections, notch, refine_peaks)
from .findings import build_findings

UNIT_TO_MV = {"mv": 1.0, "uv": 1e-3, "µv": 1e-3, "μv": 1e-3, "v": 1e3}
ASSUME_DETECT = ["R peaks are detected once per beat with no missed or spurious detections",
                 "signal filtered 0.5-40 Hz (zero-phase) for timing and morphology"]
ASSUME_DELIN = ASSUME_DETECT + ["beats share one repeating morphology, so the median beat is representative",
                                "boundaries follow the stated threshold definitions (QRS: slope; P/T: 15% of peak)"]
# PROVISIONAL gates, to be calibrated on annotated recordings: beat consistency, minimum beats, plausible rate,
# and QRS-like peakedness of the median beat (rejects sinusoidal / square-wave / other periodic non-cardiac signals).
MIN_CORR, MIN_BEATS, HR_RANGE, MIN_CREST = 0.6, 3, (20.0, 250.0), 2.5


@dataclass
class CardioOutput:
    parameters: list[Parameter] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def _interval(lo, hi, pt, floor=0.0, method="bootstrap") -> Interval:
    lo, hi = min(lo, pt) - floor, max(hi, pt) + floor
    return Interval(low=float(lo), high=float(hi), method=method)


def _est(id, name, value, unit, interval, prov, unknown_when, limits=(), ident=I.IDENTIFIABLE, flags=()):
    return Parameter(id=f"cardio.{id}", name=name, value=value, unit=unit, status=S.ESTIMATED, interval=interval,
                     identifiability=ident, evidence=[prov], unknown_when=list(unknown_when),
                     limitations=list(limits), quality_flags=list(flags))


def _meas(id, name, value, unit, prov, unknown_when, limits=(), flags=()):
    return Parameter(id=f"cardio.{id}", name=name, value=value, unit=unit, status=S.MEASURED,
                     identifiability=I.IDENTIFIABLE, evidence=[prov], unknown_when=list(unknown_when),
                     limitations=list(limits), quality_flags=list(flags))


def _unk(id, name, unit, why, unknown_when, ident=I.UNIDENTIFIABLE):
    return Parameter(id=f"cardio.{id}", name=name, value=None, unit=unit, status=S.UNKNOWN, identifiability=ident,
                     unknown_when=list(unknown_when), limitations=[f"Unknown in this recording: {why}"])


def _axis_from(areas: dict[str, float]) -> float | None:
    """Frontal-plane axis from net QRS areas via Einthoven/Goldberger relations.

    With heart vector (x, y): I = x, II = x/2 + (sqrt3/2) y, III = -x/2 + (sqrt3/2) y,
    aVF = (II + III)/2 = (sqrt3/2) y. So y = (2/sqrt3) aVF; axis = atan2(y, x), I at 0 deg, aVF at +90 deg.
    """
    a, k = areas, 2.0 / np.sqrt(3.0)
    if "i" in a and "avf" in a:
        x, y = a["i"], k * a["avf"]
    elif "i" in a and "ii" in a:
        x, y = a["i"], k * (a["ii"] - a["i"] / 2)
    elif "i" in a and "iii" in a:
        x, y = a["i"], k * (a["i"] + 2 * a["iii"]) / 2
    elif "ii" in a and "iii" in a:
        x, y = a["ii"] - a["iii"], (a["ii"] + a["iii"]) / np.sqrt(3.0)
    else:
        return None
    if abs(x) < 1e-12 and abs(y) < 1e-12:
        return None
    return float(np.rad2deg(np.arctan2(y, x)))


def _bootstrap_axis(tmpls_by_beat: dict[str, np.ndarray], on: int, off: int, fs: float, rng, n_boot):
    """tmpls_by_beat[lead] is (n_beats, L). Returns (axis, lo, hi) from beat-resampled median templates."""
    n = len(next(iter(tmpls_by_beat.values())))

    def areas(idx):
        return {k: float(np.sum(np.median(v[idx], axis=0)[on:off + 1]) / fs) for k, v in tmpls_by_beat.items()}

    pt = _axis_from(areas(np.arange(n)))
    if pt is None:
        return None
    reps = [a for a in (_axis_from(areas(rng.integers(0, n, n))) for _ in range(n_boot)) if a is not None]
    lo, hi = circular_interval(reps, pt)
    return pt, min(lo, pt) - 1.0, max(hi, pt) + 1.0


def analyze_cardio(channels: list[Channel], probe: FileProbe, seed: int = 0, n_boot: int = 200) -> CardioOutput:
    rng = np.random.default_rng(seed)
    led = Ledger(__version__)
    out = CardioOutput()
    P = out.parameters
    caps = {c.capability: c for c in probe.sufficiency}
    unit0 = channels[0].unit
    labels = [c.label for c in channels]
    fs = channels[0].fs
    dur = probe.summary.duration_s if probe.summary else None

    # ---- signal characteristics (directly present in the recording) ------------------------------
    src = led.add("file_header_readout", inputs=labels)
    P.append(_meas("n_leads", "Number of ECG leads", float(len(channels)), None, src, ["file contains no channels"]))
    P.append(_meas("sampling_rate", "Sampling frequency", float(fs), "Hz", src, ["no time axis or declared rate in the file"]))
    P.append(_meas("duration", "Recording duration", float(dur), "s", src, ["sampling rate unknown"]))
    finite = [c.data[np.isfinite(c.data)] for c in channels]
    P.append(_meas("voltage_range", "Voltage range (min, max over leads)",
                   [float(min(f.min() for f in finite)), float(max(f.max() for f in finite))], unit0, src,
                   ["no finite samples"], limits=[] if unit0 else ["file declares no unit; values are in native units"]))
    clean, bp, miss = [], [], []
    qflags, ln_best, ln_note = [], 0.0, None
    for c in channels:
        x, m = fill_nan(c.data)
        r, f0 = line_noise(x, fs)
        if r > 10:
            x = notch(x, fs, f0)
            ln_best, ln_note = max(ln_best, r), f0
        clean.append(x); miss.append(m)
        bp.append(bandpass(x, fs, 0.5, 40.0))
    P.append(_meas("missing_sample_fraction", "Missing or non-finite sample fraction", float(np.mean(miss)), None,
                   led.add("nan_scan", inputs=labels), ["file unreadable"]))
    flat = max(flatline_fraction(c.data[np.isfinite(c.data)], fs) for c in channels)
    if ln_note:
        qflags.append(f"mains_interference_{int(ln_note)}hz_notched")
        out.limitations.append(f"{int(ln_note)} Hz mains interference was detected and removed with a zero-phase notch filter; "
                               "waveform amplitude near that frequency is attenuated.")
    if flat > 0.05:
        qflags.append("flatline_segments")
        out.limitations.append(f"{flat:.0%} of the recording is flat-lined (electrode or device dropout).")
    if np.mean(miss) > 0:
        qflags.append("missing_samples")

    # ---- multi-lead R-peak consensus, then primary lead by beat consistency ---------------------------
    dets = {}
    for k, z in enumerate(clean):
        pk = detect_r_peaks(z, fs)
        if len(pk) >= MIN_BEATS:
            b0 = extract_beats(bp[k], pk, fs, float(np.median(np.diff(pk))) / fs)
            if b0:
                dets[k] = (pk, beat_stats(b0.beats)["corr_median"])
    if not dets:
        return _uninformative(out, led, probe, labels, qflags, fs, reason="fewer than 3 usable beats could be detected")
    good = {k: v for k, v in dets.items() if v[1] >= MIN_CORR}
    pool = good or {max(dets, key=lambda k: dets[k][1]): dets[max(dets, key=lambda k: dets[k][1])]}
    cons = merge_detections(list(pool.values()), fs)
    best = None
    for k in range(len(clean)):
        pk_k = refine_peaks(bp[k], cons, fs)
        if len(pk_k) < MIN_BEATS:
            continue
        b0 = extract_beats(bp[k], pk_k, fs, float(np.median(np.diff(pk_k))) / fs)
        if b0 is None:
            continue
        s0 = beat_stats(b0.beats)
        if best is None or s0["corr_median"] > best[3]["corr_median"]:
            best = (k, pk_k, b0, s0)
    if best is None:
        return _uninformative(out, led, probe, labels, qflags, fs, reason="fewer than 3 usable beats could be detected")
    kp, peaks, bs, st = best
    rr = np.diff(peaks) / fs
    hr = 60.0 / float(np.mean(rr))
    informative = (st["corr_median"] >= MIN_CORR and HR_RANGE[0] <= hr <= HR_RANGE[1] and len(peaks) >= MIN_BEATS
                   and st["crest"] >= MIN_CREST)
    if not informative:
        why = []
        if st["corr_median"] < MIN_CORR:
            why.append(f"median beat correlation {st['corr_median']:.2f} is below {MIN_CORR}")
        if st["crest"] < MIN_CREST:
            why.append(f"the repeating pattern is not QRS-like (crest factor {st['crest']:.1f} < {MIN_CREST}), as in a sinusoidal or other periodic non-cardiac signal")
        if not HR_RANGE[0] <= hr <= HR_RANGE[1]:
            why.append(f"implausible rate {hr:.0f} bpm")
        return _uninformative(out, led, probe, labels, qflags, fs, st=st, n_peaks=len(peaks), hr=hr,
                              reason="no repeatable cardiac waveform: " + "; ".join(why))

    p_det = led.add("r_peak_energy_detector", inputs=[labels[kp]], n_observations=len(peaks), assumptions=ASSUME_DETECT)
    rr_ms = rr * 1000.0
    rel = float(np.clip(0.5 * st["corr_median"] + 0.5 * np.clip(st["snr_db"] / 15.0, 0, 1), 0, 1) * (1 - np.mean(miss)))
    out.limitations.append("R peaks are the union of detections from leads that show a repeating waveform, re-aligned on the most consistent lead; a lead-specific noise burst can add a spurious beat.")
    rr_flags = list(qflags)
    if np.any(rr > 1.8 * np.median(rr)) or np.any(rr < 0.5 * np.median(rr)):
        rr_flags.append("rr_outliers_possible_missed_or_extra_beats")
    if st["corr_median"] < 0.8:
        rr_flags.append("low_beat_consistency_detection_errors_possible")
        out.limitations.append(f"Beat consistency is modest (median correlation {st['corr_median']:.2f}); missed or spurious beat detections "
                               "are possible and are not covered by the stated intervals.")

    # heart rate and RR distribution
    n = len(rr_ms)
    floor_rr = 1000.0 / fs / max(n, 1)  # endpoint localisation error of the mean RR (ms)
    boots = block_bootstrap(rr_ms, np.mean, rng, 400)
    hr_boot = 60000.0 / boots
    lo, hi = percentile_interval(hr_boot)
    floor_hr = 60000.0 / np.mean(rr_ms) ** 2 * floor_rr
    P.append(_est("hr_mean", "Mean heart rate", hr, "bpm", _interval(lo, hi, hr, floor_hr), p_det,
                  ["fewer than 3 detectable beats", "no repeatable cardiac waveform"],
                  ["Interval covers beat-to-beat variability (block bootstrap) and R-peak localisation resolution; it cannot cover missed or extra detections."], flags=rr_flags))
    lo, hi = percentile_interval(block_bootstrap(rr_ms, np.mean, rng, 400))
    P.append(_est("rr_mean", "Mean RR interval", float(np.mean(rr_ms)), "ms", _interval(lo, hi, float(np.mean(rr_ms)), floor_rr), p_det,
                  ["fewer than 3 detectable beats"], flags=rr_flags))
    pcts = [float(v) for v in np.percentile(rr_ms, [5, 25, 50, 75, 95])]
    P.append(_est("rr_percentiles_ms", "RR interval distribution (5, 25, 50, 75, 95th percentile)", pcts, "ms", None, p_det,
                  ["fewer than 3 detectable beats"], ["Descriptive distribution; no interval is attached."], flags=rr_flags + ["no_interval_justified"]))
    P.append(_est("n_beats", "Detected beats", float(len(peaks)), "count", None, p_det, ["no repeatable cardiac waveform"],
                  flags=["no_interval_justified"]))
    # variability
    if caps["short_term_variability"].supported and n >= 20:
        pv = led.add("time_domain_hrv", inputs=[labels[kp]], n_observations=n, assumptions=ASSUME_DETECT + ["all intervals included; no ectopic exclusion"])
        sd, rm = float(np.std(rr_ms, ddof=1)), float(np.sqrt(np.mean(np.diff(rr_ms) ** 2)))
        for pid, nm, val, fn in [("rr_sdnn", "SDNN", sd, lambda v: np.std(v, ddof=1)),
                                 ("rr_rmssd", "RMSSD", rm, lambda v: np.sqrt(np.mean(np.diff(v) ** 2)))]:
            lo, hi = percentile_interval(block_bootstrap(rr_ms, fn, rng, 400))
            P.append(_est(pid, nm, val, "ms", _interval(lo, hi, val), pv, ["recording shorter than 60 s", "fewer than 20 RR intervals"],
                          ["Short-term, single-recording estimate; not comparable to 24-hour norms."], flags=rr_flags))
    else:
        why = caps["short_term_variability"].reason or "fewer than 20 RR intervals"
        for pid, nm in [("rr_sdnn", "SDNN"), ("rr_rmssd", "RMSSD")]:
            P.append(_unk(pid, nm, "ms", why, ["recording shorter than 60 s", "fewer than 20 RR intervals"], I.WEAKLY_CONSTRAINED))
    P.append(_est("beat_morphology_similarity", "Median beat-to-template correlation", st["corr_median"], None, None,
                  led.add("template_correlation", inputs=[labels[kp]], n_observations=len(bs.peaks), assumptions=ASSUME_DETECT),
                  ["fewer than 3 beats"], ["Descriptive quality statistic."], flags=["no_interval_justified"]))

    # ---- delineation on the median beat -----------------------------------------------------------
    tmpl, noise_t, r_i = st["template"], st["noise_sd_template"], bs.r_i
    fid = delineate(tmpl, fs, r_i, noise_t)
    rr_beat = np.append(rr, rr[-1])
    idx_of = {int(p): i for i, p in enumerate(peaks)}
    rr_assoc = np.array([rr_beat[idx_of[int(p)]] for p in bs.peaks])
    reps = []
    for _ in range(n_boot):
        ix = rng.integers(0, len(bs.beats), len(bs.beats))
        f = delineate(np.median(bs.beats[ix], axis=0), fs, r_i, noise_t)
        f["rr_s"] = float(np.median(rr_assoc[ix]))
        reps.append(f)
    qrs_on = fid["qrs_on"]
    ok_fid = {k: sum(r[k] is not None for r in reps) / len(reps) >= 0.9 and fid[k] is not None for k in fid}
    floor_ms = 1000.0 / fs
    pd = led.add("template_delineation", inputs=[labels[kp]], n_observations=len(bs.beats), assumptions=ASSUME_DELIN)

    def derived(id, name, pt, fn, needs, why_unknown, uw, limits=()):
        if not all(ok_fid[k] for k in needs) or pt is None:
            P.append(_unk(id, name, "ms", why_unknown, uw, I.WEAKLY_CONSTRAINED)); return
        vals = [fn(r) for r in reps if all(r[k] is not None for k in needs)]
        lo, hi = percentile_interval(vals)
        P.append(_est(id, name, float(pt), "ms", _interval(lo, hi, pt, floor_ms), pd, uw, limits, flags=qflags))

    UW_QRS = ["no repeatable QRS complex", "QRS boundaries not found within +-150 ms of R"]
    derived("qrs_onset_rel_r", "QRS onset relative to R peak", None if qrs_on is None else qrs_on * 1000, lambda r: r["qrs_on"] * 1000,
            ["qrs_on"], "QRS onset not found", UW_QRS)
    derived("qrs_offset_rel_r", "QRS offset relative to R peak", None if fid["qrs_off"] is None else fid["qrs_off"] * 1000, lambda r: r["qrs_off"] * 1000,
            ["qrs_off"], "QRS offset not found", UW_QRS)
    derived("qrs_duration", "QRS duration", None if qrs_on is None else (fid["qrs_off"] - qrs_on) * 1000,
            lambda r: (r["qrs_off"] - r["qrs_on"]) * 1000, ["qrs_on", "qrs_off"], "QRS boundaries not found", UW_QRS,
            ["Depends on the slope-threshold boundary definition and the 0.5-40 Hz filter; not interchangeable with manual or other-algorithm measurements."])
    UW_P = ["P-wave amplitude below 3x template noise", "recording too fast or short to expose a PR segment"]
    derived("p_onset_rel_r", "P-wave onset relative to R peak", None if fid["p_on"] is None else fid["p_on"] * 1000,
            lambda r: r["p_on"] * 1000, ["p_on"], "P wave not distinguishable from noise", UW_P)
    derived("pr_interval", "PR interval", None if fid["p_on"] is None or qrs_on is None else (qrs_on - fid["p_on"]) * 1000,
            lambda r: (r["qrs_on"] - r["p_on"]) * 1000, ["p_on", "qrs_on"], "P wave not distinguishable from noise", UW_P)
    UW_T = ["T-wave amplitude below 3x template noise", "T wave does not return to baseline inside the beat window",
            "sampling rate below 250 Hz", "recording shorter than 10 s"]
    t_ok = caps["qt_interval"].supported
    if t_ok:
        derived("t_end_rel_r", "T-wave end relative to R peak", None if fid["t_end"] is None else fid["t_end"] * 1000,
                lambda r: r["t_end"] * 1000, ["t_end"], "T-wave end not reliably found", UW_T)
    else:
        P.append(_unk("t_end_rel_r", "T-wave end relative to R peak", "ms", caps["qt_interval"].reason or "", UW_T, I.WEAKLY_CONSTRAINED))
    qt_pt = None if (fid["t_end"] is None or qrs_on is None or not t_ok) else (fid["t_end"] - qrs_on) * 1000
    if t_ok:
        derived("qt_interval", "QT interval", qt_pt, lambda r: (r["t_end"] - r["qrs_on"]) * 1000, ["t_end", "qrs_on"],
                "T-wave end not reliably found", UW_T)
        rr_med = float(np.median(rr))
        for pid, nm, fn in [("qtc_bazett", "QTc (Bazett)", lambda qt, r: qt / np.sqrt(r)),
                            ("qtc_fridericia", "QTc (Fridericia)", lambda qt, r: qt / np.cbrt(r))]:
            derived(pid, nm, None if qt_pt is None else fn(qt_pt, rr_med),
                    (lambda f: (lambda r: f((r["t_end"] - r["qrs_on"]) * 1000, r["rr_s"])))(fn), ["t_end", "qrs_on"],
                    "QT not available", UW_T + ["heart rate outside the range where the correction is valid"],
                    ["Rate correction is empirical and over/under-corrects at extreme rates; uses the recording's median RR, not beat-matched RR."])
    else:
        for pid, nm in [("qt_interval", "QT interval"), ("qtc_bazett", "QTc (Bazett)"), ("qtc_fridericia", "QTc (Fridericia)")]:
            P.append(_unk(pid, nm, "ms", caps["qt_interval"].reason or "", UW_T, I.WEAKLY_CONSTRAINED))
    # amplitudes: coupled to source strength x lead gain x torso attenuation
    if fid["r_amp"] is not None:
        scale = UNIT_TO_MV.get((unit0 or "").lower())
        vals = [r["r_amp"] for r in reps if r["r_amp"] is not None]
        lo, hi = percentile_interval(vals)
        P.append(_est("r_wave_amplitude", "R-wave amplitude (lead-dependent)", fid["r_amp"], unit0, _interval(lo, hi, fid["r_amp"]),
                      pd, ["QRS not found"], ["Product of source strength, electrode placement, lead gain and torso attenuation; the factors are not separately identifiable.",
                                              "Measured on the 0.5-40 Hz filtered beat."] + ([] if unit0 else ["File declares no unit."]),
                      ident=I.COUPLED, flags=qflags))
    else:
        P.append(_unk("r_wave_amplitude", "R-wave amplitude (lead-dependent)", unit0, "QRS not found", ["QRS not found"], I.COUPLED))

    # ---- frontal-plane axis ------------------------------------------------------------------------
    names = {norm_label(l): k for k, l in enumerate(labels)}
    limb = {n: k for n, k in names.items() if n in {"i", "ii", "iii", "avf"} and channels[k].fs == fs}
    axis_ok = ok_fid["qrs_on"] and ok_fid["qrs_off"] and (
        {"i", "avf"} <= set(limb) or {"i", "ii"} <= set(limb) or {"i", "iii"} <= set(limb) or {"ii", "iii"} <= set(limb))
    halves = None
    if axis_ok:
        on_i, off_i = r_i + int(round(fid["qrs_on"] * fs)), r_i + int(round(fid["qrs_off"] * fs))
        per = {}
        for nme, k in limb.items():
            per[nme] = np.stack([bp[k][p - bs.pre_n: p + bs.post_n + 1] for p in bs.peaks])
        res = _bootstrap_axis(per, on_i, off_i, fs, rng, n_boot)
        if res is None:
            axis_ok = False
        else:
            pt, lo, hi = res
            pa = led.add("qrs_net_area_axis", inputs=[labels[k] for k in limb.values()], n_observations=len(bs.peaks),
                         assumptions=["standard limb-lead placement and equal lead gains (Einthoven/Goldberger relations, aVF gain sqrt(3)/2)",
                                      "frontal-plane projection of the mean QRS vector; I at 0 deg, aVF at +90 deg"])
            P.append(_est("frontal_axis", "Frontal-plane QRS axis", float(wrap_deg(pt)), "deg", Interval(low=float(lo), high=float(hi), method="bootstrap"), pa,
                          ["fewer than two usable limb leads", "QRS boundaries not found", "non-standard electrode placement"],
                          ["Frontal-plane projection only; depends on lead gains and placement, which cannot be verified from the file."],
                          ident=I.WEAKLY_CONSTRAINED, flags=qflags))
            m = len(bs.peaks) // 2
            if m >= 10:
                h = []
                for sl in (slice(0, m), slice(m, None)):
                    r2 = _bootstrap_axis({k: v[sl] for k, v in per.items()}, on_i, off_i, fs, rng, max(60, n_boot // 2))
                    h.append(r2)
                if all(h):
                    halves = (h[0], h[1], led.add("qrs_axis_by_half", inputs=[labels[k] for k in limb.values()], n_observations=m,
                                                  assumptions=["same assumptions as the whole-recording axis"]))
    if not axis_ok:
        P.append(_unk("frontal_axis", "Frontal-plane QRS axis", "deg",
                      "needs two limb leads (I with aVF, II or III, or II with III) and a delineable QRS; "
                      f"present limb leads: {sorted(limb) or 'none'}", ["fewer than two usable limb leads", "QRS boundaries not found"], I.WEAKLY_CONSTRAINED))

    # ---- inverse-problem parameters that cannot be recovered ---------------------------------------
    UNI = ["always unknown from surface ECG alone"]
    P.append(_unk("source_dipole_3d", "Three-dimensional cardiac source position and moment", None,
                  "a surface ECG with this few leads and no torso model does not determine a unique source", UNI))
    P.append(_unk("torso_conductivity", "Torso conductivity distribution", None, "no anatomical or impedance information in the file", UNI))
    P.append(_unk("activation_sequence", "Internal activation sequence", None, "internal propagation is not observable without a source model", UNI))

    out.findings = build_findings(
        led=led, rng=rng, labels=labels, kp=kp, peaks=peaks, rr=rr, bs=bs, st=st, reliability=rel, duration=float(dur),
        halves=halves, p_det=p_det, params=P)
    out.limitations += [
        "Findings describe signal properties; none is a clinical diagnosis.",
        "Interval and boundary definitions are algorithm-specific and are not validated against clinician annotation in this version.",
    ]
    return out


def _uninformative(out, led, probe, labels, qflags, fs, st=None, n_peaks=0, hr=None, reason=""):
    """Gate: the recording shows no repeatable cardiac waveform, so every derived parameter is Unknown."""
    P = out.parameters
    UW = ["no repeatable cardiac waveform", "fewer than 3 detectable beats"]
    for pid, nm, unit in [("hr_mean", "Mean heart rate", "bpm"), ("rr_mean", "Mean RR interval", "ms"),
                          ("rr_percentiles_ms", "RR interval distribution", "ms"), ("n_beats", "Detected beats", "count"),
                          ("rr_sdnn", "SDNN", "ms"), ("rr_rmssd", "RMSSD", "ms"), ("qrs_onset_rel_r", "QRS onset relative to R peak", "ms"),
                          ("qrs_offset_rel_r", "QRS offset relative to R peak", "ms"), ("qrs_duration", "QRS duration", "ms"),
                          ("p_onset_rel_r", "P-wave onset relative to R peak", "ms"), ("pr_interval", "PR interval", "ms"),
                          ("t_end_rel_r", "T-wave end relative to R peak", "ms"), ("qt_interval", "QT interval", "ms"),
                          ("qtc_bazett", "QTc (Bazett)", "ms"), ("qtc_fridericia", "QTc (Fridericia)", "ms"),
                          ("r_wave_amplitude", "R-wave amplitude (lead-dependent)", None), ("frontal_axis", "Frontal-plane QRS axis", "deg")]:
        P.append(_unk(pid, nm, unit, reason, UW, I.WEAKLY_CONSTRAINED))
    UNI = ["always unknown from surface ECG alone"]
    P.append(_unk("source_dipole_3d", "Three-dimensional cardiac source position and moment", None, "not determined", UNI))
    P.append(_unk("torso_conductivity", "Torso conductivity distribution", None, "no anatomical information in the file", UNI))
    P.append(_unk("activation_sequence", "Internal activation sequence", None, "internal propagation is not observable", UNI))
    if st is not None:
        P.append(_est("beat_morphology_similarity", "Median beat-to-template correlation", st["corr_median"], None, None,
                      led.add("template_correlation", inputs=labels, n_observations=n_peaks,
                              assumptions=["candidate detections are aligned on their largest deflection"]),
                      ["fewer than 3 candidate beats"], ["Candidate detections only; low values mean they do not form a repeating waveform."],
                      flags=["no_interval_justified"] + qflags))
        from .findings import uninformative_finding
        out.findings = [uninformative_finding(led, labels, st, n_peaks, reason)]
    out.limitations += [reason[0].upper() + reason[1:] + ".", "No physiological parameter is reported as estimated; they are Unknown."]
    return out
