import os, shutil
import numpy as np
import pytest

from physiomind.core.schema import FileState as FS
from physiomind.probe import probe_file
from tests.fixtures.synth import noise, synth_ecg, synth_eeg, write_csv, write_edf


def P(path, domain="cardio", name=None):
    return probe_file(str(path), domain, "up_test", declared_name=name)


# ---- AC5: valid file, wrong extension, identified from content ----------------------------
def test_edf_with_csv_extension_identified_by_content(tmp_path):
    data, _ = synth_eeg(fs=256, duration=60, n_ch=4)
    p = tmp_path / "recording.csv"
    write_edf(p, data, 256, ["EEG Fp1", "EEG Fp2", "EEG C3", "EEG C4"], dim="uV", plus=True)
    o = P(p, "neuro")
    assert o.probe.detected_format == "edf+"
    assert o.probe.extension_mismatch and o.probe.declared_extension == ".csv"
    assert o.probe.detected_modality == "eeg" and o.probe.domain_match == "ok"
    assert o.probe.state == FS.VALID
    assert o.probe.summary.fs_hz == 256 and o.probe.summary.n_channels == 4
    assert o.probe.summary.duration_s == pytest.approx(60)


def test_csv_with_edf_extension_identified_by_content(tmp_path):
    sig, t = synth_ecg(fs=250, duration=30)
    p = tmp_path / "ecg.edf"
    write_csv(p, {"time_s": np.arange(len(sig)) / 250, "ECG (mV)": sig})
    o = P(p)
    assert o.probe.detected_format == "text-delimited" and o.probe.extension_mismatch
    assert o.probe.state == FS.VALID and o.probe.summary.fs_hz == pytest.approx(250)
    assert o.probe.summary.units == ["mV"] and o.probe.summary.channel_labels == ["ECG"]


def test_edf_values_round_trip(tmp_path):
    sig, _ = synth_ecg(fs=250, duration=12)
    p = tmp_path / "a.edf"
    write_edf(p, sig, 250, ["ECG"])
    o = P(p)
    got = o.channels[0].data[: len(sig)]
    assert np.max(np.abs(got - sig)) < 2e-3 * (sig.max() - sig.min())


def test_bdf_round_trip(tmp_path):
    data, _ = synth_eeg(fs=256, duration=12, n_ch=2)
    p = tmp_path / "a.bdf"
    write_edf(p, data, 256, ["Cz", "Pz"], dim="uV", bdf=True)
    o = P(p, "neuro")
    assert o.probe.detected_format == "bdf"
    assert np.max(np.abs(o.channels[0].data[:3072] - data[0])) < 1e-3 * np.ptp(data[0])


# ---- AC6: corrupted / incomplete / unsupported give honest failures -----------------------
def test_truncated_header_is_corrupted(tmp_path):
    p = tmp_path / "t.edf"
    write_edf(p, synth_ecg(duration=12)[0], 250, ["ECG"])
    raw = p.read_bytes()
    p.write_bytes(raw[:200])
    o = P(p)
    assert o.probe.state == FS.CORRUPTED and o.channels is None and o.probe.summary is None
    assert o.probe.issues[0].code == "truncated_header"


def test_truncated_data_is_incomplete_and_reports_what_survived(tmp_path):
    p = tmp_path / "t.edf"
    write_edf(p, synth_ecg(duration=30)[0], 250, ["ECG"])
    raw = p.read_bytes()
    p.write_bytes(raw[: len(raw) // 2])
    o = P(p)
    assert o.probe.state == FS.INCOMPLETE
    assert any(i.code == "truncated" for i in o.probe.issues)
    assert 10 < o.probe.summary.duration_s < 20


def test_garbage_header_field_is_corrupted(tmp_path):
    p = tmp_path / "g.edf"
    write_edf(p, synth_ecg(duration=12)[0], 250, ["ECG"])
    raw = bytearray(p.read_bytes())
    raw[236:244] = b"XXXXXXXX"
    p.write_bytes(bytes(raw))
    o = P(p)
    assert o.probe.state == FS.CORRUPTED and o.probe.issues[0].code == "bad_header_field"


def test_random_bytes_declared_as_signal_is_corrupted_else_unsupported(tmp_path):
    rnd = np.random.default_rng(1).integers(1, 256, 5000, dtype=np.uint8).tobytes()
    a, b = tmp_path / "x.edf", tmp_path / "x.bin"
    a.write_bytes(rnd); b.write_bytes(rnd)
    assert P(a).probe.state == FS.CORRUPTED
    assert P(b).probe.state == FS.UNSUPPORTED


def test_empty_file(tmp_path):
    p = tmp_path / "e.csv"; p.write_bytes(b"")
    assert P(p).probe.state == FS.CORRUPTED


def test_csv_with_mostly_garbage_rows_is_corrupted(tmp_path):
    lines = ["time_s,ECG"] + [f"{i/250:.4f},{'abc' if i % 3 == 0 else '0.1'}" for i in range(600)]
    p = tmp_path / "bad.csv"; p.write_text("\n".join(lines))
    o = P(p)
    assert o.probe.state == FS.CORRUPTED and o.probe.issues[0].code == "malformed_rows"


def test_images_rejected(tmp_path):
    for magic, name in [(b"\x89PNG\r\n\x1a\n" + b"0" * 100, "a.png"), (b"\xff\xd8\xff\xe0" + b"0" * 100, "a.jpg"), (b"%PDF-1.7" + b"0" * 100, "scan.pdf")]:
        p = tmp_path / name; p.write_bytes(magic)
        o = P(p)
        assert o.probe.state == FS.UNSUPPORTED and o.probe.issues[0].code == "image_input"
    p = tmp_path / "ct.dcm"; p.write_bytes(b"\0" * 128 + b"DICM" + b"\0" * 100)
    assert P(p).probe.issues[0].code == "image_input"


def test_wfdb_header_alone_is_incomplete(tmp_path):
    p = tmp_path / "100.hea"
    p.write_text("100 2 360 650000\n100.dat 212 200 11 1024 995 -22131 0 MLII\n100.dat 212 200 11 1024 1011 20052 0 V5\n")
    o = P(p)
    assert o.probe.detected_format == "wfdb-header" and o.probe.state == FS.INCOMPLETE


# ---- domain handling -----------------------------------------------------------------------
def test_wrong_domain_is_flagged(tmp_path):
    data, _ = synth_eeg(fs=256, duration=30)
    p = tmp_path / "e.edf"; write_edf(p, data, 256, ["Fp1", "Fp2", "C3", "C4"], dim="uV")
    o = P(p, "cardio")
    assert o.probe.domain_match == "wrong_domain" and o.probe.state == FS.UNSUPPORTED


# ---- AC7 groundwork: minimal recordings return only supportable capabilities --------------
def test_short_single_lead_ecg_supports_only_what_it_can(tmp_path):
    p = tmp_path / "m.edf"; write_edf(p, synth_ecg(fs=250, duration=12)[0], 250, ["ECG"])
    caps = {c.capability: c for c in P(p).probe.sufficiency}
    assert caps["heart_rate"].supported and caps["rr_distribution"].supported
    assert not caps["short_term_variability"].supported and "60" in caps["short_term_variability"].reason
    assert not caps["frontal_axis"].supported and not caps["source_reconstruction_3d"].supported


def test_too_short_recording_is_insufficient(tmp_path):
    p = tmp_path / "s.edf"; write_edf(p, synth_ecg(fs=250, duration=3)[0], 250, ["ECG"])
    o = P(p)
    assert o.probe.state == FS.INSUFFICIENT and not any(c.supported for c in o.probe.sufficiency)


def test_unknown_sampling_rate_makes_rate_dependent_capabilities_unsupported(tmp_path):
    sig, _ = synth_ecg(fs=250, duration=30)
    p = tmp_path / "nofs.csv"; write_csv(p, {"ECG": sig})
    o = P(p)
    assert any(i.code == "fs_unknown" for i in o.probe.issues)
    assert o.probe.state == FS.INSUFFICIENT


def test_declared_fs_in_comment_is_used(tmp_path):
    sig, _ = synth_ecg(fs=250, duration=30)
    p = tmp_path / "c.csv"
    p.write_text("# sampling_rate: 250\nECG\n" + "\n".join(f"{v:.5f}" for v in sig))
    o = P(p)
    assert o.probe.summary.fs_hz == 250 and o.probe.state == FS.VALID


def test_flatline_and_missing_samples_reported(tmp_path):
    p = tmp_path / "f.edf"; write_edf(p, np.ones(250 * 12), 250, ["ECG"])
    assert any(i.code == "flatline" for i in P(p).probe.issues)


def test_pulmo_resistance_needs_pressure(tmp_path):
    t = np.arange(0, 40, 0.05)
    p = tmp_path / "r.csv"
    write_csv(p, {"time_s": t, "Flow (L/s)": np.sin(t), "Volume (L)": -np.cos(t)})
    caps = {c.capability: c for c in P(p, "pulmo").probe.sufficiency}
    assert caps["fvc_fev1"].supported and not caps["resistance_compliance"].supported
    assert not caps["predicted_value_comparison"].supported
