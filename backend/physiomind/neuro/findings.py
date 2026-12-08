"""NeuroMind findings. Criteria come from the recording itself; none is a clinical statement.

- novelty: within-recording prominence/contrast of the pattern
- repeatability: share of four equal time quarters (of clean windows) in which the pattern recurs
- plausibility: cross-channel consistency or absence of artefact signatures, as stated per finding
- reliability: recording quality (clean-window fraction, amount of data) times pattern stability
- significance: fixed domain table; feasibility: length of recording / channel count available for follow-up
"""
from __future__ import annotations

import numpy as np

from ..core.provenance import Ledger
from ..core.schema import CriterionScore, EvidenceStatus as S, Finding

SIGNIFICANCE = {"persistent_oscillation": 0.7, "bursts": 0.7, "spectral_change": 0.6, "synchrony_change": 0.6,
                "spatial_focus": 0.5, "no_pattern": 0.5}


def _c(name, score, basis):
    return CriterionScore(criterion=name, score=None if score is None else float(np.clip(score, 0, 1)), basis=basis)


def quarters(flags: np.ndarray) -> float | None:
    """Share of four equal time quarters containing at least one True (None when there are too few observations)."""
    flags = np.asarray(flags, bool)
    if len(flags) < 8:
        return None
    return float(np.mean([q.any() for q in np.array_split(flags, 4)]))


def persistent_oscillation(led, ctx, dom, present_win, present_ch, ratio_db) -> Finding:
    p = dom.peak
    ev = led.add("windowed_peak_persistence", inputs=ctx["labels"], n_observations=len(present_win), assumptions=[
        "baseline = aperiodic (1/f) fit to the channel-mean spectrum with peaks excluded",
        "a window shows the oscillation when power within +-0.5 Hz is at least 3x that baseline (provisional)",
        f"the peak must exceed the baseline by ratio {dom.threshold:.2f} and reproduce in {int(100 * dom.stability)}% of bootstrap resamples"])
    persistence = float(np.mean(present_win))
    return Finding(
        id="neuro.f_persistent_oscillation", title=f"Persistent narrowband oscillation near {p.freq:.1f} Hz",
        description=(f"A spectral peak at {p.freq:.2f} Hz rises {ratio_db:.1f} dB above the aperiodic spectrum (half-height width {p.fwhm:.2f} Hz) "
                     f"and is present in {persistence:.0%} of {len(present_win)} artefact-free windows."),
        status=S.ESTIMATED, parameter_ids=["neuro.dominant_frequency", "neuro.dominant_peak_prominence_db"], evidence=[ev],
        criteria=[_c("novelty", np.log10(p.ratio) / 2.0, f"peak is {p.ratio:.1f}x the aperiodic baseline"),
                  _c("repeatability", quarters(present_win), "share of four time quarters in which windows show the peak"),
                  _c("plausibility", float(np.mean(present_ch)) if ctx["n_ch"] >= 2 else None, "share of channels showing the peak"),
                  _c("reliability", ctx["rel"] * dom.stability, "recording quality times bootstrap stability of the peak"),
                  _c("significance", SIGNIFICANCE["persistent_oscillation"], "domain table"),
                  _c("feasibility", min(1.0, ctx["duration"] / 120.0), f"{ctx['duration']:.0f} s recording; 120 s or more supports follow-up")],
        alternatives=["a sustained rhythmic neural generator", "a non-neural periodic source (equipment, stimulation, movement or pulse artefact)",
                      "a harmonic or sub-harmonic of a lower-frequency oscillation", "a reference or montage effect"])


def bursts(led, ctx, band, events, clean_min) -> Finding:
    ev = led.add("envelope_burst_detection", inputs=ctx["labels"], n_observations=len(events), assumptions=[
        f"{band} band, zero-phase 4th-order filter, Hilbert envelope smoothed over one cycle",
        "burst = envelope above 4x the recording's own median envelope for at least 3 cycles (and 0.2 s)",
        "events on different channels within 0.3 s are merged"])
    contrast = np.array([e.contrast for e in events])
    suspect = float(np.mean([e.hf_suspect for e in events]))
    starts = np.array([e.start for e in events])
    ends = np.array([e.end for e in events])
    q = np.zeros(max(8, len(events)), bool)  # quarter presence via event time
    edges = np.linspace(0, ctx["duration"], 5)
    qp = float(np.mean([np.any((starts >= edges[i]) & (starts < edges[i + 1])) for i in range(4)])) if ctx["duration"] > 0 else None
    return Finding(
        id=f"neuro.f_bursts_{band}", title=f"Transient {band}-band bursts",
        description=(f"{len(events)} bursts of {band}-band activity (median duration {np.median(ends - starts):.2f} s) rise above four times the "
                     f"recording's median {band} envelope; the strongest reaches {contrast.max():.0f}x. Rate {len(events) / clean_min:.2f} per minute of clean data."),
        status=S.ESTIMATED, parameter_ids=[f"neuro.burst_rate_{band}"], evidence=[ev],
        criteria=[_c("novelty", (contrast.max() - 4.0) / 12.0, f"strongest burst is {contrast.max():.1f}x the median envelope"),
                  _c("repeatability", qp if len(events) >= 4 else None, "share of four time quarters containing a burst"),
                  _c("plausibility", 1 - suspect, "bursts accompanied by a 30-45 Hz envelope rise (muscle-like) are treated as artefact-suspect"),
                  _c("reliability", ctx["rel"], "recording quality"), _c("significance", SIGNIFICANCE["bursts"], "domain table"),
                  _c("feasibility", min(1.0, ctx["duration"] / 120.0), f"{ctx['duration']:.0f} s recording")],
        alternatives=["transient rhythmic neural activity", "movement, muscle or electrode artefact", "stimulus- or task-locked activity not marked in the file",
                      "state changes such as drowsiness"])


def spectral_change(led, ctx, band, m1, ci1, m2, ci2, n3) -> Finding:
    ev = led.add("thirds_comparison", inputs=ctx["labels"], n_observations=2 * n3, assumptions=[
        "first and last thirds of the artefact-free windows are compared", "relative power averaged over channels; moving-block bootstrap intervals",
        "reported when intervals do not overlap, the ratio is at least 1.5x (or at most 1/1.5) and the change is at least 0.03 in relative power"])
    r = m2 / m1
    return Finding(
        id="neuro.f_spectral_change", title=f"Change in relative {band} power across the recording",
        description=(f"Relative {band} power is {m1:.2f} in the first third and {m2:.2f} in the last third ({r:.1f}x); the 95% intervals "
                     f"[{ci1[0]:.2f}, {ci1[1]:.2f}] and [{ci2[0]:.2f}, {ci2[1]:.2f}] do not overlap."),
        status=S.ESTIMATED, parameter_ids=[f"neuro.relative_power_{band}"], evidence=[ev],
        criteria=[_c("novelty", abs(np.log2(r)) / 2.0, f"{r:.1f}x change within one recording"),
                  _c("repeatability", None, "only two segments are compared; no further repetition is testable"),
                  _c("plausibility", None, "no independent cross-check of the change is available"),
                  _c("reliability", ctx["rel"], "recording quality"), _c("significance", SIGNIFICANCE["spectral_change"], "domain table"),
                  _c("feasibility", min(1.0, ctx["duration"] / 120.0), f"{ctx['duration']:.0f} s recording")],
        alternatives=["a change in vigilance or state during the recording", "a change in the electrode or reference condition",
                      "slow drift or an artefact that is concentrated in one part of the recording", "task or stimulus differences between segments"])


def synchrony_change(led, ctx, band, c1, ci1, c2, ci2) -> Finding:
    ev = led.add("coherence_halves", inputs=ctx["labels"], n_observations=ctx["n_clean"], assumptions=[
        "first and second halves of the artefact-free windows; bias-corrected magnitude-squared coherence averaged over channel pairs",
        "reported when intervals do not overlap and the change is at least 0.15"])
    return Finding(
        id="neuro.f_synchrony_change", title=f"Change in {band}-band channel coherence between halves of the recording",
        description=(f"Mean {band}-band coherence is {c1:.2f} in the first half and {c2:.2f} in the second half "
                     f"(intervals [{ci1[0]:.2f}, {ci1[1]:.2f}] and [{ci2[0]:.2f}, {ci2[1]:.2f}]). Coherence between scalp channels is not a direct measure of neural coupling."),
        status=S.ESTIMATED, parameter_ids=[f"neuro.mean_coherence_{band}"], evidence=[ev],
        criteria=[_c("novelty", abs(c2 - c1) / 0.5, f"change of {abs(c2 - c1):.2f} in mean coherence"),
                  _c("repeatability", None, "only two halves are compared"), _c("plausibility", None, "no independent cross-check available"),
                  _c("reliability", ctx["rel"], "recording quality"), _c("significance", SIGNIFICANCE["synchrony_change"], "domain table"),
                  _c("feasibility", min(1.0, ctx["n_ch"] / 19.0), f"{ctx['n_ch']} channels available (19 allows a full 10-20 map)")],
        alternatives=["a change in the strength or number of shared neural generators", "a change in the electrode or reference condition",
                      "a change in volume-conduction mixing caused by a change in source amplitude", "common artefact present in only one half"])


def spatial_focus(led, ctx, band, chans, z, quarter_share) -> Finding:
    ev = led.add("channel_power_outlier", inputs=ctx["labels"], n_observations=ctx["n_ch"], assumptions=[
        f"{band}-band power per channel on a log scale; outlier = robust z above 3 relative to the other channels",
        "electrode labels are taken as recorded; no electrode geometry is available"])
    return Finding(
        id="neuro.f_spatial_focus", title=f"{band.capitalize()}-band power concentrated in a few channels",
        description=(f"{band.capitalize()}-band power is {z:.1f} robust standard deviations above the other channels at {', '.join(chans)}. "
                     "This is a scalp-level distribution and does not locate a source."),
        status=S.ESTIMATED, parameter_ids=[f"neuro.band_power_{band}"], evidence=[ev],
        criteria=[_c("novelty", z / 8.0, f"{z:.1f} robust-sigma above the channel median"),
                  _c("repeatability", quarter_share, "share of four time quarters in which the same channel(s) lead"),
                  _c("plausibility", None, "no electrode geometry to check neighbouring-channel consistency"),
                  _c("reliability", ctx["rel"], "recording quality"), _c("significance", SIGNIFICANCE["spatial_focus"], "domain table"),
                  _c("feasibility", min(1.0, ctx["n_ch"] / 19.0), f"{ctx['n_ch']} channels available")],
        alternatives=["a focal or regional neural generator near those electrodes", "poor electrode contact or an electrode artefact",
                      "a reference-electrode effect that raises power on distant channels", "a distributed source whose projection favours these sites"])


def uninformative(led, labels, why) -> Finding:
    ev = led.add("spectral_pattern_check", inputs=labels, assumptions=[
        "scalp EEG shows a 1/f-like background or a stable oscillatory peak; a flat spectrum with no peak is not EEG-like"])
    return Finding(
        id="neuro.f_no_pattern", title="No recognisable neural signal pattern",
        description=f"The recording shows neither a stable oscillatory peak nor a 1/f-like background ({why}). No neural parameter is reported.",
        status=S.ESTIMATED, parameter_ids=[], evidence=[ev],
        criteria=[_c("novelty", None, "not applicable"), _c("repeatability", None, "not applicable"), _c("plausibility", None, "not applicable"),
                  _c("reliability", 0.8, "absence of both patterns is measured over all artefact-free windows"),
                  _c("significance", SIGNIFICANCE["no_pattern"], "domain table"), _c("feasibility", None, "not applicable")],
        alternatives=["white or amplifier noise", "disconnected or saturated electrodes", "a non-EEG signal in an EEG-formatted file"])
