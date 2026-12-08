"""PulmoMind findings. Criteria come from the recording itself (see cardio.findings for the convention).
Descriptive thresholds below are PROVISIONAL shape/variability descriptors, not clinical cut-offs."""
from __future__ import annotations

import numpy as np

from ..core.provenance import Ledger
from ..core.schema import CriterionScore, EvidenceStatus as S, Finding

SIGNIFICANCE = {"concave_limb": 0.8, "no_plateau": 0.7, "timing_variability": 0.6, "volume_variability": 0.6, "no_pattern": 0.5}
CONCAVITY_MIN, PERIOD_CV_MIN, VT_CV_MIN = 0.15, 0.25, 0.30


def _c(name, score, basis):
    return CriterionScore(criterion=name, score=None if score is None else float(np.clip(score, 0, 1)), basis=basis)


def _share(flags) -> float | None:
    return float(np.mean(flags)) if len(flags) >= 2 else None


def forced_findings(led: Ledger, ms, best, rel, labels) -> list[Finding]:
    out = []
    n = len(ms)
    feas = _c("feasibility", min(1.0, n / 3), f"{n} forced manoeuvre(s); repeatability testing normally needs three")
    artefact = [("cough_like_dip_after_peak" in m.flags) or ("slow_start_large_back_extrapolated_volume" in m.flags) for m in ms]
    plaus = _c("plausibility", 1 - 0.5 * float(best.flags.count("cough_like_dip_after_peak") > 0)
               - 0.5 * float("slow_start_large_back_extrapolated_volume" in best.flags),
               "penalised for a cough-like dip or a large back-extrapolated volume in the manoeuvre")
    relc = _c("reliability", rel, "zero-flow noise relative to peak flow, plateau reached, baseline verified")
    if best.concavity is not None and best.concavity >= CONCAVITY_MIN:
        ev = led.add("flow_volume_concavity", inputs=labels, n_observations=1, assumptions=[
            "concavity = area between the expiratory limb and the straight line from peak flow to end of test, relative to that line's area",
            f"the pattern is reported when the index is at least {CONCAVITY_MIN} (descriptive, provisional)"])
        out.append(Finding(
            id="pulmo.f_concave_limb", title="Concave expiratory flow-volume limb",
            description=(f"After peak flow the expiratory flow falls faster than a straight descent to the end of the test "
                         f"(concavity index {best.concavity:.2f}; mid-volume flow is {best.fef50 / best.pef:.0%} of peak flow). "
                         "This describes the curve shape only; it is not a clinical conclusion."),
            status=S.ESTIMATED, parameter_ids=["pulmo.flow_volume_concavity", "pulmo.fef50_over_pef"], evidence=[ev],
            criteria=[_c("novelty", None, "no within-recording baseline for a shape feature"),
                      _c("repeatability", _share([(m.concavity or 0) >= CONCAVITY_MIN for m in ms]), "share of manoeuvres showing the same shape"),
                      plaus, relc, _c("significance", SIGNIFICANCE["concave_limb"], "domain table"), feas],
            alternatives=["reduced mid-to-late expiratory flow relative to peak flow", "submaximal or variable effort during the blow",
                          "a different expiratory flow limitation behaviour of the airways", "device or flow-sensor frequency-response effects"]))
    abrupt = "abrupt_end_of_expiration" in best.flags
    if not best.plateau or abrupt:
        ev = led.add("plateau_check", inputs=labels, n_observations=1, assumptions=[
            "plateau = volume change under 25 mL during the final 1 s", "abrupt end = flow still above 5% of peak just before the volume stops rising"])
        desc = (f"Exhaled volume was still rising when the expiration ended after {best.fet:.1f} s, so the forced vital capacity "
                "may be underestimated and values that depend on it carry extra uncertainty.") if not best.plateau else (
                f"Expiratory flow stopped abruptly after {best.fet:.1f} s while still above 5% of peak flow, so the volume plateau "
                "is not a natural end of exhalation and the forced vital capacity may be underestimated.")
        out.append(Finding(
            id="pulmo.f_no_plateau", title="Expiration ended without a natural volume plateau",
            description=desc,
            status=S.ESTIMATED, parameter_ids=["pulmo.fvc"], evidence=[ev],
            criteria=[_c("novelty", None, "no within-recording baseline"),
                      _c("repeatability", _share([(not m.plateau) or ("abrupt_end_of_expiration" in m.flags) for m in ms]), "share of manoeuvres without a plateau"),
                      _c("plausibility", None, "no independent cross-check available"), relc,
                      _c("significance", SIGNIFICANCE["no_plateau"], "domain table"), feas],
            alternatives=["the subject stopped blowing early", "a slow terminal flow that exceeds the plateau tolerance",
                          "a leak or flow-baseline drift adding apparent volume"]))
    return out


def tidal_findings(led: Ledger, T, rel, labels, duration) -> list[Finding]:
    out = []
    per, vt = T.periods, T.vt
    feas = _c("feasibility", min(1.0, duration / 120.0), f"{duration:.0f} s recording; 120 s or more supports variability follow-up")
    relc = _c("reliability", rel, "quasi-periodicity of the breathing signal and band-limited flow")
    med = float(np.median(per))
    cv = float(np.std(per, ddof=1) / np.mean(per)) if T.n >= 3 else 0.0
    if T.n >= 8 and cv >= PERIOD_CV_MIN:
        dev = np.abs(per - med) / med > PERIOD_CV_MIN
        scale = max(1.4826 * float(np.median(np.abs(per - med))), 0.05 * med)
        z = float(np.max(np.abs(per - med)) / scale)
        low_vt = vt < 0.3 * np.median(vt)
        suspect = float(np.mean([low_vt[max(0, i - 1): i + 2].any() for i in np.where(dev)[0]])) if dev.any() else 0.0
        q = np.array_split(dev, 4)
        ev = led.add("breath_period_scan", inputs=labels, n_observations=T.n, assumptions=["cycles delimited by flow zero-crossings with hysteresis"])
        out.append(Finding(
            id="pulmo.f_period_variability", title="Variable breathing-cycle timing",
            description=f"Breath-to-breath period varies with a coefficient of variation of {cv:.0%} across {T.n} cycles (median period {med:.1f} s).",
            status=S.ESTIMATED, parameter_ids=["pulmo.cycle_period_cv", "pulmo.respiratory_rate"], evidence=[ev],
            criteria=[_c("novelty", z / 6, f"most deviant period is {z:.1f} robust-sigma from the median"),
                      _c("repeatability", float(np.mean([x.any() for x in q])) if T.n >= 8 else None, "share of four time segments with a deviant period"),
                      _c("plausibility", 1 - suspect, "deviant periods adjacent to very small breaths are likely detection artefacts"),
                      relc, _c("significance", SIGNIFICANCE["timing_variability"], "domain table"), feas],
            alternatives=["irregular breathing pattern", "sighs, pauses or speech during the recording", "missed or split cycle detections",
                          "motion or sensor artefact"]))
    vcv = float(np.std(vt, ddof=1) / np.mean(vt)) if T.n >= 3 else 0.0
    if T.n >= 8 and vcv >= VT_CV_MIN:
        dev = np.abs(vt - np.median(vt)) / np.median(vt) > VT_CV_MIN
        ev = led.add("breath_volume_scan", inputs=labels, n_observations=T.n, assumptions=["tidal volume = mean of the positive and negative phase volumes"])
        z = float(np.max(np.abs(vt - np.median(vt))) / max(1.4826 * float(np.median(np.abs(vt - np.median(vt)))), 0.05 * np.median(vt)))
        out.append(Finding(
            id="pulmo.f_volume_variability", title="Variable tidal volume between breaths",
            description=f"Tidal volume varies with a coefficient of variation of {vcv:.0%} across {T.n} cycles.",
            status=S.ESTIMATED, parameter_ids=["pulmo.tidal_volume", "pulmo.tidal_volume_cv"], evidence=[ev],
            criteria=[_c("novelty", z / 6, f"most deviant breath is {z:.1f} robust-sigma from the median"),
                      _c("repeatability", float(np.mean([x.any() for x in np.array_split(dev, 4)])), "share of four time segments with a deviant breath"),
                      _c("plausibility", 1 - float(np.mean(np.abs(T.vt_pos - T.vt_neg) / T.vt > 0.3)),
                         "breaths whose in/out volumes disagree by >30% suggest drift or leak"),
                      relc, _c("significance", SIGNIFICANCE["volume_variability"], "domain table"), feas],
            alternatives=["variable breathing effort", "leak or flow-baseline drift", "sighs or swallows", "missed or merged cycle detections"]))
    return out


def uninformative(led: Ledger, labels, why: str) -> Finding:
    ev = led.add("breathing_pattern_check", inputs=labels, assumptions=["breathing flow is band-limited and quasi-periodic or a sharp forced manoeuvre"])
    return Finding(
        id="pulmo.f_no_pattern", title="No recognisable respiratory pattern",
        description=f"The recording shows no forced manoeuvre or quasi-periodic breathing ({why}). No respiratory parameter is reported.",
        status=S.ESTIMATED, parameter_ids=[], evidence=[ev],
        criteria=[_c("novelty", None, "not applicable"), _c("repeatability", None, "not applicable"), _c("plausibility", None, "not applicable"),
                  _c("reliability", 0.8, "absence of both patterns is measured over the whole recording"),
                  _c("significance", SIGNIFICANCE["no_pattern"], "domain table"), _c("feasibility", None, "not applicable")],
        alternatives=["noise or a non-respiratory signal", "sensor disconnected or saturated", "a very small or heavily filtered respiratory signal"])
