"""CardioMind findings: signal-property observations with scored priority criteria.

Criteria are computed from the recording itself (no external database):
- novelty: within-recording deviation from the recording's own robust baseline
- repeatability: share of four equal time segments in which the pattern recurs (unknown with < 8 events of context)
- plausibility: share of instances NOT coinciding with low-quality beats (artefact signature)
- reliability: recording-level quality from beat consistency, SNR and missing data
- significance: fixed, versioned domain table (below)
- feasibility: whether the recording is long enough to follow the pattern up
"""
from __future__ import annotations

import numpy as np

from ..core.provenance import Ledger
from ..core.schema import CriterionScore, EvidenceStatus as S, Finding
from ..core.uncertainty import wrap_deg

SIGNIFICANCE = {"timing_irregularity": 0.7, "morphology_variation": 0.6, "orientation_shift": 0.6, "no_repeatable_pattern": 0.5}
RR_DEV, CORR_SPLIT, CORR_ARTEFACT = 0.20, 0.90, 0.80


def _quarters(idx, n) -> float | None:
    if n < 8:
        return None
    edges = np.linspace(0, n, 5)
    return float(np.mean([np.any((np.asarray(idx) >= edges[q]) & (np.asarray(idx) < edges[q + 1])) for q in range(4)]))


def _c(name, score, basis):
    return CriterionScore(criterion=name, score=None if score is None else float(np.clip(score, 0, 1)), basis=basis)


def build_findings(led: Ledger, rng, labels, kp, peaks, rr, bs, st, reliability, duration, halves, p_det, params) -> list[Finding]:
    out: list[Finding] = []
    pid = {p.id for p in params}
    feas = _c("feasibility", min(1.0, duration / 120.0), f"{duration:.0f} s recording; 120 s or more allows rhythm follow-up")
    rel = _c("reliability", reliability, "beat consistency, template SNR and missing-data fraction")
    corr = st["corr"]

    # 1. timing irregularity
    med = float(np.median(rr))
    dev = np.abs(rr - med) / med
    bad = np.where(dev > RR_DEV)[0]
    if len(rr) >= 10 and len(bad):
        scale = max(1.4826 * float(np.median(np.abs(rr - med))), 0.02 * med)
        z = float(np.max(np.abs(rr[bad] - med)) / scale)
        beat_corr = {int(p): c for p, c in zip(bs.peaks, corr)}
        pk = list(peaks)
        suspect = 0
        for i in bad:
            lc = [beat_corr.get(int(pk[j])) for j in (i, i + 1)]
            if any(c is not None and c < CORR_ARTEFACT for c in lc):
                suspect += 1
        ev = led.add("rr_deviation_scan", inputs=[labels[kp]], n_observations=len(rr), assumptions=[
            f"an interval is flagged when it deviates >{RR_DEV:.0%} from the median RR (descriptive rule, not a clinical threshold)",
            "R peaks are detected once per beat"])
        out.append(Finding(
            id="cardio.f_timing", title="Irregular beat-to-beat timing",
            description=(f"{len(bad)} of {len(rr)} RR intervals deviate by more than {RR_DEV:.0%} from the median RR of {med*1000:.0f} ms "
                         f"(largest deviation {np.max(dev[bad]):.0%}). This is a descriptive timing observation."),
            status=S.ESTIMATED, parameter_ids=[i for i in ("cardio.rr_percentiles_ms", "cardio.hr_mean") if i in pid], evidence=[ev],
            criteria=[_c("novelty", min(1.0, z / 8), f"largest deviation is {z:.1f} robust-sigma from the median interval"),
                      _c("repeatability", _quarters(bad, len(rr)), "share of four time segments containing a deviant interval"),
                      _c("plausibility", 1 - suspect / len(bad), f"{suspect} of {len(bad)} deviant intervals border low-quality beats"),
                      rel, _c("significance", SIGNIFICANCE["timing_irregularity"], "domain table"), feas],
            alternatives=["earlier or later activation of some beats", "missed or spurious R-peak detections",
                          "motion or electrode artefact", "physiological variability such as respiratory modulation"]))

    # 2. morphology variation between cycles
    nb = len(corr)
    low = np.where(corr < CORR_SPLIT)[0]
    if nb >= 8 and len(low) >= max(2, int(np.ceil(0.05 * nb))):
        ev = led.add("beat_template_correlation", inputs=[labels[kp]], n_observations=nb,
                     assumptions=["beats aligned on R peak", f"a beat differs when its correlation with the median beat is below {CORR_SPLIT}"])
        very_low = float(np.mean(corr[low] < 0.5))
        out.append(Finding(
            id="cardio.f_morphology", title="Morphological differences between cardiac cycles",
            description=(f"{len(low)} of {nb} beats correlate below {CORR_SPLIT:.2f} with the median beat "
                         f"(lowest {corr.min():.2f}); the remaining beats share one repeating shape."),
            status=S.ESTIMATED, parameter_ids=["cardio.beat_morphology_similarity"], evidence=[ev],
            criteria=[_c("novelty", (1 - float(corr.min())) / 0.5, f"lowest beat correlation {corr.min():.2f}"),
                      _c("repeatability", _quarters(low, nb), "share of four time segments containing a differing beat"),
                      _c("plausibility", 1 - very_low, f"{very_low:.0%} of differing beats are so dissimilar (<0.5) that artefact is likely"),
                      rel, _c("significance", SIGNIFICANCE["morphology_variation"], "domain table"), feas],
            alternatives=["a different electrical activation sequence in some beats", "motion artefact or electrode noise bursts",
                          "baseline wander", "respiration-related amplitude modulation"]))

    # 3. orientation shift between recording halves
    if halves is not None:
        (a1, lo1, hi1), (a2, lo2, hi2), ev = halves
        d = float(wrap_deg(a2 - a1))
        sep = abs(d) - ((hi1 - lo1) / 2 + (hi2 - lo2) / 2)
        if abs(d) > 10 and sep > 0 and "cardio.frontal_axis" in pid:
            out.append(Finding(
                id="cardio.f_orientation", title="Change in frontal-plane electrical orientation within the recording",
                description=(f"The QRS axis is {a1:.0f} deg in the first half and {a2:.0f} deg in the second half "
                             f"(difference {abs(d):.0f} deg); the two bootstrap intervals do not overlap."),
                status=S.ESTIMATED, parameter_ids=["cardio.frontal_axis"], evidence=[ev],
                criteria=[_c("novelty", abs(d) / 45, f"{abs(d):.0f} deg change within one recording"),
                          _c("repeatability", None, "only two halves are compared; no further repetition is testable"),
                          _c("plausibility", None, "no independent cross-check of the shift is available"),
                          rel, _c("significance", SIGNIFICANCE["orientation_shift"], "domain table"), feas],
                alternatives=["a true change in activation direction", "electrode or lead displacement", "respiration or posture change",
                              "change of beat population between halves"]))
    return out


def uninformative_finding(led: Ledger, labels, st, n_peaks, reason) -> Finding:
    ev = led.add("template_correlation", inputs=labels, n_observations=n_peaks,
                 assumptions=["candidate detections are aligned on their largest deflection"])
    return Finding(
        id="cardio.f_no_pattern", title="No repeatable cardiac waveform found",
        description=(f"{n_peaks} candidate beats were detected but they do not form a repeating shape "
                     f"(median correlation with the median beat {st['corr_median']:.2f}). No cardiac parameter is reported."),
        status=S.ESTIMATED, parameter_ids=["cardio.beat_morphology_similarity"], evidence=[ev],
        criteria=[_c("novelty", None, "not applicable"), _c("repeatability", None, "not applicable"),
                  _c("plausibility", None, "not applicable"),
                  _c("reliability", 0.8, f"absence of repetition measured over {n_peaks} candidates"),
                  _c("significance", SIGNIFICANCE["no_repeatable_pattern"], "domain table"), _c("feasibility", None, "not applicable")],
        alternatives=["the recording is noise or a non-ECG signal", "electrodes not attached or signal dropout",
                      "a very low-amplitude or heavily filtered ECG"])
