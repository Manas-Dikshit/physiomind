import numpy as np
import pytest

from physiomind.core.schema import EvidenceStatus as S, FileState, Result
from physiomind.engine import AnalysisRefused, analyze_file
from tests.fixtures.synth import synth_forced, synth_tidal, write_csv, write_edf

NORMAL = dict()
OBSTRUCT = dict(w=0.75, tau1=0.3, tau2=1.6, pef=7.0)


def run(tmp_path, cols, name="r.csv", seed=0, units=("L/s", "L", "cmH2O")):
    p = tmp_path / name
    names = {"flow": f"Flow ({units[0]})" if units[0] else "Flow", "vol": f"Volume ({units[1]})" if units[1] else "Volume",
             "pres": f"Pressure ({units[2]})" if units[2] else "Pressure"}
    write_csv(p, {"time_s": cols["t"], **{names[k]: v for k, v in cols.items() if k != "t"}})
    return analyze_file(str(p), "pulmo", seed=seed)


def par(r, pid):
    return next(p for p in r.parameters if p.id == f"pulmo.{pid}")


def inside(p, truth):
    return p.interval.low <= truth <= p.interval.high


# ---- AC2: known-truth forced spirometry within declared uncertainty --------------------------------
@pytest.mark.parametrize("kw", [NORMAL, OBSTRUCT, dict(offset=0.01, noise=0.03, pef=6.0, tau1=0.7), dict(fs=50, noise=0.04), dict(fs=200, tau1=0.9)])
def test_forced_parameters_within_interval(tmp_path, kw):
    fs = kw.get("fs", 100)
    f, t, tr, v = synth_forced(seed=3, insp=True, **kw)
    r = run(tmp_path, dict(t=t, flow=f, vol=v))
    T = tr[0]
    for k in ("fvc", "fev1", "fev1_fvc", "fef25_75", "fef50", "pef", "pif"):
        assert inside(par(r, k), T[k]), (k, par(r, k).value, par(r, k).interval, T[k])
    assert par(r, "pef").status is S.MEASURED and par(r, "fvc").status is S.ESTIMATED
    assert par(r, "fvc").unit == "L" and par(r, "pef").unit == "L/s"


def test_interval_calibration_forced():
    """FVC/FEV1 intervals must cover the analytic truth in >= 90% of seeded realisations (target 95%)."""
    from physiomind.pulmo.forced import analyze_forced
    from physiomind.pulmo.signals import cumtrapz, quiet_window
    hits = {"fvc": 0, "fev1": 0}; n = 0
    for seed in range(40):
        for kw in (NORMAL, OBSTRUCT, dict(offset=0.01, noise=0.03, pef=6.0, tau1=0.7), dict(fs=50, noise=0.04)):
            fs = kw.get("fs", 100)
            f, t, tr, v = synth_forced(seed=seed, **kw)
            q = quiet_window(f, fs)
            fc = f - q[0]
            m = analyze_forced(fc, cumtrapz(fc, fs), fs, True, q)[0]
            n += 1
            for k in hits:
                lo, hi = m.ranges[k]
                fl = m.floors.get(k, 0)
                hits[k] += lo - fl <= tr[0][k] <= hi + fl + m.floors.get(k + "_up", 0)
    cov = {k: v / n for k, v in hits.items()}
    print("forced interval coverage", cov)
    assert min(cov.values()) >= 0.90


def test_flow_only_file_integrates_volume(tmp_path):
    f, t, tr, v = synth_forced(seed=1)
    r = run(tmp_path, dict(t=t, flow=f))
    assert inside(par(r, "fvc"), tr[0]["fvc"]) and inside(par(r, "fev1"), tr[0]["fev1"])
    assert any("integrated" in a for a in par(r, "fvc").evidence[0].assumptions)


def test_volume_only_file_derives_flow(tmp_path):
    f, t, tr, v = synth_forced(seed=1, noise=0.0)
    vn = v + np.random.default_rng(0).normal(0, 0.002, len(v))
    r = run(tmp_path, dict(t=t, vol=vn))
    assert inside(par(r, "fvc"), tr[0]["fvc"]) and inside(par(r, "fev1"), tr[0]["fev1"])
    assert par(r, "pef").status is S.ESTIMATED and abs(par(r, "pef").value - 8.0) < 0.6
    assert any("differentiating" in l for l in r.limitations)


def test_expiration_negative_convention_gives_same_result(tmp_path):
    f, t, tr, v = synth_forced(seed=2, insp=True)
    a = run(tmp_path, dict(t=t, flow=f, vol=v), name="a.csv")
    b = run(tmp_path, dict(t=t, flow=-f, vol=-v), name="b.csv")
    for k in ("fvc", "fev1", "pef", "pif"):
        assert par(b, k).value == pytest.approx(par(a, k).value, rel=1e-6)
    assert "expiratory_polarity_inferred" in par(b, "fvc").quality_flags


def test_units_are_converted_and_undeclared_units_are_not_guessed(tmp_path):
    f, t, tr, v = synth_forced(seed=4, insp=True)
    a = run(tmp_path, dict(t=t, flow=f * 60, vol=v * 1000), name="a.csv", units=("L/min", "mL", None))
    assert par(a, "fvc").value == pytest.approx(tr[0]["fvc"], rel=0.02) and par(a, "fvc").unit == "L"
    b = run(tmp_path, dict(t=t, flow=f, vol=v), name="b.csv", units=(None, None, None))
    assert par(b, "fvc").unit is None and "flow_unit_undeclared" in par(b, "fvc").quality_flags
    assert par(b, "fev1_fvc").status is S.ESTIMATED and inside(par(b, "fev1_fvc"), tr[0]["fev1_fvc"])
    assert any("does not declare" in l for l in b.limitations)


def test_missing_pre_onset_baseline_is_flagged(tmp_path):
    f, t, tr, v = synth_forced(seed=5, t_on=0.12)
    r = run(tmp_path, dict(t=t, flow=f))
    assert "baseline_offset_unverified" in par(r, "fvc").quality_flags
    assert any("NOT verified" in a for a in par(r, "fvc").evidence[0].assumptions)


def test_early_termination_is_reported_and_flagged(tmp_path):
    f, t, tr, v = synth_forced(seed=6, tau1=1.5, t_exp=3.2, tail=4.0)
    r = run(tmp_path, dict(t=t, flow=f))
    assert "abrupt_end_of_expiration" in par(r, "fvc").quality_flags or "no_volume_plateau" in par(r, "fvc").quality_flags
    assert any(x.id == "pulmo.f_no_plateau" for x in r.findings)
    assert "underestimated" in par(r, "fvc").limitations[0].lower()


def test_multiple_manoeuvres_report_best_and_repeatability(tmp_path):
    f, t, tr, v = synth_forced(seed=7, n_blow=3, blow_scale=[0.9, 1.0, 0.97], insp=True)
    r = run(tmp_path, dict(t=t, flow=f, vol=v))
    assert par(r, "manoeuvre_count").value == 3
    best = max(tr, key=lambda b: b["fvc"] + b["fev1"])
    assert inside(par(r, "fvc"), best["fvc"])
    assert par(r, "fvc_repeatability").value == pytest.approx(sorted([b["fvc"] for b in tr])[-1] - sorted([b["fvc"] for b in tr])[-2], abs=0.05)


def test_concavity_finding_only_for_scooped_curve(tmp_path):
    f, t, tr, v = synth_forced(seed=1, **OBSTRUCT)
    assert any(x.id == "pulmo.f_concave_limb" for x in run(tmp_path, dict(t=t, flow=f), name="o.csv").findings)
    f, t, tr, v = synth_forced(seed=1)
    assert not any(x.id == "pulmo.f_concave_limb" for x in run(tmp_path, dict(t=t, flow=f), name="n.csv").findings)


# ---- tidal breathing ----------------------------------------------------------------------------
def test_tidal_parameters_within_interval(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=1, cv_period=0.05)
    r = run(tmp_path, dict(t=t, flow=f, vol=v))
    assert inside(par(r, "respiratory_rate"), tr["rate"]) and inside(par(r, "tidal_volume"), tr["vt"])
    assert inside(par(r, "inspiratory_duration"), tr["ti"]) and inside(par(r, "expiratory_duration"), tr["te"])
    assert abs(par(r, "cycle_count").value - tr["n_cycles"]) <= 1


def test_tidal_polarity_inferred_from_timing_and_flagged(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=2, sign=-1)
    r = run(tmp_path, dict(t=t, flow=f))
    assert inside(par(r, "inspiratory_duration"), tr["ti"]) and "polarity_inferred" in par(r, "inspiratory_duration").quality_flags


def test_symmetric_breathing_leaves_inspiratory_phase_unknown(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=3, insp_frac=0.5)
    r = run(tmp_path, dict(t=t, flow=f))
    assert par(r, "inspiratory_duration").status is S.UNKNOWN and par(r, "respiratory_rate").status is S.ESTIMATED


def test_variable_period_finding(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=4, cv_period=0.4, duration=240, rate=12)
    r = run(tmp_path, dict(t=t, flow=f, vol=v))
    assert any(x.id == "pulmo.f_period_variability" and not x.is_clinical_claim for x in r.findings)


# ---- mechanics: pressure-flow --------------------------------------------------------------------
def test_mechanics_known_truth_with_measured_volume(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=1, resistance=10.0, compliance=0.05, duration=60)
    r = run(tmp_path, dict(t=t, flow=f, vol=v, pres=p))
    R, C = par(r, "airway_resistance"), par(r, "respiratory_compliance")
    assert inside(R, 10.0) and inside(C, 0.05) and R.unit == "cmH2O/(L/s)"
    assert any("passive ventilation" in a for a in R.evidence[0].assumptions)


def test_mechanics_calibration_and_integrated_volume():
    from physiomind.pulmo.mechanics import fit_mechanics
    for use_vol, name in ((True, "measured"), (False, "integrated")):
        hits = n = 0
        for seed in range(50):
            f, v, p, t, tr = synth_tidal(seed=seed, resistance=8.0 + seed % 5, compliance=0.04 + 0.005 * (seed % 4), duration=60)
            m = fit_mechanics(f, v if use_vol else None, p, 50)
            n += 1
            hits += m["R"][1] <= tr["R"] <= m["R"][2] and m["C"][1] <= tr["C"] <= m["C"][2]
        print(f"mechanics coverage ({name} volume): {hits / n:.2f}")
        assert hits / n >= 0.90


def test_mechanics_flow_sign_and_pressure_units(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=2, resistance=10.0, compliance=0.05, duration=60)
    r = run(tmp_path, dict(t=t, flow=-f, vol=-v, pres=p / 1.01972), units=("L/s", "L", "hPa"))   # expiration-positive, hPa
    R = par(r, "airway_resistance")
    assert inside(R, 10.0) and "flow_sign_convention_inferred_from_pressure" in R.quality_flags
    r2 = run(tmp_path, dict(t=t, flow=f, vol=v, pres=p * 98.0665), units=("L/s", "L", "Pa"), name="pa.csv")
    assert inside(par(r2, "airway_resistance"), 10.0)


def test_mechanics_unknown_when_not_identifiable(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=1, duration=60)
    r = run(tmp_path, dict(t=t, flow=f, vol=v))
    R = par(r, "airway_resistance")
    assert R.status is S.UNKNOWN and "pressure channel" in R.limitations[0] and R.id in r.inverse.unidentifiable


def test_collinear_volume_and_flow_are_reported_as_coupled():
    """Exhalation-only data (single exponential): V and flow are collinear, so R and C are not separable."""
    from physiomind.pulmo.mechanics import COUPLING_MAX, fit_mechanics
    t = np.arange(0, 8, 0.02)
    V = 0.5 * np.exp(-t / 0.8)
    fl = np.gradient(V, 0.02)
    P = V / 0.05 + 10 * fl + 5 + np.random.default_rng(0).normal(0, 0.02, len(t))
    m = fit_mechanics(fl, V, P, 50)
    assert "fail" in m or abs(m["coupling"]) > COUPLING_MAX


def test_separable_when_inspiration_is_present(tmp_path):
    """With a rise phase volume and flow decorrelate, so R and C are identifiable (coupling reported, small)."""
    fs = 50
    t = np.arange(0, 120, 1 / fs)
    s = t % 5.0
    V = np.where(s < 1.2, 0.25 * (1 - np.cos(np.pi * s / 1.2)), 0.5 * np.exp(-(s - 1.2) / 0.9))
    fl = np.gradient(V, 1 / fs)
    P = V / 0.05 + 10 * fl + 5 + np.random.default_rng(0).normal(0, 0.02, len(t))
    r = run(tmp_path, dict(t=t, flow=fl + np.random.default_rng(1).normal(0, 0.005, len(t)), vol=V, pres=P))
    assert inside(par(r, "airway_resistance"), 10.0) and inside(par(r, "respiratory_compliance"), 0.05)
    assert par(r, "pressure_flow_coupling").value < 0.9


def test_mechanics_unknown_without_declared_units(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=1, resistance=10.0, compliance=0.05, duration=60)
    r = run(tmp_path, dict(t=t, flow=f, vol=v, pres=p), units=(None, None, None))
    assert par(r, "airway_resistance").status is S.UNKNOWN and "unit" in par(r, "airway_resistance").limitations[0]


# ---- AC4: noise-only ----------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["white", "pink", "brown", "constant"])
def test_noise_only_yields_no_respiratory_claims(tmp_path, kind):
    fs, n = 50, 50 * 90
    rng = np.random.default_rng(3)
    x = {"white": rng.normal(0, 0.5, n), "pink": np.convolve(rng.normal(0, 0.5, n + 20), np.ones(10) / 10, "same")[:n],
         "brown": np.cumsum(rng.normal(0, 0.05, n)), "constant": np.full(n, 0.2) + rng.normal(0, 1e-9, n)}[kind]
    r = run(tmp_path, dict(t=np.arange(n) / fs, flow=x))
    derived = [p for p in r.parameters if p.id.split(".")[1] not in ("n_channels", "sampling_rate", "duration", "missing_sample_fraction")]
    assert all(p.status is S.UNKNOWN for p in derived), [p.id for p in derived if p.status is not S.UNKNOWN]
    assert [f.id for f in r.findings] == ["pulmo.f_no_pattern"]


# ---- AC7: minimal recordings ------------------------------------------------------------------------------
def test_short_forced_recording_returns_only_forced_parameters(tmp_path):
    f, t, tr, v = synth_forced(seed=1, t_exp=8.0, tail=0.5)
    r = run(tmp_path, dict(t=t, flow=f))
    assert par(r, "fvc").status is S.ESTIMATED and par(r, "respiratory_rate").status is S.UNKNOWN
    assert par(r, "airway_resistance").status is S.UNKNOWN and par(r, "percent_predicted").status is S.UNKNOWN
    assert par(r, "residual_volume_tlc").status is S.UNKNOWN and par(r, "residual_volume_tlc").identifiability.value == "unidentifiable"


def test_too_short_recording_is_refused_as_insufficient(tmp_path):
    f, v, p, t, tr = synth_tidal(seed=1, duration=4)
    with pytest.raises(AnalysisRefused) as e:
        run(tmp_path, dict(t=t, flow=f))
    assert e.value.probe.state is FileState.INSUFFICIENT


# ---- whole-result guarantees and AC5/6 through the engine ---------------------------------------------------
def test_result_valid_serialisable_deterministic(tmp_path):
    f, t, tr, v = synth_forced(seed=8, insp=True, **OBSTRUCT)
    a = run(tmp_path, dict(t=t, flow=f, vol=v), name="a.csv", seed=1)
    b = run(tmp_path, dict(t=t, flow=f, vol=v), name="b.csv", seed=1)
    assert Result.model_validate_json(a.model_dump_json()) == a
    assert [p.model_dump() for p in a.parameters] == [p.model_dump() for p in b.parameters]
    assert all(p.unknown_when for p in a.parameters) and [x.rank for x in a.findings] == list(range(1, len(a.findings) + 1))


def test_edf_respiratory_renamed_and_truncated(tmp_path):
    f, t, tr, v = synth_forced(seed=9, insp=True, fs=100)
    p = tmp_path / "spiro.csv"
    write_edf(p, np.stack([f, v]), 100, ["Flow", "Volume"], dim="L/s")
    r = analyze_file(str(p), "pulmo")
    assert r.file.detected_format == "edf" and r.file.extension_mismatch and inside(par(r, "fvc"), tr[0]["fvc"])
    raw = p.read_bytes()
    q = tmp_path / "cut.edf"; q.write_bytes(raw[: len(raw) * 3 // 4])
    r2 = analyze_file(str(q), "pulmo")
    assert r2.file.state is FileState.INCOMPLETE and any("truncated" in l for l in r2.limitations)


def test_wrong_domain_is_refused(tmp_path):
    f, t, tr, v = synth_forced(seed=1)
    p = tmp_path / "x.csv"; write_csv(p, {"time_s": t, "Flow (L/s)": f})
    with pytest.raises(AnalysisRefused):
        analyze_file(str(p), "neuro")
