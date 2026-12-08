import numpy as np
import pytest

from physiomind.core.schema import EvidenceStatus as S, FileState
from physiomind.engine import AnalysisRefused, analyze_file
from tests.fixtures.synth import (P_ON_REL_R, T_END_REL_R, noise, synth_ecg, synth_limb_leads, write_csv, write_edf)

NB = 60


def run(tmp_path, sig, fs=250, labels=("ECG",), name="a.edf", n_boot=NB, seed=0):
    p = tmp_path / name
    write_edf(p, sig, fs, list(labels))
    return analyze_file(str(p), "cardio", n_boot=n_boot, seed=seed)


def par(r, pid):
    return next(p for p in r.parameters if p.id == f"cardio.{pid}")


def inside(p, truth):
    return p.interval.low <= truth <= p.interval.high


# ---- AC1: known-truth ECG recovered within declared uncertainty ---------------------------
@pytest.mark.parametrize("hr,fs", [(50, 250), (72, 250), (110, 500)])
def test_heart_rate_and_rr_within_interval(tmp_path, hr, fs):
    sig, t = synth_ecg(fs=fs, duration=40, hr=hr, rr_sd_ms=20, seed=3)
    r = run(tmp_path, sig, fs)
    h = par(r, "hr_mean")
    assert h.status is S.ESTIMATED and inside(h, t["hr_bpm"]), (h.value, h.interval, t["hr_bpm"])
    assert abs(par(r, "n_beats").value - t["n_beats"]) <= 1
    assert inside(par(r, "rr_mean"), t["rr_ms"])


def test_signal_characteristics_are_measured(tmp_path):
    sig, _ = synth_ecg(fs=250, duration=40)
    r = run(tmp_path, sig)
    assert par(r, "sampling_rate").value == 250 and par(r, "duration").value == pytest.approx(40)
    assert par(r, "n_leads").status is S.MEASURED and par(r, "voltage_range").unit == "mV"


def test_p_onset_and_t_end_within_interval_of_analytic_truth(tmp_path):
    sig, _ = synth_ecg(fs=250, duration=40, hr=72, seed=5)
    r = run(tmp_path, sig, n_boot=120)
    assert inside(par(r, "p_onset_rel_r"), P_ON_REL_R * 1000)
    assert inside(par(r, "t_end_rel_r"), T_END_REL_R * 1000)
    q = par(r, "qrs_duration")
    assert 60 < q.value < 120 and q.interval.low <= q.value <= q.interval.high
    assert 120 < par(r, "pr_interval").value < 230 and 300 < par(r, "qt_interval").value < 450
    assert par(r, "qtc_bazett").status is S.ESTIMATED and par(r, "qtc_fridericia").status is S.ESTIMATED


def test_interval_calibration_heart_rate():
    """Declared 95% interval must cover the true (realised) mean HR in at least 90% of seeded realisations."""
    from physiomind.cardio.analyze import analyze_cardio
    from physiomind.probe.readers.types import Channel
    from physiomind.probe import probe_file
    import tempfile, os
    hits, widths, n = 0, [], 60
    d = tempfile.mkdtemp()
    for seed in range(n):
        sig, t = synth_ecg(fs=250, duration=30, hr=60 + (seed % 5) * 12, rr_sd_ms=25, seed=seed, noise_mv=0.02)
        p = os.path.join(d, f"c{seed}.edf"); write_edf(p, sig, 250, ["ECG"])
        r = analyze_file(p, "cardio", n_boot=8, seed=seed)
        h = par(r, "hr_mean")
        hits += inside(h, t["hr_bpm"]); widths.append((h.interval.high - h.interval.low) / h.value)
    cov = hits / n
    print(f"empirical coverage {cov:.2f}, mean relative width {np.mean(widths):.3%}")
    assert cov >= 0.90
    assert np.mean(widths) < 0.05  # not trivially conservative


# ---- frontal axis -------------------------------------------------------------------------
@pytest.mark.parametrize("angle", [-30, 20, 60, 100])
@pytest.mark.parametrize("pair", [("I", "aVF"), ("I", "II"), ("II", "III")])
def test_axis_within_interval(tmp_path, angle, pair):
    leads, _ = synth_limb_leads(angle, leads=pair, seed=2)
    r = run(tmp_path, np.stack([leads[k] for k in pair]), labels=pair, n_boot=100)
    a = par(r, "frontal_axis")
    assert a.status is S.ESTIMATED
    d = (angle - a.value + 180) % 360 - 180
    assert a.interval.low - 1e-6 <= a.value <= a.interval.high + 1e-6
    assert abs(d) <= max(3.0, (a.interval.high - a.interval.low) / 2 + 1), (a.value, a.interval, angle)


def test_axis_unknown_with_single_lead_and_never_3d(tmp_path):
    sig, _ = synth_ecg(duration=40)
    r = run(tmp_path, sig)
    a = par(r, "frontal_axis")
    assert a.status is S.UNKNOWN and a.value is None and "limb leads" in a.limitations[0]
    for k in ("source_dipole_3d", "torso_conductivity", "activation_sequence"):
        assert par(r, k).status is S.UNKNOWN
    assert "cardio.source_dipole_3d" in r.inverse.unidentifiable
    assert "cardio.r_wave_amplitude" in r.inverse.coupled


# ---- AC4: noise-only inputs make no confident physiological claim ---------------------------
@pytest.mark.parametrize("kind", ["white", "pink", "mains", "drift"])
def test_noise_only_yields_no_physiological_claims(tmp_path, kind):
    fs, n = 250, 250 * 30
    rng = np.random.default_rng(4)
    t = np.arange(n) / fs
    sig = {"white": rng.normal(0, 0.1, n),
           "pink": np.convolve(rng.normal(0, 0.1, n + 50), np.ones(25) / 25, "same")[:n],
           "mains": 0.5 * np.sin(2 * np.pi * 50 * t) + rng.normal(0, 0.02, n),
           "drift": 0.001 * np.cumsum(rng.normal(0, 1, n))}[kind]
    r = run(tmp_path, sig)
    derived = [p for p in r.parameters if p.id.split(".")[1] not in
               ("n_leads", "sampling_rate", "duration", "voltage_range", "missing_sample_fraction", "beat_morphology_similarity")]
    assert all(p.status is S.UNKNOWN for p in derived), [p.id for p in derived if p.status is not S.UNKNOWN]
    assert all(f.id == "cardio.f_no_pattern" for f in r.findings)
    assert any("no repeatable" in l.lower() or "fewer than 3" in l.lower() for l in r.limitations)


def test_flatline_is_not_analysed_as_physiology(tmp_path):
    r = run(tmp_path, np.zeros(250 * 30) + 0.001 * np.arange(250 * 30) % 1)
    assert all(p.status is S.UNKNOWN for p in r.parameters if p.id.endswith(("hr_mean", "qrs_duration", "frontal_axis")))


# ---- AC7: minimal recordings ----------------------------------------------------------------
def test_minimal_recording_returns_only_supportable_parameters(tmp_path):
    sig, t = synth_ecg(fs=250, duration=12, hr=75, seed=9)
    r = run(tmp_path, sig)
    assert par(r, "hr_mean").status is S.ESTIMATED
    for k in ("rr_sdnn", "rr_rmssd", "frontal_axis"):
        assert par(r, k).status is S.UNKNOWN
    assert "60" in par(r, "rr_sdnn").limitations[0]


def test_low_sampling_rate_makes_qt_unknown(tmp_path):
    sig, _ = synth_ecg(fs=125, duration=30, seed=1)
    r = run(tmp_path, sig, fs=125)
    assert par(r, "qt_interval").status is S.UNKNOWN and "250" in par(r, "qt_interval").limitations[0]
    assert par(r, "hr_mean").status is S.ESTIMATED


# ---- findings -------------------------------------------------------------------------------
def test_irregular_timing_finding_is_descriptive_and_ranked(tmp_path):
    rng = np.random.default_rng(0)
    bt = 0.5 + np.cumsum(np.where(rng.random(60) < 0.2, rng.choice([0.45, 1.25], 60), 0.85))
    bt = bt[bt < 55]
    sig, _ = synth_ecg(duration=60, beat_times=bt, seed=1)
    r = run(tmp_path, sig)
    f = next(x for x in r.findings if x.id == "cardio.f_timing")
    assert f.status is S.ESTIMATED and not f.is_clinical_claim and f.rank >= 1 and "missed" in " ".join(f.alternatives)
    assert f.score_coverage == pytest.approx(1.0) and "Rank" in f.rank_explanation


def test_regular_recording_has_no_spurious_findings(tmp_path):
    sig, _ = synth_ecg(duration=60, hr=70, seed=3, rr_sd_ms=15)
    r = run(tmp_path, sig)
    assert r.findings == []


def test_orientation_shift_detected_with_unknown_criteria_handled_neutrally(tmp_path):
    a, ta = synth_limb_leads(20, duration=40, seed=5)
    b, tb = synth_limb_leads(80, duration=40, seed=6)
    sig = np.stack([np.concatenate([a[k], b[k]]) for k in ("I", "aVF")])
    r = run(tmp_path, sig, labels=("I", "aVF"), n_boot=80)
    f = next(x for x in r.findings if x.id == "cardio.f_orientation")
    assert "repeatability" in f.rank_explanation and f.score_coverage == pytest.approx(0.60)
    assert "low_coverage" not in f.flags


def test_morphology_variation_finding(tmp_path):
    sig, t = synth_ecg(duration=60, hr=70, seed=2)
    sig = sig.copy()
    for bt in t["beat_times"][5::7]:                     # corrupt some beats with a large artefact
        i = int(bt * 250)
        sig[i - 20:i + 20] += np.hanning(40) * -1.5
    r = run(tmp_path, sig)
    assert any(f.id == "cardio.f_morphology" for f in r.findings)


# ---- schema-level guarantees on whole results --------------------------------------------------
def test_result_is_valid_serialisable_and_traceable(tmp_path):
    sig, _ = synth_ecg(duration=40, rr_sd_ms=20)
    r = run(tmp_path, sig)
    from physiomind.core.schema import Result
    assert Result.model_validate_json(r.model_dump_json()) == r
    ids = [e.evidence_id for p in r.parameters for e in p.evidence]
    assert all(i.startswith("ev_") for i in ids)
    assert all(p.unknown_when for p in r.parameters)
    assert [f.rank for f in r.findings] == list(range(1, len(r.findings) + 1))


def test_analysis_is_deterministic(tmp_path):
    sig, _ = synth_ecg(duration=40, rr_sd_ms=20, seed=8)
    a, b = run(tmp_path, sig, name="x.edf", seed=3), run(tmp_path, sig, name="y.edf", seed=3)
    assert [p.model_dump() for p in a.parameters] == [p.model_dump() for p in b.parameters]


# ---- AC5/6/7 through the whole engine ---------------------------------------------------------------
def test_wrong_extension_csv_ecg_end_to_end(tmp_path):
    sig, t = synth_ecg(fs=250, duration=40, hr=64, seed=4)
    p = tmp_path / "mystery.edf"
    write_csv(p, {"time_s": np.arange(len(sig)) / 250, "ECG (mV)": sig})
    r = analyze_file(str(p), "cardio", n_boot=40)
    assert r.file.extension_mismatch and inside(par(r, "hr_mean"), t["hr_bpm"])


def test_truncated_recording_analysed_with_limitation(tmp_path):
    sig, _ = synth_ecg(duration=60, seed=6)
    p = tmp_path / "t.edf"; write_edf(p, sig, 250, ["ECG"])
    p.write_bytes(p.read_bytes()[: 256 * 2 + 250 * 2 * 35])
    r = analyze_file(str(p), "cardio", n_boot=30)
    assert r.file.state is FileState.INCOMPLETE and any("truncated" in l for l in r.limitations)
    assert par(r, "duration").value == pytest.approx(35, abs=1)


def test_corrupted_file_refused_honestly(tmp_path):
    p = tmp_path / "bad.edf"; p.write_bytes(b"0       " + b"\x01" * 400)
    with pytest.raises(AnalysisRefused) as e:
        analyze_file(str(p), "cardio")
    assert e.value.probe.state is FileState.CORRUPTED


# ---- periodic non-cardiac signals must not be mistaken for an ECG ----------------------------------
@pytest.mark.parametrize("kind", ["sine_10hz", "sine_7hz", "square_1.2hz"])
def test_periodic_non_cardiac_signals_are_not_called_cardiac(tmp_path, kind):
    fs, n = 250, 250 * 30
    t = np.arange(n) / fs
    rng = np.random.default_rng(1)
    sig = {"sine_10hz": np.sin(2 * np.pi * 10 * t), "sine_7hz": np.sin(2 * np.pi * 7 * t),
           "square_1.2hz": np.sign(np.sin(2 * np.pi * 1.2 * t))}[kind] + rng.normal(0, 0.05, n)
    r = run(tmp_path, sig)
    assert par(r, "hr_mean").status is S.UNKNOWN and par(r, "qrs_duration").status is S.UNKNOWN
    assert [f.id for f in r.findings] == ["cardio.f_no_pattern"]
    assert any("not QRS-like" in l for l in r.limitations)


def test_moderate_noise_flags_possible_detection_errors(tmp_path):
    sig, _ = synth_ecg(fs=250, duration=30, noise_mv=0.25, seed=2)
    r = run(tmp_path, sig)
    h = par(r, "hr_mean")
    if h.status is S.ESTIMATED:
        assert "low_beat_consistency_detection_errors_possible" in h.quality_flags
        assert any("not covered by the stated intervals" in l for l in r.limitations)


def test_mains_interference_on_real_ecg_is_removed_not_fatal(tmp_path):
    fs = 250
    sig, t = synth_ecg(fs=fs, duration=40, hr=66, seed=7)
    sig = sig + 0.8 * np.sin(2 * np.pi * 50 * np.arange(len(sig)) / fs)
    r = run(tmp_path, sig)
    assert inside(par(r, "hr_mean"), t["hr_bpm"]) and any("mains" in f for f in par(r, "hr_mean").quality_flags)
