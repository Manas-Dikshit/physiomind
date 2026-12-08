import numpy as np
import pytest

from physiomind.core.schema import EvidenceStatus as S, FileState, Result
from physiomind.engine import AnalysisRefused, analyze_file
from tests.fixtures.synth import (EEG_BANDS, synth_bursts, synth_coherent, synth_eeg_1f, synth_eeg_multi, synth_ecg, write_csv, write_edf)

LAB4 = ["Fp1", "Fp2", "C3", "O1"]
LAB10 = ["Fp1", "Fp2", "F3", "F4", "C3", "C4", "P3", "P4", "O1", "O2"]
NB = 100


def run(tmp_path, data, fs=256, labels=None, dim="uV", name="e.edf", n_boot=NB, seed=0):
    data = np.atleast_2d(data)
    labels = labels or [f"E{i}" for i in range(data.shape[0])]
    p = tmp_path / name
    write_edf(p, data, fs, labels, dim=dim)
    return analyze_file(str(p), "neuro", n_boot=n_boot, seed=seed)


def par(r, pid):
    return next(p for p in r.parameters if p.id == f"neuro.{pid}")


def inside(p, truth):
    return p.interval.low <= truth <= p.interval.high


# ---- AC3: known-truth EEG recovered within declared uncertainty -------------------------------------------
@pytest.mark.parametrize("sines,noise,fs", [(((2.5, 10.0), (10.0, 20.0), (20.0, 6.0)), 5.0, 256), (((9.3, 15.0), (22.0, 5.0)), 8.0, 256),
                                            (((10.0, 20.0),), 5.0, 128), (((6.5, 12.0), (11.0, 18.0)), 4.0, 512)])
def test_dominant_frequency_and_band_powers_within_interval(tmp_path, sines, noise, fs):
    data, tr = synth_eeg_multi(fs=fs, duration=90, sines=sines, noise_uv=noise, n_ch=4, seed=3)
    r = run(tmp_path, data, fs, LAB4)
    f_true = max(sines, key=lambda s: s[1])[0]
    d = par(r, "dominant_frequency")
    assert d.status is S.ESTIMATED and inside(d, f_true), (d.value, d.interval, f_true)
    for b in EEG_BANDS:
        assert inside(par(r, f"band_power_{b}"), tr["abs"][b]), (b, par(r, f"band_power_{b}").value, par(r, f"band_power_{b}").interval, tr["abs"][b])
        assert inside(par(r, f"relative_power_{b}"), tr["rel"][b]), b
    assert par(r, "band_power_alpha").unit == "uV^2" and par(r, "sampling_rate").value == fs


def test_interval_calibration_band_power_and_frequency(tmp_path):
    hits = {"abs": 0, "rel": 0, "f": 0}; n = nf = 0
    for seed in range(45):
        kw = [dict(), dict(sines=((9.3, 15.0), (22.0, 5.0)), noise_uv=8.0), dict(noise_uv=3.0, sines=((6.0, 12.0), (11.0, 18.0)))][seed % 3]
        data, tr = synth_eeg_multi(duration=90, n_ch=4, seed=200 + seed, **kw)
        r = run(tmp_path, data, 256, LAB4, name=f"c{seed}.edf", n_boot=NB, seed=seed)
        for b in EEG_BANDS:
            n += 1
            hits["abs"] += inside(par(r, f"band_power_{b}"), tr["abs"][b]); hits["rel"] += inside(par(r, f"relative_power_{b}"), tr["rel"][b])
        ft = max(kw.get("sines", ((10.0, 20.0),)), key=lambda s: s[1])[0]
        hits["f"] += inside(par(r, "dominant_frequency"), ft); nf += 1
    cov = {"abs": hits["abs"] / n, "rel": hits["rel"] / n, "f": hits["f"] / nf}
    print("neuro interval coverage", cov)
    assert min(cov.values()) >= 0.90


def test_amplitude_rms_within_interval(tmp_path):
    data, tr = synth_eeg_multi(duration=90, n_ch=4, seed=5)
    r = run(tmp_path, data, 256, LAB4)
    rms_true = float(np.sqrt(sum(tr["abs"].values())))
    p = par(r, "rms_amplitude_1_45hz")
    assert inside(p, rms_true) and p.identifiability.value == "coupled" and p.unit == "uV"
    assert par(r, "band_power_alpha").identifiability.value == "coupled" and par(r, "relative_power_alpha").identifiability.value == "identifiable"


@pytest.mark.parametrize("expo", [1.0, 1.5, 2.0])
def test_aperiodic_exponent_and_aperiodic_only_spectrum(tmp_path, expo):
    data, _ = synth_eeg_1f(duration=120, exponent=expo, n_ch=2, seed=4)
    r = run(tmp_path, data, 256, ["Cz", "Pz"])
    e = par(r, "aperiodic_exponent")
    assert inside(e, expo), (e.value, e.interval)
    assert par(r, "dominant_frequency").status is S.UNKNOWN and "no_stable_oscillatory_peak" in par(r, "band_power_alpha").quality_flags
    assert any("cannot be told apart from non-neural" in l for l in r.limitations)


# ---- bursts -----------------------------------------------------------------------------------------------------
def test_burst_timing_and_finding(tmp_path):
    data, tr = synth_bursts(duration=120, seed=2)
    r = run(tmp_path, data, 256, ["Cz", "C3", "C4"])
    on = par(r, "burst_onsets_alpha").value
    assert len(on) == 4 and all(abs(a - b) < 0.25 for a, b in zip(on, tr["onsets"]))
    assert abs(par(r, "burst_median_duration_alpha").value - 1.0) < 0.25
    assert par(r, "burst_rate_theta").value == 0 and par(r, "burst_onsets_theta").status is S.UNKNOWN
    f = next(x for x in r.findings if x.id == "neuro.f_bursts_alpha")
    assert f.status is S.ESTIMATED and "muscle-like" in " ".join(c.basis for c in f.criteria)


# ---- channel relationships ----------------------------------------------------------------------------------------
def test_coherence_calibration():
    from physiomind.neuro.connectivity import coherence_bands, cross_spectra
    from physiomind.neuro.prep import prepare_eeg
    from physiomind.neuro.spectra import spectra
    from physiomind.probe.readers.types import Channel
    rng = np.random.default_rng(0)
    hits = n = 0
    for seed in range(30):
        d, tr = synth_coherent(duration=60, seed=seed, n_ch=3, src_rms=6.0 + seed % 4, noise_rms=5.0)
        pr = prepare_eeg([Channel(f"C{i}", 256.0, "uV", d[i]) for i in range(3)], 60.0)
        f, X, P = spectra(pr.segments(), 256.0)
        r = coherence_bands(cross_spectra(X, f, pr.labels), rng, 100)["alpha"]
        s2 = (6.0 + seed % 4) ** 2 / 9.0; N = 25.0 / 128
        truth = (s2 / (s2 + N)) ** 2
        n += 1; hits += r["coh_ci"][0] <= truth <= r["coh_ci"][1]
    print("coherence coverage", hits / n)
    assert hits / n >= 0.90


def test_imaginary_coherence_separates_lag_from_zero_lag_mixing(tmp_path):
    a, _ = synth_coherent(duration=60, seed=1, n_ch=2, lag_s=0.0, noise_rms=2.0, band=(9.0, 11.0), src_rms=8.0)
    b, _ = synth_coherent(duration=60, seed=1, n_ch=2, lag_s=0.025, noise_rms=2.0, band=(9.0, 11.0), src_rms=8.0)
    ra, rb = run(tmp_path, a, 256, ["O1", "O2"], name="a.edf"), run(tmp_path, b, 256, ["O1", "O2"], name="b.edf")
    assert par(ra, "mean_coherence_alpha").value > 0.3 and par(rb, "mean_coherence_alpha").value > 0.3    # coherent bins are 2 of the 5 Hz of the alpha band
    assert par(ra, "mean_abs_imag_coherence_alpha").value < 0.1 and par(rb, "mean_abs_imag_coherence_alpha").value > 0.25
    assert "volume_conduction_and_reference_confound" in par(ra, "mean_coherence_alpha").quality_flags
    assert par(ra, "mean_coherence_alpha").identifiability.value == "weakly_constrained"


def test_independent_channels_have_near_zero_bias_corrected_coherence(tmp_path):
    data, _ = synth_eeg_multi(duration=90, sines=((10.0, 15.0),), n_ch=3, seed=9)   # sinusoid phases are random per channel
    r = run(tmp_path, data, 256, ["Cz", "C3", "C4"])
    assert par(r, "mean_coherence_beta").value < 0.05 and par(r, "mean_coherence_gamma").value < 0.05


# ---- AC4: noise-only ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["white", "mains_only", "constant"])
def test_noise_only_yields_no_neural_claims(tmp_path, kind):
    rng = np.random.default_rng(4)
    n = 256 * 60
    t = np.arange(n) / 256
    data = {"white": rng.normal(0, 10, (4, n)), "mains_only": np.stack([30 * np.sin(2 * np.pi * 50 * t + k) + rng.normal(0, 1, n) for k in range(4)]),
            "constant": np.full((2, n), 5.0) + rng.normal(0, 1e-9, (2, n))}[kind]
    labels = ["Fp1", "Fp2", "C3", "C4"][: data.shape[0]]
    try:
        r = run(tmp_path, data, 256, labels)
    except AnalysisRefused:
        return                                    # an honest refusal is also acceptable for degenerate files
    derived = [p for p in r.parameters if p.id.split(".")[1] not in ("n_channels", "sampling_rate", "duration", "missing_sample_fraction", "voltage_scale_to_uv", "voltage_range_uv")]
    assert all(p.status is S.UNKNOWN for p in derived), [p.id for p in derived if p.status is not S.UNKNOWN]
    assert [f.id for f in r.findings] == ["neuro.f_no_pattern"]


def test_pure_sinusoid_with_flat_floor_is_reported_with_a_warning(tmp_path):
    t = np.arange(256 * 60) / 256
    data = np.stack([20 * np.sin(2 * np.pi * 10 * t + k) + np.random.default_rng(k).normal(0, 1, len(t)) for k in range(3)])
    r = run(tmp_path, data, 256, ["Cz", "C3", "C4"])
    assert inside(par(r, "dominant_frequency"), 10.0) and "flat_background_spectrum" in par(r, "dominant_frequency").quality_flags
    assert any("non-neural source cannot be excluded" in l for l in r.limitations)


# ---- AC7: minimal recordings ------------------------------------------------------------------------------------------------
def test_minimal_recording_returns_only_supportable_parameters(tmp_path):
    t = np.arange(128 * 12) / 128
    x = 20 * np.sin(2 * np.pi * 10 * t) + np.random.default_rng(0).normal(0, 5, len(t))
    r = run(tmp_path, x, 128, ["Cz"])
    assert inside(par(r, "dominant_frequency"), 10.0)
    for pid in ("band_power_alpha", "relative_power_alpha", "mean_coherence_alpha", "rms_amplitude_1_45hz"):
        assert par(r, pid).status is S.UNKNOWN
    assert "30" in par(r, "band_power_alpha").limitations[0]
    for pid in ("source_locations", "source_orientations", "skull_conductivity"):
        assert par(r, pid).status is S.UNKNOWN
    assert "neuro.source_locations" in r.inverse.unidentifiable and "neuro.skull_conductivity" in r.inverse.coupled


def test_low_sampling_rate_limits_band_power_but_not_frequency(tmp_path):
    t = np.arange(64 * 60) / 64
    data = np.stack([20 * np.sin(2 * np.pi * 10 * t + k) + np.random.default_rng(k).normal(0, 6, len(t)) for k in range(2)])
    r = run(tmp_path, data, 64, ["Cz", "Pz"])
    assert inside(par(r, "dominant_frequency"), 10.0) and par(r, "band_power_gamma").status is S.UNKNOWN and "100" in par(r, "band_power_gamma").limitations[0]


def test_too_short_recording_is_refused(tmp_path):
    t = np.arange(256 * 6) / 256
    with pytest.raises(AnalysisRefused) as e:
        run(tmp_path, np.sin(2 * np.pi * 10 * t) * 20, 256, ["Cz"])
    assert e.value.probe.state is FileState.INSUFFICIENT


# ---- quality control -------------------------------------------------------------------------------------------------------------
def test_flat_channel_excluded_and_artefact_windows_rejected(tmp_path):
    data, tr = synth_eeg_multi(duration=90, n_ch=4, seed=6)
    data[1] = 0.0                                              # disconnected electrode
    data[2, 256 * 30:256 * 33] += 900.0 * np.hanning(256 * 3)      # large artefact burst
    r = run(tmp_path, data, 256, LAB4)
    assert par(r, "n_channels_used").value == 3 and any("Fp2 was excluded" in l and "flat" in l for l in r.limitations)
    assert par(r, "artefact_window_fraction").value > 0 and "artefact_windows_rejected" in par(r, "dominant_frequency").quality_flags
    assert inside(par(r, "dominant_frequency"), 10.0) and inside(par(r, "band_power_alpha"), tr["abs"]["alpha"])


def test_mains_interference_is_removed_not_fatal(tmp_path):
    data, tr = synth_eeg_multi(duration=90, n_ch=4, seed=7)
    t = np.arange(data.shape[1]) / 256
    r = run(tmp_path, data + 60 * np.sin(2 * np.pi * 50 * t), 256, LAB4)
    assert inside(par(r, "dominant_frequency"), 10.0) and inside(par(r, "band_power_alpha"), tr["abs"]["alpha"])
    assert any("mains" in f for f in par(r, "dominant_frequency").quality_flags) and any("50 Hz mains" in l for l in r.limitations)


def test_units_are_converted_and_undeclared_units_are_not_guessed(tmp_path):
    data, tr = synth_eeg_multi(duration=90, n_ch=4, seed=8)
    a = run(tmp_path, data / 1000.0, 256, LAB4, dim="mV", name="mv.edf")
    assert inside(par(a, "band_power_alpha"), tr["abs"]["alpha"]) and par(a, "voltage_scale_to_uv").value == 1000.0
    b = run(tmp_path, data, 256, LAB4, dim="", name="nounit.edf")
    assert par(b, "band_power_alpha").unit is None and par(b, "voltage_scale_to_uv").status is S.UNKNOWN
    assert "voltage_unit_undeclared" in par(b, "band_power_alpha").quality_flags and any("declares no recognisable voltage unit" in l for l in b.limitations)
    assert inside(par(b, "relative_power_alpha"), tr["rel"]["alpha"])


# ---- spatial and dynamic findings -------------------------------------------------------------------------------------------------
def test_posterior_anterior_alpha_ratio(tmp_path):
    gains = [1, 1, 1, 1, 1, 1, 1.5, 1.5, 2, 2]
    data, tr = synth_eeg_multi(duration=120, sines=((10.0, 15.0),), n_ch=10, seed=3, gains=gains)
    r = run(tmp_path, data, 256, LAB10)
    N = 25.0 * 5 / 128
    pw = lambda g: g ** 2 * 15.0 ** 2 / 2 + N
    truth = np.mean([pw(g) for g in (1.5, 1.5, 2, 2)]) / np.mean([pw(1), pw(1), pw(1), pw(1)])   # posterior O1,O2,P3,P4 vs anterior Fp1,Fp2,F3,F4
    p = par(r, "alpha_posterior_anterior_ratio")
    assert inside(p, truth) and p.identifiability.value == "weakly_constrained"
    assert len(par(r, "relative_alpha_power_by_channel").value) == 10


def test_spatial_focus_finding(tmp_path):
    gains = [1] * 8 + [5, 1]
    data, _ = synth_eeg_multi(duration=120, sines=((10.0, 8.0),), n_ch=10, seed=4, gains=gains)
    r = run(tmp_path, data, 256, LAB10)
    f = next(x for x in r.findings if x.id == "neuro.f_spatial_focus")
    assert "O1" in f.description and "does not locate a source" in f.description and not f.is_clinical_claim


def test_spectral_change_finding_with_unknown_criteria_neutral(tmp_path):
    a, _ = synth_eeg_multi(duration=60, sines=((10.0, 25.0),), n_ch=4, seed=1)
    b, _ = synth_eeg_multi(duration=60, sines=((10.0, 5.0),), n_ch=4, seed=2)
    r = run(tmp_path, np.concatenate([a, b], axis=1), 256, LAB4)
    f = next(x for x in r.findings if x.id == "neuro.f_spectral_change")
    assert "alpha" in f.title and f.score_coverage == pytest.approx(0.60) and "low_coverage" not in f.flags
    assert "repeatability" in f.rank_explanation


def test_synchrony_change_finding(tmp_path):
    a, _ = synth_coherent(duration=60, seed=1, n_ch=3, noise_rms=3.0)
    b = np.random.default_rng(5).normal(0, 6, a.shape)
    b += np.stack([np.sin(2 * np.pi * 10 * np.arange(a.shape[1]) / 256 + k * 2.0) * 8 for k in range(3)])   # same spectrum, no shared phase relation
    r = run(tmp_path, np.concatenate([a, b], axis=1), 256, ["C3", "Cz", "C4"])
    assert any(x.id == "neuro.f_synchrony_change" for x in r.findings)


def test_persistent_oscillation_finding_is_descriptive_and_ranked(tmp_path):
    data, _ = synth_eeg_multi(duration=90, n_ch=4, seed=2)
    r = run(tmp_path, data, 256, LAB4)
    f = next(x for x in r.findings if x.id == "neuro.f_persistent_oscillation")
    assert "non-neural periodic source" in " ".join(f.alternatives) and f.rank == 1 and not f.is_clinical_claim
    assert next(c for c in f.criteria if c.criterion == "plausibility").score == pytest.approx(1.0)
    assert "Rank 1 of" in f.rank_explanation


# ---- whole-result guarantees and AC5/6 through the engine ------------------------------------------------------------------------------
def test_result_valid_serialisable_deterministic(tmp_path):
    data, _ = synth_eeg_multi(duration=60, n_ch=4, seed=3)
    a, b = run(tmp_path, data, 256, LAB4, name="a.edf", seed=2), run(tmp_path, data, 256, LAB4, name="b.edf", seed=2)
    assert Result.model_validate_json(a.model_dump_json()) == a
    assert [p.model_dump() for p in a.parameters] == [p.model_dump() for p in b.parameters]
    assert all(p.unknown_when for p in a.parameters) and [f.rank for f in a.findings] == list(range(1, len(a.findings) + 1))


def test_edf_renamed_csv_truncated_and_wrong_domain(tmp_path):
    data, tr = synth_eeg_multi(duration=60, n_ch=4, seed=4)
    p = tmp_path / "eeg.csv"
    write_edf(p, data, 256, LAB4, dim="uV", plus=True)
    r = analyze_file(str(p), "neuro", n_boot=60)
    assert r.file.detected_format == "edf+" and r.file.extension_mismatch and inside(par(r, "dominant_frequency"), 10.0)
    raw = p.read_bytes()
    q = tmp_path / "cut.edf"; q.write_bytes(raw[: len(raw) * 3 // 4])
    r2 = analyze_file(str(q), "neuro", n_boot=60)
    assert r2.file.state is FileState.INCOMPLETE and any("truncated" in l for l in r2.limitations)
    ecg, _ = synth_ecg(duration=40)
    e = tmp_path / "ecg.edf"; write_edf(e, ecg, 250, ["ECG"])
    with pytest.raises(AnalysisRefused) as ex:
        analyze_file(str(e), "neuro")
    assert ex.value.probe.domain_match == "wrong_domain"


def test_csv_eeg_with_time_column(tmp_path):
    data, tr = synth_eeg_multi(duration=60, n_ch=2, seed=5)
    p = tmp_path / "eeg.txt"
    write_csv(p, {"time_s": np.arange(data.shape[1]) / 256, "Cz (uV)": data[0], "Pz (uV)": data[1]})
    r = analyze_file(str(p), "neuro", n_boot=60)
    assert inside(par(r, "dominant_frequency"), 10.0) and par(r, "band_power_alpha").unit == "uV^2"


def test_many_channels_use_a_bounded_subset_for_pairs(tmp_path):
    data, _ = synth_eeg_multi(duration=40, n_ch=30, seed=6)
    r = run(tmp_path, data, 256, [f"E{i}" for i in range(30)], n_boot=40)
    assert any("evenly spaced" in l for l in r.limitations) and par(r, "mean_coherence_alpha").status is S.ESTIMATED
