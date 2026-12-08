"""Export real analysis output as frontend fixtures.

Every fixture is produced by running the backend on a synthetic file from
tests/fixtures/synth.py -- nothing here is hand-written. Fixtures whose file
state forbids analysis carry a probe only.

    python backend/scripts/export_fixtures.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from physiomind.engine import AnalysisRefused, analyze_file  # noqa: E402
from physiomind.probe import probe_file  # noqa: E402
from tests.fixtures.synth import (  # noqa: E402
    noise, synth_ecg, synth_eeg_multi, synth_forced, synth_limb_leads, write_csv, write_edf,
)

OUT = ROOT / "frontend" / "fixtures"
N_BOOT = 40


def _ecg_edf(path: Path, duration=40.0, hr=72.0, rr_sd=20.0):
    leads, _ = synth_limb_leads(30, duration=duration, hr=hr, seed=3, leads=("I", "aVF"))
    write_edf(path, np.stack([leads["I"], leads["aVF"]]), 250, ["I", "aVF"])


def _eeg_edf(path: Path, duration=60.0, seed=0):
    data, _ = synth_eeg_multi(duration=duration, n_ch=4, seed=seed)
    write_edf(path, data, 256, ["Fp1", "Fp2", "C3", "O1"], dim="uV")


def _forced_csv(path: Path):
    flow, t, _, vol = synth_forced(seed=3, insp=True)
    write_csv(path, {"time_s": t, "Flow (L/s)": flow, "Volume (L)": vol})


def _noise_csv(path: Path):
    fs, duration = 100, 60
    t = np.arange(int(fs * duration)) / fs
    write_csv(path, {"time_s": t, "Flow (L/s)": noise(fs, duration, seed=5)[0],
                     "Volume (L)": noise(fs, duration, seed=6)[0]})


def _truncate(src: Path, dst: Path, keep: int):
    raw = src.read_bytes()
    dst.write_bytes(raw[:max(keep, 260)])


def build(tmp: Path):
    """Yield (id, domain, mock_file, description, path, declared_name)."""
    p = tmp / "resting-ecg.edf"
    _ecg_edf(p)
    yield "cardio-valid", "cardio", "resting-ecg.edf", "Two-lead resting ECG, 40 s", p, None

    p = tmp / "resting-ecg.csv"
    _ecg_edf(p)  # EDF bytes under a .csv name: content wins, extension is flagged
    yield "cardio-wrong-extension", "cardio", "resting-ecg.csv", "EDF+ bytes named .csv", p, "resting-ecg.csv"

    p = tmp / "short-ecg.edf"
    sig, _ = synth_ecg(fs=250, duration=6, hr=72, seed=2)
    write_edf(p, sig, 250, ["ECG"])
    yield "cardio-minimal", "cardio", "short-ecg.edf", "6 s single-lead ECG", p, None

    p = tmp / "too-short-ecg.edf"
    sig, _ = synth_ecg(fs=250, duration=0.5, hr=72, seed=2)
    write_edf(p, sig, 250, ["ECG"])
    yield "cardio-insufficient", "cardio", "too-short-ecg.edf", "0.5 s single-lead ECG", p, None

    p = tmp / "noise-ecg.edf"
    write_edf(p, noise(fs=250, duration=30, seed=4)[0], 250, ["ECG"])
    yield "cardio-noise", "cardio", "noise-ecg.edf", "White noise, no recognisable beats", p, None

    p = tmp / "corrupted.edf"
    _truncate(tmp / "resting-ecg.edf", p, 200)
    yield "cardio-corrupted", "cardio", "corrupted.edf", "Header truncated to 200 bytes", p, None

    p = tmp / "flow-volume.csv"
    _forced_csv(p)
    yield "pulmo-valid", "pulmo", "flow-volume.csv", "Forced expiration with flow and volume", p, None

    p = tmp / "noise-flow.csv"
    _noise_csv(p)
    yield "pulmo-noise", "pulmo", "noise-flow.csv", "White noise flow and volume", p, None

    p = tmp / "resting-eeg.edf"
    _eeg_edf(p)
    yield "neuro-valid", "neuro", "resting-eeg.edf", "Four-channel EEG, 60 s", p, None

    p = tmp / "noise-eeg.edf"
    data = noise(fs=256, duration=60, seed=8, n_ch=4)
    write_edf(p, data, 256, ["Fp1", "Fp2", "C3", "O1"], dim="uV")
    yield "neuro-noise", "neuro", "noise-eeg.edf", "Four channels of white noise", p, None

    p = tmp / "truncated-eeg.edf"
    src = tmp / "long-eeg.edf"
    _eeg_edf(src, duration=120)
    raw = src.read_bytes()
    p.write_bytes(raw[: int(len(raw) * 0.55)])
    yield "neuro-truncated", "neuro", "truncated-eeg.edf", "120 s EEG cut mid-recording", p, None

    yield "wrong-domain", "cardio", "resting-eeg.edf", "EEG analysed as cardio", tmp / "resting-eeg.edf", None

    p = tmp / "100.hea"
    p.write_text("100 2 360 650000\n100.dat 212 200 11 1024 995 -22131 0 MLII\n"
                 "100.dat 212 200 11 1024 1011 20052 0 V5\n")
    yield "wfdb-header", "cardio", "100.hea", "WFDB header without its sample file", p, None

    p = tmp / "scan.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 120)
    yield "image-input", "cardio", "scan.png", "PNG image", p, None

    p = tmp / "empty.csv"
    p.write_bytes(b"")
    yield "empty-file", "cardio", "empty.csv", "Zero-byte text file", p, None


def main() -> None:
    (OUT / "probes").mkdir(parents=True, exist_ok=True)
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    for stale in list(OUT.glob("probes/*.json")) + list(OUT.glob("results/*.json")):
        stale.unlink()

    manifest = []
    only = set(sys.argv[1:])
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for cid, domain, mock_file, desc, path, declared in build(tmp):
            if only and cid not in only:
                continue
            upload_id = f"up_{cid.replace('-', '_')}"
            probe = probe_file(str(path), domain, upload_id, declared).probe
            result = None
            try:
                result = analyze_file(str(path), domain, upload_id=upload_id, declared_name=declared,
                                      seed=0, n_boot=N_BOOT)
                probe = result.file
            except AnalysisRefused as e:
                probe = e.probe

            (OUT / "probes" / f"{cid}.json").write_text(probe.model_dump_json(indent=2) + "\n")
            if result is not None:
                (OUT / "results" / f"{cid}.json").write_text(result.model_dump_json(indent=2) + "\n")

            manifest.append({
                "id": cid,
                "domain": domain,
                "mockFile": mock_file,
                "description": desc,
                "uploadId": probe.upload_id,
                "state": probe.state.value,
                "extensionMismatch": probe.extension_mismatch,
                "detectedFormat": probe.detected_format,
                "declaredExtension": probe.declared_extension,
                "analysisId": result.analysis_id if result else None,
                "parameterCount": len(result.parameters) if result else 0,
                "unknownCount": sum(p.status.value == "unknown" for p in result.parameters) if result else 0,
                "findingCount": len(result.findings) if result else 0,
            })
            print(f"{cid:22s} {probe.state.value:12s} results={result is not None}")

    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\n{len(manifest)} fixtures -> {OUT}")


if __name__ == "__main__":
    main()
