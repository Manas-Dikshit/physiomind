"""NeuroMind analysis: oscillatory properties, band power, temporal dynamics, bursts, channel relationships."""
from __future__ import annotations

import re

import numpy as np

from .. import __version__
from ..core.params import AnalysisOutput, ParamFactory, interval as _interval
from ..core.provenance import Ledger
from ..core.schema import FileProbe, Identifiability as I
from ..core.uncertainty import block_bootstrap, block_indices
from ..probe.readers.types import Channel
from . import findings as F
from .bursts import detect_bursts
from .connectivity import coherence_bands, cross_spectra
from .prep import MIN_CLEAN_WINDOWS, prepare_eeg, uv_factor
from .spectra import BANDS, EXPONENT_MIN, PEAK_Z, band_masks, band_powers, dominant_frequency, find_peaks_ratio, spectra

# Window-bootstrap percentile intervals of spectral statistics came out 0.90x as wide as the true sampling spread on
# synthetic noise (50%-overlapping Hann windows are positively correlated and n is finite). Deviations from the point
# estimate are scaled by this factor; the value is empirical and PROVISIONAL.
BOOT_INFLATION = 1.3


def interval(lo, hi, pt, method="range", floor=0.0):
    if method == "bootstrap":
        lo, hi = pt - BOOT_INFLATION * (pt - lo), pt + BOOT_INFLATION * (hi - pt)
    return _interval(lo, hi, pt, method, floor)


BURST_BANDS = ("theta", "alpha", "beta")
POSTERIOR = {"o1", "o2", "oz", "p3", "p4", "pz", "p7", "p8", "t5", "t6", "po3", "po4", "po7", "po8"}
ANTERIOR = {"fp1", "fp2", "fpz", "f3", "f4", "fz", "f7", "f8", "af3", "af4", "af7", "af8"}
ASSUME_SPEC = ["artefact-free windows (4 s, or 2 s for recordings under 30 s; 50% overlap, Hann), channel-demeaned",
               "power = sum of one-sided spectral density over bins in [lo, hi); bands: delta 1-4, theta 4-8, alpha 8-13, beta 13-30, gamma 30-45 Hz",
               "interval = moving-block bootstrap over windows"]
UW_GENERIC = ["recording shorter than the required duration", "sampling rate too low for the band", "no artefact-free windows"]


def _region(label: str) -> str | None:
    s = re.sub(r"^(eeg)[\s:_\-]*", "", label.lower().strip())
    s = re.split(r"[-\s]", s)[0]
    return "posterior" if s in POSTERIOR else "anterior" if s in ANTERIOR else None


def analyze_neuro(channels: list[Channel], probe: FileProbe, seed: int = 0, n_boot: int = 200) -> AnalysisOutput:
    rng = np.random.default_rng(seed)
    led = Ledger(__version__)
    pf = ParamFactory("neuro")
    out = AnalysisOutput()
    P = out.parameters
    caps = {c.capability: c for c in probe.sufficiency}
    dur = float(probe.summary.duration_s)
    all_labels = [c.label for c in channels]
    fs0 = channels[0].fs

    # ---- signal characteristics (present in the file) -------------------------------------------------------
    src = led.add("file_header_readout", inputs=all_labels)
    P.append(pf.meas("n_channels", "Number of EEG channels", float(len(channels)), None, src, ["file contains no channels"]))
    P.append(pf.meas("sampling_rate", "Sampling frequency", float(fs0), "Hz", src, ["no time axis or declared rate in the file"]))
    P.append(pf.meas("duration", "Recording duration", dur, "s", src, ["sampling rate unknown"]))
    facs = [uv_factor(c.unit) for c in channels]
    if all(f is not None for f in facs):
        P.append(pf.meas("voltage_scale_to_uv", "Voltage scale (file unit to microvolts)", float(facs[0]), None, src, ["voltage unit undeclared or unrecognised"]))
        fin = [c.data[np.isfinite(c.data)] * f for c, f in zip(channels, facs)]
        P.append(pf.meas("voltage_range_uv", "Voltage range (min, max over channels)", [float(min(x.min() for x in fin)), float(max(x.max() for x in fin))], "uV",
                         src, ["no finite samples"]))
    else:
        P.append(pf.unk("voltage_scale_to_uv", "Voltage scale (file unit to microvolts)", None,
                        "the file does not declare a recognisable voltage unit", ["voltage unit undeclared or unrecognised"]))
        P.append(pf.unk("voltage_range_uv", "Voltage range (min, max over channels)", "uV", "voltage unit undeclared", ["voltage unit undeclared or unrecognised"]))
    prep = prepare_eeg(channels, dur)
    if prep is None:
        return _uninformative(out, led, pf, all_labels, "every channel is flat-lined", None)
    labels, fs = prep.labels, prep.fs
    qc = led.add("channel_and_window_qc", inputs=labels, n_observations=len(prep.starts), assumptions=[
        "flat-lined channels are excluded; so are variance outliers (robust z > 5 and variance over 50x the median channel, with 6 or more channels)",
        "a window is rejected when any channel's peak-to-peak exceeds 6x its median (8 or more windows) or any sample exceeds 500 uV (calibrated units)",
        "mains interference at 50/60 Hz is notched when its power is more than 10x its neighbouring spectrum"])
    clean_frac = prep.n_clean / max(len(prep.starts), 1)
    P.append(pf.meas("missing_sample_fraction", "Missing or non-finite sample fraction", prep.missing_fraction, None, led.add("nan_scan", inputs=all_labels), ["file unreadable"]))
    P.append(pf.est("n_channels_used", "Channels used after quality control", float(len(labels)), "count", None, qc, ["every channel flat-lined"], flags=prep.flags))
    P.append(pf.est("artefact_window_fraction", "Fraction of windows rejected as artefact", float(1 - clean_frac), None, None, qc, ["no windows available"], flags=prep.flags))
    for lab, why in prep.excluded.items():
        out.limitations.append(f"Channel {lab} was excluded: {why}.")
    for n_ in prep.notes:
        out.limitations.append(n_)
    if "voltage_unit_undeclared" in prep.flags:
        out.limitations.append("The file declares no recognisable voltage unit; powers and amplitudes are in native units and the absolute artefact threshold was not applied.")
    if prep.n_clean < MIN_CLEAN_WINDOWS:
        return _uninformative(out, led, pf, labels, f"only {prep.n_clean} artefact-free windows remain", prep)

    segs = prep.segments()
    f, X, Pw = spectra(segs, fs)            # Pw (n_seg, n_ch, F)
    n_seg, n_ch = Pw.shape[0], Pw.shape[1]
    df = float(f[1] - f[0])
    dom = dominant_frequency(Pw, f, rng, n_boot)
    informative = (dom.peak is not None and dom.stable) or dom.exponent >= EXPONENT_MIN
    if not informative:
        return _uninformative(out, led, pf, labels, f"aperiodic exponent {dom.exponent:.2f} is below {EXPONENT_MIN} and no peak is reproducible", prep)
    rel_rec = float((1 - (1 - clean_frac)) * (1 - prep.missing_fraction) * min(1.0, np.sqrt(prep.n_clean / 20.0)))
    ctx = dict(labels=labels, n_ch=n_ch, duration=dur, rel=rel_rec, n_clean=prep.n_clean)
    fl = list(prep.flags)
    if not (dom.peak is not None and dom.stable):
        fl.append("no_stable_oscillatory_peak")
        out.limitations.append("No oscillatory peak is reproducible across windows, so the spectrum is aperiodic only; it cannot be told apart from non-neural 1/f noise (for example electrode drift) from this file.")
    if dom.exponent < EXPONENT_MIN:
        fl.append("flat_background_spectrum")
        out.limitations.append(f"The background spectrum is flat (aperiodic exponent {dom.exponent:.2f}), unlike typical scalp EEG; a periodic non-neural source cannot be excluded.")
    uV2 = "uV^2" if prep.calibrated else None
    uV = "uV" if prep.calibrated else None
    ev_spec = led.add("welch_windowed_spectra", inputs=labels, n_observations=n_seg, assumptions=ASSUME_SPEC)

    # ---- dominant frequency and oscillatory characteristics ---------------------------------------------------
    cap_d = caps["dominant_frequency"]
    UW_D = ["recording shorter than 10 s", "sampling rate below 64 Hz", "no peak above the aperiodic spectrum", "peak not reproducible across windows"]
    if cap_d.supported and dom.peak is not None and dom.stable:
        ev = led.add("aperiodic_fit_and_peak_search", inputs=labels, n_observations=n_seg, assumptions=ASSUME_SPEC + [
            f"aperiodic fit: log-log line on 2-40 Hz excluding 47-53 and 57-63 Hz, one-sided 2.5-sigma clipping",
            f"peak must exceed the fit by ratio {dom.threshold:.2f} (= 1 + {PEAK_Z}/sqrt(K_eff)) and reproduce in at least 80% of bootstrap resamples",
            f"frequency resolution {df:.2f} Hz; parabolic interpolation; interval widened by half a bin"])
        lo, hi = dom.freq_interval
        P.append(pf.est("dominant_frequency", "Dominant oscillatory frequency", dom.peak.freq, "Hz", interval(lo, hi, dom.peak.freq, "bootstrap", df / 2), ev, UW_D, flags=fl))
        if dom.ratio_db_interval:
            lo, hi = dom.ratio_db_interval
            db = 10 * np.log10(dom.peak.ratio)
            P.append(pf.est("dominant_peak_prominence_db", "Dominant peak height above the aperiodic spectrum", db, "dB", interval(lo, hi, db, "bootstrap"), ev, UW_D, flags=fl))
        if dom.fwhm_interval:
            lo, hi = dom.fwhm_interval
            P.append(pf.est("dominant_peak_width_hz", "Dominant peak half-height width", dom.peak.fwhm, "Hz", interval(lo, hi, dom.peak.fwhm, "bootstrap", df), ev, UW_D, flags=fl))
    else:
        why = (cap_d.reason if not cap_d.supported else
               f"no spectral peak rises above the aperiodic spectrum by the required ratio {dom.threshold:.2f}" if dom.peak is None else
               f"the strongest peak ({dom.peak.freq:.1f} Hz) is not reproducible across windows (stability {dom.stability:.0%})")
        for pid, nm, u in [("dominant_frequency", "Dominant oscillatory frequency", "Hz"), ("dominant_peak_prominence_db", "Dominant peak height above the aperiodic spectrum", "dB"),
                           ("dominant_peak_width_hz", "Dominant peak half-height width", "Hz")]:
            P.append(pf.unk(pid, nm, u, why, UW_D, I.WEAKLY_CONSTRAINED))
    if dom.all_peaks and cap_d.supported:
        P.append(pf.est("oscillatory_peaks_hz", "Oscillatory peak frequencies (strongest first)", [float(p.freq) for p in dom.all_peaks], "Hz", None,
                        led.add("aperiodic_fit_and_peak_search", inputs=labels, n_observations=n_seg, assumptions=ASSUME_SPEC),
                        UW_D, ["Only the strongest peak is bootstrap-checked for stability; the others are listed without an interval."], flags=fl))
    else:
        P.append(pf.unk("oscillatory_peaks_hz", "Oscillatory peak frequencies (strongest first)", "Hz", "no peak exceeds the aperiodic spectrum", UW_D, I.WEAKLY_CONSTRAINED))
    lo, hi = dom.exponent_interval
    P.append(pf.est("aperiodic_exponent", "Aperiodic (1/f) spectral exponent", dom.exponent, None, interval(lo, hi, dom.exponent, "bootstrap"), ev_spec,
                    ["fewer than 3 windows"], ["Fit range 2-40 Hz; depends on the recording's amplifier and reference."], flags=fl))

    # ---- band power, amplitude, temporal variability -------------------------------------------------------------
    cap_b = caps["band_power"]
    bnames = list(BANDS)
    UW_B = ["recording shorter than 30 s", "sampling rate below 100 Hz", "fewer than 5 artefact-free windows"]
    rel_w = None
    if cap_b.supported:
        Pm = Pw.mean(axis=0)
        ab_ch, rel_ch = band_powers(Pm, f)
        ab_pt, rel_pt = ab_ch.mean(0), rel_ch.mean(0)
        rms_pt = float(np.median(np.sqrt(ab_ch.sum(axis=1))))
        reps_ab, reps_rel, reps_rms = [], [], []
        for _ in range(n_boot):
            idx = block_indices(n_seg, rng)
            a, r = band_powers(Pw[idx].mean(axis=0), f)
            reps_ab.append(a.mean(0)); reps_rel.append(r.mean(0)); reps_rms.append(float(np.median(np.sqrt(a.sum(axis=1)))))
        reps_ab, reps_rel = np.array(reps_ab), np.array(reps_rel)
        coupled = ["Scalp amplitude combines source strength, source-to-electrode distance and skull/scalp conductivity; these cannot be separated."]
        for i, b in enumerate(bnames):
            lo, hi = np.percentile(reps_ab[:, i], [2.5, 97.5])
            P.append(pf.est(f"band_power_{b}", f"Absolute {b} power ({BANDS[b][0]:g}-{BANDS[b][1]:g} Hz)", float(ab_pt[i]), uV2, interval(lo, hi, ab_pt[i], "bootstrap"), ev_spec, UW_B, coupled, ident=I.COUPLED, flags=fl))
            lo, hi = np.percentile(reps_rel[:, i], [2.5, 97.5])
            P.append(pf.est(f"relative_power_{b}", f"Relative {b} power", float(rel_pt[i]), None, interval(lo, hi, rel_pt[i], "bootstrap"), ev_spec, UW_B,
                            ["Mean over channels of each channel's share of 1-45 Hz power."], flags=fl))
        tot = float(ab_ch.sum(axis=1).mean())
        lo, hi = np.percentile(reps_ab.sum(axis=1), [2.5, 97.5])
        P.append(pf.est("total_power_1_45", "Total power 1-45 Hz", tot, uV2, interval(lo, hi, tot, "bootstrap"), ev_spec, UW_B, coupled, ident=I.COUPLED, flags=fl))
        lo, hi = np.percentile(reps_rms, [2.5, 97.5])
        P.append(pf.est("rms_amplitude_1_45hz", "RMS amplitude 1-45 Hz (median over channels)", rms_pt, uV, interval(lo, hi, rms_pt, "bootstrap"), ev_spec, UW_B, coupled, ident=I.COUPLED, flags=fl))
        ptp = np.ptp(segs, axis=2)                                    # (n_seg, n_ch)
        wser = np.median(ptp, axis=1)
        p2p = float(np.percentile(wser, 95))
        lo, hi = np.percentile(block_bootstrap(wser, lambda v: np.percentile(v, 95), rng, 200), [2.5, 97.5])
        P.append(pf.est("p2p_amplitude_p95", "Peak-to-peak amplitude per window (95th percentile, median over channels)", p2p, uV, interval(lo, hi, p2p, "bootstrap"), ev_spec, UW_B,
                        coupled + ["Computed on the demeaned, unfiltered window, so slow drift contributes."], ident=I.COUPLED, flags=fl))
        # per-window series for temporal variability and spectral change
        m = band_masks(f)
        ab_w = np.stack([Pw[..., m[b]].sum(axis=-1) * df for b in bnames], axis=-1)           # (n_seg, n_ch, 5)
        ser_abs = ab_w.mean(axis=1)
        rel_w = (ab_w / np.maximum(ab_w.sum(axis=-1, keepdims=True), 1e-30)).mean(axis=1)
        if n_seg >= 8:
            for i, b in enumerate(bnames):
                x = ser_abs[:, i]
                cv = float(np.std(x, ddof=1) / np.mean(x))
                lo, hi = np.percentile(block_bootstrap(x, lambda v: np.std(v, ddof=1) / np.mean(v), rng, 200), [2.5, 97.5])
                P.append(pf.est(f"power_cv_{b}", f"Window-to-window variability of {b} power (CV)", cv, None, interval(lo, hi, cv, "bootstrap"), ev_spec, ["fewer than 8 windows"],
                                ["Windows overlap by 50%, so neighbouring values are correlated."], flags=fl))
        else:
            for b in bnames:
                P.append(pf.unk(f"power_cv_{b}", f"Window-to-window variability of {b} power (CV)", None, "fewer than 8 windows", ["fewer than 8 windows"], I.WEAKLY_CONSTRAINED))
        # spatial distribution of alpha power
        ia = bnames.index("alpha")
        if n_ch >= 2:
            P.append(pf.est("relative_alpha_power_by_channel", "Relative alpha power per channel (order of channels used)", [float(v) for v in rel_ch[:, ia]], None, None,
                            led.add("per_channel_band_power", inputs=labels, n_observations=n_seg, assumptions=ASSUME_SPEC), ["single channel"],
                            ["Scalp topography only; it does not locate sources."], ident=I.WEAKLY_CONSTRAINED, flags=fl))
        else:
            P.append(pf.unk("relative_alpha_power_by_channel", "Relative alpha power per channel", None, "only one usable channel", ["single channel"], I.WEAKLY_CONSTRAINED))
        post = [k for k, l in enumerate(labels) if _region(l) == "posterior"]
        ant = [k for k, l in enumerate(labels) if _region(l) == "anterior"]
        if post and ant:
            def ratio(a):
                return float(a[post, ia].mean() / max(a[ant, ia].mean(), 1e-30))
            rr = ratio(ab_ch)
            reps = [ratio(band_powers(Pw[block_indices(n_seg, rng)].mean(axis=0), f)[0]) for _ in range(n_boot)]
            lo, hi = np.percentile(reps, [2.5, 97.5])
            P.append(pf.est("alpha_posterior_anterior_ratio", "Alpha power, posterior over anterior channels", rr, None, interval(lo, hi, rr, "bootstrap"),
                            led.add("regional_band_ratio", inputs=labels, n_observations=n_seg, assumptions=ASSUME_SPEC + [
                                "posterior = O, P, T5/T6, PO; anterior = Fp, F, AF (from the channel labels)"]),
                            ["no channels with recognisable posterior and anterior labels"], ["Scalp-level topographic ratio; it is not a source location."],
                            ident=I.WEAKLY_CONSTRAINED, flags=fl))
        else:
            P.append(pf.unk("alpha_posterior_anterior_ratio", "Alpha power, posterior over anterior channels", None,
                            "channel labels do not identify both posterior and anterior electrodes", ["no channels with recognisable posterior and anterior labels"], I.WEAKLY_CONSTRAINED))
    else:
        for b in bnames:
            for pid, nm, u, ident in [(f"band_power_{b}", f"Absolute {b} power", uV2, I.COUPLED), (f"relative_power_{b}", f"Relative {b} power", None, I.WEAKLY_CONSTRAINED),
                                      (f"power_cv_{b}", f"Window-to-window variability of {b} power (CV)", None, I.WEAKLY_CONSTRAINED)]:
                P.append(pf.unk(pid, nm, u, cap_b.reason or "", UW_B, ident))
        for pid, nm, u in [("total_power_1_45", "Total power 1-45 Hz", uV2), ("rms_amplitude_1_45hz", "RMS amplitude 1-45 Hz", uV),
                           ("p2p_amplitude_p95", "Peak-to-peak amplitude per window (95th percentile)", uV),
                           ("relative_alpha_power_by_channel", "Relative alpha power per channel", None), ("alpha_posterior_anterior_ratio", "Alpha power, posterior over anterior channels", None)]:
            P.append(pf.unk(pid, nm, u, cap_b.reason or "", UW_B, I.COUPLED if "power" in pid and "relative" not in pid or "amplitude" in pid else I.WEAKLY_CONSTRAINED))

    # ---- spectral dynamics: dominant-frequency drift and thirds comparison -----------------------------------------
    n3 = n_seg // 3
    if dom.peak is not None and dom.stable and n3 >= 4:
        Pc = Pw.mean(axis=1)
        pk1, _, _ = find_peaks_ratio(f, Pc[:n3].mean(0), 0.95 * n3)
        pk2, _, _ = find_peaks_ratio(f, Pc[-n3:].mean(0), 0.95 * n3)
        near = lambda pk: next((p for p in pk if abs(p.freq - dom.peak.freq) <= 1.0), None)
        a, b2 = near(pk1), near(pk2)
        if a and b2:
            P.append(pf.est("dominant_frequency_drift_hz", "Change of dominant frequency, last third minus first third", float(b2.freq - a.freq), "Hz", None,
                            led.add("thirds_peak_comparison", inputs=labels, n_observations=2 * n3, assumptions=ASSUME_SPEC), ["no stable peak"],
                            [f"Frequency resolution is {df:.2f} Hz; differences smaller than that are not resolved."], flags=fl))
        else:
            P.append(pf.unk("dominant_frequency_drift_hz", "Change of dominant frequency, last third minus first third", "Hz", "the peak is not detectable in both the first and last third", ["no stable peak"], I.WEAKLY_CONSTRAINED))
    else:
        P.append(pf.unk("dominant_frequency_drift_hz", "Change of dominant frequency, last third minus first third", "Hz", "no stable peak or too few windows", ["no stable peak"], I.WEAKLY_CONSTRAINED))

    # ---- bursts ------------------------------------------------------------------------------------------------------
    mask = prep.sample_mask()
    burst_events = {}
    for b in BURST_BANDS:
        if not cap_d.supported:
            for pid, nm, u in [(f"burst_rate_{b}", f"{b} burst rate", "per min"), (f"burst_median_duration_{b}", f"{b} burst median duration", "s"), (f"burst_onsets_{b}", f"{b} burst onsets", "s")]:
                P.append(pf.unk(pid, nm, u, cap_d.reason or "", UW_D, I.WEAKLY_CONSTRAINED))
            continue
        events, minutes = detect_bursts(prep.x, fs, BANDS[b], mask)
        burst_events[b] = (events, minutes)
        ev = led.add("envelope_burst_detection", inputs=labels, n_observations=len(events), assumptions=[
            f"{b} band, zero-phase 4th-order filter, Hilbert envelope smoothed over one cycle",
            "burst = envelope above 4x the recording's own median envelope for at least 3 cycles (and 0.2 s)", "events on different channels within 0.3 s are merged"])
        from scipy.stats import chi2
        k = len(events)
        lo = chi2.ppf(0.025, 2 * k) / 2 / minutes if k else 0.0
        hi = chi2.ppf(0.975, 2 * k + 2) / 2 / minutes
        P.append(pf.est(f"burst_rate_{b}", f"{b.capitalize()} burst rate", k / minutes, "per min", interval(lo, hi, k / minutes, "analytic"), ev, UW_D,
                        ["Bursts are defined relative to the recording's own median envelope; the interval is exact Poisson."], flags=fl))
        if k:
            d = np.array([e.end - e.start for e in events])
            ivd = interval(*np.percentile(block_bootstrap(d, np.median, rng, 200), [2.5, 97.5]), float(np.median(d)), "bootstrap", 1.0 / fs) if k >= 5 else None
            P.append(pf.est(f"burst_median_duration_{b}", f"{b.capitalize()} burst median duration", float(np.median(d)), "s", ivd, ev, UW_D, flags=fl))
            P.append(pf.est(f"burst_onsets_{b}", f"{b.capitalize()} burst onset times", [float(e.start) for e in events], "s", None, ev, UW_D,
                            ["Onset = first sample above threshold; it follows the filter's response, so true onsets can be earlier by a fraction of a cycle."], flags=fl))
        else:
            for pid, nm, u in [(f"burst_median_duration_{b}", f"{b.capitalize()} burst median duration", "s"), (f"burst_onsets_{b}", f"{b.capitalize()} burst onset times", "s")]:
                P.append(pf.unk(pid, nm, u, "no bursts found", ["no bursts above 4x the median envelope"], I.WEAKLY_CONSTRAINED))

    # ---- channel relationships -------------------------------------------------------------------------------------------
    cap_c = caps["channel_relationships"]
    cr_res, cr = None, None
    if cap_c.supported and n_ch >= 2:
        cr = cross_spectra(X, f, labels)
        cr_res = coherence_bands(cr, rng, n_boot)
        if len(cr.labels) < n_ch:
            out.limitations.append(f"Channel relationships were computed on {len(cr.labels)} of {n_ch} channels (evenly spaced) to bound memory.")
        ev = led.add("windowed_cross_spectra", inputs=cr.labels, n_observations=n_seg, assumptions=ASSUME_SPEC + [
            "magnitude-squared coherence, bias-corrected for the effective number of windows",
            "channels are analysed as recorded (no re-referencing)", f"at most {len(cr.labels)} channels used for pairs" ])
        conf = ["Coherence between scalp channels is inflated by volume conduction and by a shared reference; it is not a direct measure of neural coupling."]
        for b in bnames:
            r = cr_res[b]
            P.append(pf.est(f"mean_coherence_{b}", f"Mean magnitude-squared coherence, {b}", r["coh"], None, interval(*r["coh_ci"], r["coh"], "bootstrap"), ev,
                            ["single channel", "recording shorter than 30 s"], conf, ident=I.WEAKLY_CONSTRAINED, flags=fl + ["volume_conduction_and_reference_confound"]))
            P.append(pf.est(f"mean_abs_imag_coherence_{b}", f"Mean absolute imaginary coherence, {b}", r["imag"], None, interval(*r["imag_ci"], r["imag"], "bootstrap"), ev,
                            ["single channel", "recording shorter than 30 s"],
                            ["Insensitive to zero-lag mixing, so it favours genuinely lagged relationships; its estimate is biased upward for small values."], ident=I.WEAKLY_CONSTRAINED,
                            flags=fl + ["estimator_biased_upward_for_small_values"]))
    else:
        why = "only one usable channel" if n_ch < 2 else (cap_c.reason or "")
        for b in bnames:
            P.append(pf.unk(f"mean_coherence_{b}", f"Mean magnitude-squared coherence, {b}", None, why, ["single channel", "recording shorter than 30 s"], I.WEAKLY_CONSTRAINED))
            P.append(pf.unk(f"mean_abs_imag_coherence_{b}", f"Mean absolute imaginary coherence, {b}", None, why, ["single channel", "recording shorter than 30 s"], I.WEAKLY_CONSTRAINED))

    # ---- never recoverable from scalp EEG without geometry and anatomy ------------------------------------------------------
    UNI = ["always unknown without electrode geometry and anatomy"]
    P.append(pf.unk("source_locations", "Neural source locations", None, "no electrode coordinates or anatomical model in the file; channel labels do not give 3D positions", UNI))
    P.append(pf.unk("source_orientations", "Neural source orientations and extents", None, "scalp potentials are the sum of many sources; the inverse problem has no unique solution", UNI))
    P.append(pf.unk("skull_conductivity", "Skull and scalp conductivity", None, "conductivity trades off against source strength and cannot be separated from scalp data alone", UNI, I.COUPLED))

    # ---- findings ----------------------------------------------------------------------------------------------------------
    out.findings += _findings(led, ctx, dom, f, Pw, X, rel_w, cr, cr_res, burst_events, prep, rng, n_boot, caps, labels, bnames, df)
    out.limitations += ["Findings describe signal properties; none is a clinical diagnosis.",
                        "Scalp EEG does not uniquely determine the underlying sources; source-related quantities are reported only as scalp-level distributions.",
                        "Detection thresholds (peak ratio, burst factor, artefact limits) are provisional and not yet calibrated on real recordings."]
    return out


def _findings(led, ctx, dom, f, Pw, X, rel_w, cr, cr_res, burst_events, prep, rng, n_boot, caps, labels, bnames, df):
    out = []
    n_seg = Pw.shape[0]
    if dom.peak is not None and dom.stable:
        p = dom.peak
        sel = np.abs(f - p.freq) <= 0.5
        Pc = Pw.mean(axis=1)
        from .spectra import aperiodic_fit
        sl, ic = aperiodic_fit(f, Pw.mean(axis=(0, 1)))
        base = 10 ** (sl * np.log10(np.maximum(f[sel], 1e-9)) + ic)
        present_win = (Pc[:, sel] / base).mean(axis=1) >= 3.0
        present_ch = (Pw.mean(axis=0)[:, sel] / base).mean(axis=1) >= 3.0
        out.append(F.persistent_oscillation(led, ctx, dom, present_win, present_ch, 10 * np.log10(p.ratio)))
    for b, (events, minutes) in burst_events.items():
        if len(events) >= 3:
            out.append(F.bursts(led, ctx, b, events, minutes))
    n3 = n_seg // 3
    if rel_w is not None and n3 >= 4:
        best = None
        for i, b in enumerate(bnames):
            x1, x2 = rel_w[:n3, i], rel_w[-n3:, i]
            m1, m2 = float(x1.mean()), float(x2.mean())
            c1 = np.percentile(block_bootstrap(x1, np.mean, rng, 200), [2.5, 97.5])
            c2 = np.percentile(block_bootstrap(x2, np.mean, rng, 200), [2.5, 97.5])
            r = m2 / max(m1, 1e-12)
            if (c1[1] < c2[0] or c2[1] < c1[0]) and (r >= 1.5 or r <= 1 / 1.5) and abs(m2 - m1) >= 0.03:
                if best is None or abs(m2 - m1) > best[0]:       # largest absolute change in relative power
                    best = (abs(m2 - m1), b, m1, c1, m2, c2)
        if best:
            out.append(F.spectral_change(led, ctx, best[1], best[2], best[3], best[4], best[5], n3))
    if cr is not None and n_seg >= 12:
        band = next((b for b, (lo, hi) in BANDS.items() if dom.peak is not None and dom.stable and lo <= dom.peak.freq < hi), "alpha")
        half = np.arange(n_seg) < n_seg // 2
        r1 = coherence_bands(cr, rng, max(60, n_boot // 2), subset=half)[band]
        r2 = coherence_bands(cr, rng, max(60, n_boot // 2), subset=~half)[band]
        if (r1["coh_ci"][1] < r2["coh_ci"][0] or r2["coh_ci"][1] < r1["coh_ci"][0]) and abs(r2["coh"] - r1["coh"]) >= 0.15:
            out.append(F.synchrony_change(led, ctx, band, r1["coh"], r1["coh_ci"], r2["coh"], r2["coh_ci"]))
    if len(labels) >= 8 and caps["band_power"].supported:
        ia = bnames.index("alpha")
        m = band_masks(f)["alpha"]
        pw = Pw[..., m].sum(axis=-1) * df                          # (n_seg, n_ch)
        lp = np.log10(pw.mean(axis=0) + 1e-30)
        med = np.median(lp)
        sd = max(1.4826 * np.median(np.abs(lp - med)), 0.05)
        z = (lp - med) / sd
        hot = np.where(z > 3.0)[0]
        if len(hot):
            qs = np.array_split(np.arange(n_seg), 4)
            share = float(np.mean([bool(set(np.argsort(pw[q].mean(axis=0))[-len(hot):]) & set(hot)) for q in qs])) if n_seg >= 8 else None
            out.append(F.spatial_focus(led, ctx, "alpha", [labels[k] for k in hot], float(z[hot].max()), share))
    return out


def _uninformative(out, led, pf, labels, why, prep):
    P = out.parameters
    UW = ["no stable oscillatory peak and no 1/f-like background", "too few artefact-free windows"]
    keep = {"neuro.n_channels", "neuro.sampling_rate", "neuro.duration", "neuro.voltage_scale_to_uv", "neuro.voltage_range_uv", "neuro.missing_sample_fraction"}
    P[:] = [p for p in P if p.id in keep]
    for pid, nm, u in [("dominant_frequency", "Dominant oscillatory frequency", "Hz"), ("oscillatory_peaks_hz", "Oscillatory peak frequencies", "Hz"),
                       ("aperiodic_exponent", "Aperiodic (1/f) spectral exponent", None), ("total_power_1_45", "Total power 1-45 Hz", "uV^2"),
                       ("rms_amplitude_1_45hz", "RMS amplitude 1-45 Hz", "uV"), ("mean_coherence_alpha", "Mean magnitude-squared coherence, alpha", None)] + \
                      [(f"band_power_{b}", f"Absolute {b} power", "uV^2") for b in BANDS] + [(f"relative_power_{b}", f"Relative {b} power", None) for b in BANDS]:
        P.append(pf.unk(pid, nm, u, why, UW, I.WEAKLY_CONSTRAINED))
    for pid, nm in [("source_locations", "Neural source locations"), ("source_orientations", "Neural source orientations and extents")]:
        P.append(pf.unk(pid, nm, None, "no electrode geometry or anatomy in the file", ["always unknown without electrode geometry and anatomy"]))
    out.findings = [F.uninformative(led, labels, why)]
    out.limitations += [why[0].upper() + why[1:] + ".", "No neural parameter is reported as estimated; they are Unknown."]
    return out
