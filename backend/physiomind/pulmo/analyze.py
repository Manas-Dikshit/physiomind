"""PulmoMind analysis: forced spirometry, tidal breathing, and (when pressure is present) single-compartment mechanics."""
from __future__ import annotations

import numpy as np

from .. import __version__
from ..core.params import AnalysisOutput, ParamFactory, interval
from ..core.provenance import Ledger
from ..core.schema import FileProbe, Identifiability as I, Interval
from ..core.uncertainty import block_bootstrap, percentile_interval
from ..probe.readers.types import Channel
from .findings import forced_findings, tidal_findings, uninformative
from .forced import analyze_forced, find_pif
from .mechanics import COUPLING_MAX, R2_MIN, fit_mechanics
from .signals import breathlike, cumtrapz, expiratory_sign, flow_noise_sd, prepare, quiet_window
from .tidal import analyze_tidal

ASSUME_F = ["the largest-magnitude flow excursion is expiratory (forced manoeuvre convention)",
            "FVC is the total volume exhaled from flow onset to the end of the 1 s plateau window",
            "FEV1 is timed from back-extrapolated time zero (tangent at peak flow)",
            "the interval is the range over time-zero and end-of-test definitions plus zero-flow-offset and tail-truncation allowances; it is not a statistical confidence interval"]
UW_F = ["no forced expiration (rapid rise to peak flow) in the recording", "flow or volume unit undeclared",
        "expiration shorter than 1 s after time zero", "polarity of flow ambiguous"]


def _u(prep, native):  # unit string only when the file's units were understood
    return native if prep.calibrated else None


def analyze_pulmo(channels: list[Channel], probe: FileProbe, seed: int = 0, n_boot: int = 0) -> AnalysisOutput:
    rng = np.random.default_rng(seed)
    led = Ledger(__version__)
    pf = ParamFactory("pulmo")
    out = AnalysisOutput()
    P = out.parameters
    caps = {c.capability: c for c in probe.sufficiency}
    prep = prepare(channels)
    fs, dur = prep.fs, float(probe.summary.duration_s)
    labels = list(prep.labels.values())
    qflags = list(prep.flags) + (["missing_samples"] if prep.missing_fraction > 0 else [])

    src = led.add("file_header_readout", inputs=labels)
    P.append(pf.meas("n_channels", "Number of respiratory channels", float(len(channels)), None, src, ["file contains no channels"]))
    P.append(pf.meas("sampling_rate", "Sampling frequency", float(fs), "Hz", src, ["no time axis or declared rate in the file"]))
    P.append(pf.meas("duration", "Recording duration", dur, "s", src, ["sampling rate unknown"]))
    P.append(pf.meas("missing_sample_fraction", "Missing or non-finite sample fraction", prep.missing_fraction, None,
                     led.add("nan_scan", inputs=labels), ["file unreadable"]))
    for note in prep.notes:
        out.limitations.append(note[0].upper() + note[1:] + ".")
    if "flow_unit_undeclared" in prep.flags:
        out.limitations.append("The file does not declare a recognisable flow or volume unit; values are in native units and no absolute threshold was applied.")

    ok, bmet = breathlike(prep.flow, fs)
    if not ok:
        return _uninformative(out, led, pf, caps, labels, f"flow is not band-limited like breathing (only {bmet.get('low_band_fraction', 0):.0%} of power below {bmet.get('cutoff_hz', 0):.0f} Hz)", prep)

    # ---- polarity, baseline, volume ------------------------------------------------------------------------
    s_exp, ambiguous = expiratory_sign(prep.flow, fs)
    f_e = s_exp * prep.flow
    quiet = quiet_window(f_e, fs)
    off = quiet[0] if quiet else 0.0
    f_e = f_e - off
    vol_used = False
    V = cumtrapz(f_e, fs)
    if prep.vol is not None and prep.vol_src == "channel":
        dv = np.gradient(prep.vol) * fs
        c = float(np.corrcoef(dv, prep.flow)[0, 1]) if np.std(dv) > 0 and np.std(prep.flow) > 0 else 0.0
        if abs(c) >= 0.8:
            V = s_exp * np.sign(c) * prep.vol
            vol_used = True
        else:
            qflags.append("volume_flow_inconsistent")
            out.limitations.append(f"The volume channel does not match the integral of the flow channel (correlation {c:.2f}); volume was integrated from flow instead.")
    flow_is_measured = prep.flow_src == "channel"
    ms = analyze_forced(f_e, V, fs, prep.calibrated, quiet) if not ambiguous else []

    # ---- forced manoeuvre parameters -----------------------------------------------------------------------
    best = max(ms, key=lambda m: m.fvc + (m.fev1 or 0.0)) if ms else None
    if best is not None:
        _forced_params(P, pf, led, prep, ms, best, quiet, vol_used, flow_is_measured, f_e, fs, labels, qflags, out)
        qsd = quiet[1] if quiet else 0.0
        rel = float(np.clip(1 - 10 * qsd / max(best.pef, 1e-9), 0, 1)) * (1.0 if best.plateau else 0.7) * (1.0 if quiet else 0.8) * (1 - prep.missing_fraction)
        out.findings += forced_findings(led, ms, best, rel, labels)
    else:
        why = "flow polarity ambiguous (inspiratory and expiratory peaks are similar)" if ambiguous else \
            "no forced expiration found (flow does not rise quickly to a clear peak)"
        for pid, nm, unit in [("fvc", "Forced vital capacity (FVC)", "L"), ("fev1", "Forced expiratory volume in 1 s (FEV1)", "L"),
                              ("fev1_fvc", "FEV1/FVC ratio", None), ("pef", "Peak expiratory flow", "L/s"),
                              ("pif", "Peak inspiratory flow", "L/s"), ("fef25_75", "Mean forced expiratory flow, 25-75% of FVC", "L/s"),
                              ("fef50", "Forced expiratory flow at 50% of FVC", "L/s"), ("forced_expiratory_time", "Forced expiratory time", "s"),
                              ("flow_volume_concavity", "Flow-volume expiratory-limb concavity index", None),
                              ("fef50_over_pef", "Mid-volume flow relative to peak flow", None), ("pef_pif_ratio", "Peak expiratory / peak inspiratory flow", None)]:
            P.append(pf.unk(pid, nm, unit, why, UW_F, I.WEAKLY_CONSTRAINED))

    # ---- tidal breathing ------------------------------------------------------------------------------------
    t_flow, t_label = (f_e, True) if best is not None else (prep.flow, None)
    seg_end = max(0, best.start - int(1.0 * fs)) if best is not None else len(t_flow)
    T, t_why = None, caps["tidal_rate"].reason or ""
    if caps["tidal_rate"].supported:
        if seg_end / fs >= 20.0:
            T, t_why = analyze_tidal(t_flow[:seg_end], fs, t_label)
        else:
            t_why = "no tidal-breathing segment of at least 20 s before the forced manoeuvre"
    if T is not None:
        _tidal_params(P, pf, led, prep, T, fs, rng, labels, qflags)
        rel_t = float(np.clip(T.balanced_share, 0, 1) * np.clip(bmet["low_band_fraction"], 0, 1)) * (1 - prep.missing_fraction)
        out.findings += tidal_findings(led, T, rel_t, labels, seg_end / fs)
    else:
        for pid, nm, unit in [("respiratory_rate", "Respiratory rate", "breaths/min"), ("tidal_volume", "Tidal volume", "L"),
                              ("cycle_count", "Respiratory cycle count", "count"), ("inspiratory_duration", "Inspiratory duration", "s"),
                              ("expiratory_duration", "Expiratory duration", "s"), ("cycle_period_cv", "Breathing-cycle period variability (CV)", None),
                              ("tidal_volume_cv", "Tidal-volume variability (CV)", None)]:
            P.append(pf.unk(pid, nm, unit, t_why, ["recording shorter than 20 s of tidal breathing", "no quasi-periodic breathing", "fewer than 3 complete cycles"], I.WEAKLY_CONSTRAINED))

    # ---- respiratory mechanics (needs pressure) -------------------------------------------------------------
    _mechanics(P, pf, led, prep, caps, T, best, seg_end, vol_used, s_exp, labels, qflags, out, fs)

    # ---- never recoverable from these data --------------------------------------------------------------------
    P.append(pf.unk("percent_predicted", "Percent of predicted reference values", None,
                    "no age, sex, height or ethnicity-neutral reference data are available in the file",
                    ["reference demographics are not in the file"]))
    P.append(pf.unk("residual_volume_tlc", "Residual volume and total lung capacity", "L",
                    "spirometry measures only exhaled and inhaled volume changes, not the gas that remains in the lungs",
                    ["always unknown from spirometry or flow signals alone"]))
    out.limitations += ["Findings describe signal properties; none is a clinical diagnosis.",
                        "No predicted or reference-range comparison is made because the file contains no demographic information.",
                        "Thresholds for recognising a forced manoeuvre and breathing quasi-periodicity are provisional and not yet calibrated on real recordings."]
    if best is None and T is None and not P_has_mech(P):
        return _uninformative(out, led, pf, caps, labels, t_why or "no forced manoeuvre or tidal breathing found", prep, replace=True)
    return out


def P_has_mech(P):
    return any(p.id == "pulmo.airway_resistance" and p.value is not None for p in P)


def _rng_iv(m, key, val):
    r = m.ranges.get(key)
    if r is None:
        return None
    fl = m.floors.get(key, 0.0)
    return interval(r[0] - fl, r[1] + fl + m.floors.get(key + "_up", 0.0), val, "range")


def _forced_params(P, pf, led, prep, ms, best, quiet, vol_used, flow_is_measured, f_e, fs, labels, qflags, out):
    ev = led.add("forced_expiration_extraction", inputs=labels, n_observations=len(ms), assumptions=ASSUME_F + (
        ["volume taken from the volume channel"] if vol_used else ["volume integrated from flow (trapezoid rule)"]) + (
        [] if prep.flow_src == "channel" else ["flow derived by differentiating the volume channel"]) + (
        ["zero-flow offset estimated and removed using the pre-onset quiet period"] if quiet else ["zero-flow offset NOT verified (no quiet pre-onset period)"]))
    fl = list(qflags) + best.flags + ["expiratory_polarity_inferred"]
    uL, uF = _u(prep, "L"), _u(prep, "L/s")
    P.append(pf.est("manoeuvre_count", "Forced manoeuvres found", float(len(ms)), "count", None, ev, ["no forced expiration found"], flags=fl))
    P.append(pf.est("fvc", "Forced vital capacity (FVC)", best.fvc, uL, _rng_iv(best, "fvc", best.fvc), ev, UW_F,
                    ["Underestimated if expiration continued beyond the end-of-test criterion; the interval allows for the estimated remaining tail."], flags=fl))
    if best.fev1 is not None:
        P.append(pf.est("fev1", "Forced expiratory volume in 1 s (FEV1)", best.fev1, uL, _rng_iv(best, "fev1", best.fev1), ev, UW_F, flags=fl))
        a, b = best.ranges["fvc"], best.ranges["fev1"]
        flo, fhi = best.floors.get("fev1", 0), best.floors.get("fvc", 0)
        r_lo = (b[0] - flo) / (a[1] + fhi + best.floors.get("fvc_up", 0))
        r_hi = (b[1] + flo) / max(a[0] - fhi, 1e-9)
        ratio = best.fev1 / best.fvc
        P.append(pf.est("fev1_fvc", "FEV1/FVC ratio", ratio, None, interval(r_lo, r_hi, ratio, "propagated"), ev, UW_F,
                        ["Propagated from the FEV1 and FVC allowances; no reference-range comparison is made."], flags=fl))
    else:
        for pid, nm, u in [("fev1", "Forced expiratory volume in 1 s (FEV1)", uL), ("fev1_fvc", "FEV1/FVC ratio", None)]:
            P.append(pf.unk(pid, nm, u, "the expiration ended less than 1 s after time zero without a plateau", UW_F, I.WEAKLY_CONSTRAINED))
    qsd = quiet[1] if quiet else None
    # a raw maximum of noisy samples is biased upward by about sd*sqrt(2 ln n) over the n samples near the peak top
    bias = (np.sqrt(2 * np.log(max(2.0, 0.05 * fs))) if qsd is not None else 0.0)
    def pk_iv(v):
        return interval(v - qsd * (2 + bias), v + 2 * qsd, v, "range") if qsd is not None else None
    pef_iv = pk_iv(best.pef)
    if flow_is_measured:
        P.append(pf.meas("pef", "Peak expiratory flow", best.pef, uF, ev, UW_F, iv=pef_iv, flags=fl,
                         limits=["Maximum raw flow sample; the interval allows +2 noise sd above and the upward bias of a noisy maximum below."] if pef_iv else []))
    else:
        P.append(pf.est("pef", "Peak expiratory flow", best.pef, uF, pef_iv, ev, UW_F, ["Derived from differentiated volume."], flags=fl))
    pif = find_pif(f_e, fs, best, prep.calibrated, quiet)
    if pif is not None:
        mk = pf.meas if flow_is_measured else pf.est
        piv = pk_iv(pif)
        if flow_is_measured:
            P.append(pf.meas("pif", "Peak inspiratory flow", pif, uF, ev, UW_F, iv=piv, flags=fl))
        else:
            P.append(pf.est("pif", "Peak inspiratory flow", pif, uF, piv, ev, UW_F, flags=fl))
        P.append(pf.est("pef_pif_ratio", "Peak expiratory / peak inspiratory flow", best.pef / pif, None, None, ev, UW_F,
                        ["Descriptive ratio; no reference range is applied."], flags=fl))
    else:
        for pid, nm, u in [("pif", "Peak inspiratory flow", uF), ("pef_pif_ratio", "Peak expiratory / peak inspiratory flow", None)]:
            P.append(pf.unk(pid, nm, u, "no forced inspiration adjacent to the manoeuvre in the file", ["no inspiratory loop recorded"], I.WEAKLY_CONSTRAINED))
    defin = fl + ["interval_covers_definition_sensitivity_only"]
    for pid, nm, key, u in [("fef25_75", "Mean forced expiratory flow, 25-75% of FVC", "fef2575", uF), ("fef50", "Forced expiratory flow at 50% of FVC", "fef50", uF),
                            ("forced_expiratory_time", "Forced expiratory time", "fet", "s"), ("bev", "Back-extrapolated volume", "bev", uL)]:
        v = getattr(best, key)
        if v is None:
            P.append(pf.unk(pid, nm, u, "expiration too short or too noisy to locate the volume landmarks", UW_F, I.WEAKLY_CONSTRAINED))
        else:
            r = best.ranges.get(key)
            P.append(pf.est(pid, nm, float(v), u, interval(r[0], r[1], v, "range", best.floors.get(key, 0.0)) if r else None, ev, UW_F, flags=defin))
    if best.concavity is not None:
        P.append(pf.est("flow_volume_concavity", "Flow-volume expiratory-limb concavity index", best.concavity, None, None, ev, UW_F,
                        ["Area between the limb and a straight descent from peak flow to end of test, relative to that area. Descriptive; no reference range."], flags=fl))
    if best.fef50 is not None:
        P.append(pf.est("fef50_over_pef", "Mid-volume flow relative to peak flow", best.fef50 / best.pef, None, None, ev, UW_F, flags=fl))
    if len(ms) >= 2:
        f_sorted = sorted((m.fvc for m in ms), reverse=True)
        P.append(pf.est("fvc_repeatability", "Difference between the two largest FVC values", float(f_sorted[0] - f_sorted[1]), uL, None, ev,
                        ["fewer than two forced manoeuvres"], flags=fl))
    else:
        P.append(pf.unk("fvc_repeatability", "Difference between the two largest FVC values", uL, "only one forced manoeuvre in the file", ["fewer than two forced manoeuvres"], I.WEAKLY_CONSTRAINED))


def _tidal_params(P, pf, led, prep, T, fs, rng, labels, qflags):
    ev = led.add("tidal_cycle_analysis", inputs=labels, n_observations=T.n, segment=(T.t_start, T.t_end), assumptions=[
        "cycles delimited by zero-crossings of 5 Hz low-passed flow with 10% hysteresis", "net flow over complete cycles is zero (mean removed)",
        "tidal volume = mean of the positive and negative phase volumes"])
    fl = list(qflags)
    uL = _u(prep, "L")
    lo, hi = percentile_interval(60.0 / block_bootstrap(T.periods, np.mean, rng, 400))
    rate = 60.0 / float(np.mean(T.periods))
    floor = rate * (1.0 / fs) / (T.n * float(np.mean(T.periods)))
    P.append(pf.est("respiratory_rate", "Respiratory rate", rate, "breaths/min", interval(lo, hi, rate, "bootstrap", floor), ev, ["fewer than 3 complete cycles"], flags=fl))
    P.append(pf.est("cycle_count", "Respiratory cycle count", float(T.n), "count", None, ev, ["fewer than 3 complete cycles"], flags=fl))
    vt = T.vt
    lo, hi = percentile_interval(block_bootstrap(vt, np.mean, rng, 400))
    noise_floor = 1.96 * flow_noise_sd(prep.flow) * np.sqrt(float(np.mean(T.periods)) / 2 / fs) / np.sqrt(2) / np.sqrt(T.n)
    P.append(pf.est("tidal_volume", "Tidal volume", float(np.mean(vt)), uL, interval(lo, hi, float(np.mean(vt)), "bootstrap", noise_floor), ev, ["fewer than 3 complete cycles", "flow unit undeclared"],
                    ["Breath-to-breath variability and integrated flow noise are included; the mean flow over complete cycles is removed as baseline."], flags=fl))
    for nm, a, key in [("period", T.periods, "cycle_period_cv"), ("volume", vt, "tidal_volume_cv")]:
        cv = float(np.std(a, ddof=1) / np.mean(a))
        lo, hi = percentile_interval(block_bootstrap(a, lambda x: np.std(x, ddof=1) / np.mean(x), rng, 400))
        P.append(pf.est(key, f"{'Breathing-cycle period' if nm == 'period' else 'Tidal-volume'} variability (CV)", cv, None, interval(lo, hi, cv, "bootstrap"), ev, ["fewer than 3 complete cycles"], flags=fl))
    ip = T.insp_positive
    if ip is None:
        for pid, nm in [("inspiratory_duration", "Inspiratory duration"), ("expiratory_duration", "Expiratory duration")]:
            P.append(pf.unk(pid, nm, "s", T.polarity_source, ["phase durations too similar to tell inspiration from expiration", "flow sign convention unknown"], I.WEAKLY_CONSTRAINED))
    else:
        di, de = (T.pos_dur, T.neg_dur) if ip else (T.neg_dur, T.pos_dur)
        for pid, nm, d in [("inspiratory_duration", "Inspiratory duration", di), ("expiratory_duration", "Expiratory duration", de)]:
            lo, hi = percentile_interval(block_bootstrap(d, np.mean, rng, 400))
            P.append(pf.est(pid, nm, float(np.mean(d)), "s", interval(lo, hi, float(np.mean(d)), "bootstrap", 1.0 / fs), ev,
                            ["phase durations too similar to tell inspiration from expiration"],
                            [f"Phase labelling {T.polarity_source}."], flags=fl + (["polarity_inferred"] if "assum" in T.polarity_source else [])))


def _mechanics(P, pf, led, prep, caps, T, best, seg_end, vol_used, s_exp, labels, qflags, out, fs):
    UW = ["no pressure channel", "pressure or flow unit undeclared", "volume and flow are collinear (e.g. passive exhalation only)",
          "respiratory muscle activity present (non-passive breathing)", "linear single-compartment model does not fit"]
    names = [("airway_resistance", "Airway resistance", "cmH2O/(L/s)"), ("respiratory_compliance", "Respiratory-system compliance", "L/cmH2O"),
             ("pressure_flow_coupling", "Correlation between volume and flow (separability of R and C)", None)]
    why = None
    if prep.pres is None:
        why, ident = "needs a pressure channel; none is in the file", I.UNIDENTIFIABLE
    elif not prep.calibrated or "pressure_unit_undeclared" in prep.flags:
        why, ident = "pressure or flow unit is undeclared, so an absolute resistance or compliance cannot be computed", I.UNIDENTIFIABLE
    elif not caps["resistance_compliance"].supported:
        why, ident = caps["resistance_compliance"].reason or "recording too short", I.WEAKLY_CONSTRAINED
    elif best is not None and seg_end / fs < 20:
        why, ident = "a forced manoeuvre dominates the recording and no passive breathing segment of 20 s precedes it", I.UNIDENTIFIABLE
    if why is None:
        n = seg_end if best is not None else prep.n
        vol = None
        if vol_used and prep.vol is not None:
            c = np.corrcoef(np.gradient(prep.vol) * fs, prep.flow)[0, 1]
            vol = np.sign(c) * prep.vol[:n]
        m = fit_mechanics(prep.flow[:n], vol if vol is None else vol[:n], prep.pres[:n], fs)
        if "fail" in m:
            why, ident = m["fail"], I.UNIDENTIFIABLE
        elif m["r2"] < R2_MIN:
            why, ident = f"the linear single-compartment model explains only {m['r2']:.0%} of the pressure variance", I.UNIDENTIFIABLE
        elif abs(m["coupling"]) > COUPLING_MAX:
            why, ident = f"volume and flow are nearly collinear (|r| = {abs(m['coupling']):.2f}); resistance and compliance cannot be separated", I.COUPLED
            ev = led.add("volume_flow_collinearity", inputs=labels, n_observations=n, assumptions=["linear single-compartment model"])
            P.append(pf.est("pressure_flow_coupling", names[2][1], float(abs(m["coupling"])), None, None, ev, ["volume and flow not collinear"], flags=list(qflags)))
            for pid, nm, u in names[:2]:
                P.append(pf.unk(pid, nm, u, why, UW, I.COUPLED))
            return
    if why is not None:
        for pid, nm, u in names:
            P.append(pf.unk(pid, nm, u, why, UW, locals().get("ident", I.UNIDENTIFIABLE)))
        return
    flags = list(qflags) + (["volume_integrated_from_flow_interval_widened_for_noise"] if m["integrated"] else []) + (["flow_sign_convention_inferred_from_pressure"] if m["sign"] == -1 else [])
    ev = led.add("single_compartment_ols", inputs=labels, n_observations=n, assumptions=[
        "pressure is airway-opening pressure during passive ventilation (no respiratory muscle activity); not verifiable from the file",
        "linear single-compartment model P = E*V + R*Vdot + P0", "flow sign convention chosen so that R and E are positive" if m["sign"] == -1 else
        "flow positive = into the lungs", "interval = analytic OLS interval inflated for residual autocorrelation" + (" and widened for integrated-volume noise" if m["integrated"] else "")])
    R, C = m["R"], m.get("C")
    P.append(pf.est("airway_resistance", names[0][1], R[0], names[0][2], interval(R[1], R[2], R[0], "analytic"), ev, UW,
                    ["Apparent total respiratory resistance; if the subject was breathing actively this is not a passive property."], flags=flags))
    if C is None:
        P.append(pf.unk("respiratory_compliance", names[1][1], names[1][2], "the elastance interval includes zero", UW, I.WEAKLY_CONSTRAINED))
    else:
        P.append(pf.est("respiratory_compliance", names[1][1], C[0], names[1][2], interval(C[1], C[2], C[0], "analytic"), ev, UW,
                        ["Apparent total respiratory compliance under the same assumptions."], flags=flags))
    P.append(pf.est("pressure_flow_coupling", names[2][1], float(abs(m["coupling"])), None, None, ev, ["volume and flow not collinear"], flags=flags))


def _uninformative(out, led, pf, caps, labels, why, prep, replace=False):
    if replace:
        keep = {"pulmo.n_channels", "pulmo.sampling_rate", "pulmo.duration", "pulmo.missing_sample_fraction"}
        base = [p for p in out.parameters if p.id in keep]
        out.parameters = base
        out.limitations = [l for l in out.limitations if not l.startswith("Findings describe")]
    UW = ["no forced manoeuvre or quasi-periodic breathing in the recording"]
    P = out.parameters
    for pid, nm, unit in [("fvc", "Forced vital capacity (FVC)", "L"), ("fev1", "FEV1", "L"), ("fev1_fvc", "FEV1/FVC ratio", None), ("pef", "Peak expiratory flow", "L/s"),
                          ("pif", "Peak inspiratory flow", "L/s"), ("respiratory_rate", "Respiratory rate", "breaths/min"), ("tidal_volume", "Tidal volume", "L"),
                          ("cycle_count", "Respiratory cycle count", "count"), ("airway_resistance", "Airway resistance", "cmH2O/(L/s)"),
                          ("respiratory_compliance", "Respiratory-system compliance", "L/cmH2O"), ("percent_predicted", "Percent of predicted reference values", None),
                          ("residual_volume_tlc", "Residual volume and total lung capacity", "L")]:
        P.append(pf.unk(pid, nm, unit, why, UW, I.WEAKLY_CONSTRAINED))
    out.findings = [uninformative(led, labels, why)]
    out.limitations += [why[0].upper() + why[1:] + ".", "No respiratory parameter is reported as estimated; they are Unknown."]
    return out
