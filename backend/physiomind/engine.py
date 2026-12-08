"""Top-level analysis entry point: probe -> domain engine -> ranked, validated Result."""
from __future__ import annotations

import hashlib

from . import __version__
from .core.ranking import rank_findings
from .core.schema import Domain, FileProbe, FileState, Identifiability as I, InverseSummary, Result
from .probe import probe_file


class AnalysisRefused(Exception):
    def __init__(self, probe: FileProbe):
        super().__init__(f"file state is {probe.state.value}; analysis not attempted")
        self.probe = probe


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def analyze_file(path: str, domain: Domain, upload_id: str = "up_local", declared_name: str | None = None,
                 seed: int = 0, n_boot: int = 200) -> Result:
    outcome = probe_file(path, domain, upload_id, declared_name)
    probe = outcome.probe
    if probe.state not in (FileState.VALID, FileState.INCOMPLETE) or outcome.channels is None:
        raise AnalysisRefused(probe)
    if domain == "cardio":
        from .cardio.analyze import analyze_cardio
        o = analyze_cardio(outcome.channels, probe, seed=seed, n_boot=n_boot)
        alts = ["A change in QRS axis can reflect a true change in activation direction or a change in electrode position, posture or respiration.",
                "A wide QRS can reflect slower conduction, a different activation path, or filter and boundary-definition effects.",
                "The same surface waveform can be produced by different internal sources; the source is not uniquely recoverable."]
    elif domain == "pulmo":
        from .pulmo.analyze import analyze_pulmo
        o = analyze_pulmo(outcome.channels, probe, seed=seed)
        alts = ["Reduced mid-expiratory flow can reflect airway behaviour or submaximal effort; ordinary spirometry cannot separate the two.",
                "Apparent resistance and compliance from a pressure signal include any respiratory-muscle contribution unless ventilation was passive.",
                "Lung volumes that remain after full expiration (residual volume, total lung capacity) are not observable from flow or exhaled volume alone."]
    else:
        from .neuro.analyze import analyze_neuro
        o = analyze_neuro(outcome.channels, probe, seed=seed, n_boot=n_boot)
        alts = ["The same scalp pattern can be produced by different source configurations; sources are not uniquely recoverable.",
                "Channel coherence reflects volume conduction and the reference as well as any shared neural activity.",
                "Scalp amplitude combines source strength, source-to-electrode distance and skull conductivity, which cannot be separated."]
    inv = InverseSummary(alternatives=alts)
    for p in o.parameters:
        {I.IDENTIFIABLE: inv.recoverable, I.WEAKLY_CONSTRAINED: inv.weakly_constrained,
         I.COUPLED: inv.coupled, I.UNIDENTIFIABLE: inv.unidentifiable}[p.identifiability].append(p.id)
    limits = list(o.limitations)
    if probe.state is FileState.INCOMPLETE:
        limits.append("The recording is truncated; only the intact portion was analysed.")
    return Result(
        analysis_id=f"an_{_sha256(path)[:12]}", domain=domain, file=probe, signal=probe.summary,
        parameters=o.parameters, findings=rank_findings(o.findings), inverse=inv, limitations=limits,
        engine_version=__version__, seed=seed, input_sha256=_sha256(path))
