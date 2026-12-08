"""Shared evidence schema: the contract between engine, API, LLM validator and UI.

Every invariant the scientific reporting standard demands is enforced here, so a
domain module cannot emit, for example, a value for an UNKNOWN parameter or a
MEASURED parameter with no provenance.
"""
from __future__ import annotations

import math
import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Domain = Literal["cardio", "pulmo", "neuro"]
Modality = Literal["ecg", "resp", "eeg", "unknown"]
DOMAIN_MODALITY: dict[str, str] = {"cardio": "ecg", "pulmo": "resp", "neuro": "eeg"}

# Findings describe signal properties, never clinical conditions.
_DIAGNOSTIC = re.compile(
    r"\b(diagnos\w*|infarct\w*|epilep\w*|seizure disorder|copd|asthma\w*|"
    r"fibrillation|tachycardi\w*|bradycardi\w*|prescri\w*|medicat\w*|"
    r"treatment|therapy|you have|patient has)\b",
    re.IGNORECASE,
)


def find_diagnostic_terms(text: str) -> list[str]:
    return sorted({m.group(0).lower() for m in _DIAGNOSTIC.finditer(text)})


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceStatus(str, Enum):
    MEASURED = "measured"      # directly present in the recording
    ESTIMATED = "estimated"    # recovered under stated assumptions
    HYPOTHESIS = "hypothesis"  # plausible interpretation needing further evidence
    UNKNOWN = "unknown"        # insufficient evidence


STRENGTH = {
    EvidenceStatus.MEASURED: 3,
    EvidenceStatus.ESTIMATED: 2,
    EvidenceStatus.HYPOTHESIS: 1,
    EvidenceStatus.UNKNOWN: 0,
}


class Identifiability(str, Enum):
    IDENTIFIABLE = "identifiable"
    WEAKLY_CONSTRAINED = "weakly_constrained"
    COUPLED = "coupled"                # only a combination is determined
    UNIDENTIFIABLE = "unidentifiable"


class Interval(StrictModel):
    low: float
    high: float
    level: float = 0.95
    method: Literal["bootstrap", "analytic", "propagated", "range"]

    @model_validator(mode="after")
    def _check(self) -> "Interval":
        if not (math.isfinite(self.low) and math.isfinite(self.high)):
            raise ValueError("interval bounds must be finite")
        if self.low > self.high:
            raise ValueError("interval low must be <= high")
        if not 0 < self.level < 1:
            raise ValueError("interval level must be in (0, 1)")
        return self


class Provenance(StrictModel):
    evidence_id: str
    algorithm: str
    algorithm_version: str
    inputs: list[str] = Field(default_factory=list)   # channels / segments / upstream evidence ids
    segment: tuple[float, float] | None = None        # seconds
    n_observations: int | None = None                 # beats, cycles, windows
    assumptions: list[str] = Field(default_factory=list)
    code_ref: str = ""                                # module path + git hash


class Parameter(StrictModel):
    id: str                                           # e.g. "cardio.hr_mean"
    name: str
    value: float | list[float] | None
    unit: str | None
    status: EvidenceStatus
    interval: Interval | None = None
    identifiability: Identifiability
    evidence: list[Provenance] = Field(default_factory=list)
    unknown_when: list[str]                           # conditions that make it unknown
    limitations: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _invariants(self) -> "Parameter":
        s = self.status
        if not self.unknown_when:
            raise ValueError(f"{self.id}: unknown_when is required for every parameter")
        if s is EvidenceStatus.UNKNOWN:
            if self.value is not None or self.interval is not None:
                raise ValueError(f"{self.id}: UNKNOWN parameter must have no value or interval")
            if self.identifiability is Identifiability.IDENTIFIABLE:
                raise ValueError(f"{self.id}: UNKNOWN parameter cannot be identifiable")
            return self
        if self.value is None:
            raise ValueError(f"{self.id}: {s.value} parameter requires a value")
        if self.identifiability is Identifiability.IDENTIFIABLE and s not in (
            EvidenceStatus.MEASURED, EvidenceStatus.ESTIMATED
        ):
            raise ValueError(f"{self.id}: identifiable requires measured or estimated status")
        if s is EvidenceStatus.MEASURED and not self.evidence:
            raise ValueError(f"{self.id}: MEASURED requires provenance")
        if s is EvidenceStatus.ESTIMATED:
            if not any(p.assumptions for p in self.evidence):
                raise ValueError(f"{self.id}: ESTIMATED requires stated assumptions")
            if self.interval is None and "no_interval_justified" not in self.quality_flags:
                raise ValueError(
                    f"{self.id}: ESTIMATED requires an interval, or the flag 'no_interval_justified'"
                )
        if s is EvidenceStatus.HYPOTHESIS and self.interval is not None:
            raise ValueError(f"{self.id}: HYPOTHESIS must not carry a point interval")
        return self


Criterion = Literal[
    "novelty", "repeatability", "plausibility", "reliability", "significance", "feasibility"
]


class CriterionScore(StrictModel):
    criterion: Criterion
    score: float | None = Field(default=None, ge=0.0, le=1.0)   # None = unknown
    basis: str


class Finding(StrictModel):
    id: str
    title: str
    description: str
    status: EvidenceStatus
    parameter_ids: list[str] = Field(default_factory=list)
    evidence: list[Provenance] = Field(default_factory=list)
    criteria: list[CriterionScore]
    alternatives: list[str] = Field(default_factory=list)   # competing physical explanations
    flags: list[str] = Field(default_factory=list)          # low_coverage, unreliable_measurement
    # Filled in by core.ranking:
    priority_score: float = 0.0
    score_coverage: float = 0.0
    rank: int = 0
    rank_explanation: str = ""
    is_clinical_claim: Literal[False] = False

    @model_validator(mode="after")
    def _invariants(self) -> "Finding":
        if self.status is EvidenceStatus.UNKNOWN:
            raise ValueError(f"{self.id}: a finding cannot have UNKNOWN status")
        if self.status in (EvidenceStatus.MEASURED, EvidenceStatus.ESTIMATED) and not self.evidence:
            raise ValueError(f"{self.id}: {self.status.value} finding requires provenance")
        names = [c.criterion for c in self.criteria]
        if len(names) != len(set(names)):
            raise ValueError(f"{self.id}: duplicate criterion scores")
        text = " ".join([self.title, self.description, self.rank_explanation, *self.alternatives])
        bad = find_diagnostic_terms(text)
        if bad:
            raise ValueError(f"{self.id}: diagnostic vocabulary not allowed in findings: {bad}")
        return self


class FileState(str, Enum):
    VALID = "valid"
    UNSUPPORTED = "unsupported"
    CORRUPTED = "corrupted"
    INCOMPLETE = "incomplete"
    INSUFFICIENT = "insufficient"


class Issue(StrictModel):
    code: str
    detail: str
    severity: Literal["info", "warning", "error"] = "warning"


class CapabilityCheck(StrictModel):
    capability: str
    supported: bool
    reason: str | None = None

    @model_validator(mode="after")
    def _reason(self) -> "CapabilityCheck":
        if not self.supported and not self.reason:
            raise ValueError(f"{self.capability}: unsupported capability needs a reason")
        return self


class SignalSummary(StrictModel):
    n_channels: int
    channel_labels: list[str]
    fs_hz: float | None                       # common rate, None if unknown or mixed
    fs_hz_by_channel: list[float | None]
    duration_s: float | None
    n_samples_per_channel: list[int]
    units: list[str | None]
    amplitude_min: list[float | None]
    amplitude_max: list[float | None]


class FileProbe(StrictModel):
    upload_id: str
    detected_format: str | None
    declared_extension: str | None
    extension_mismatch: bool
    detected_modality: Modality
    domain_match: Literal["ok", "wrong_domain", "ambiguous"]
    state: FileState
    summary: SignalSummary | None = None
    sufficiency: list[CapabilityCheck] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)

    @model_validator(mode="after")
    def _invariants(self) -> "FileProbe":
        if self.state is FileState.VALID:
            if self.summary is None or not any(c.supported for c in self.sufficiency):
                raise ValueError("VALID probe needs a summary and at least one supported capability")
        return self


class InverseSummary(StrictModel):
    recoverable: list[str] = Field(default_factory=list)
    weakly_constrained: list[str] = Field(default_factory=list)
    coupled: list[str] = Field(default_factory=list)
    unidentifiable: list[str] = Field(default_factory=list)
    alternatives: list[str] = Field(default_factory=list)


class Result(StrictModel):
    analysis_id: str
    domain: Domain
    file: FileProbe
    signal: SignalSummary
    parameters: list[Parameter]
    findings: list[Finding]
    inverse: InverseSummary
    limitations: list[str]
    engine_version: str
    seed: int
    input_sha256: str

    @model_validator(mode="after")
    def _invariants(self) -> "Result":
        pid = [p.id for p in self.parameters]
        if len(pid) != len(set(pid)):
            raise ValueError("duplicate parameter ids")
        fid = [f.id for f in self.findings]
        if len(fid) != len(set(fid)):
            raise ValueError("duplicate finding ids")
        for p in self.parameters:
            if not p.id.startswith(f"{self.domain}."):
                raise ValueError(f"{p.id}: parameter id must start with '{self.domain}.'")
        by_id = {p.id: p for p in self.parameters}
        for f in self.findings:
            missing = [i for i in f.parameter_ids if i not in by_id]
            if missing:
                raise ValueError(f"{f.id}: unresolved parameter ids {missing}")
            if f.parameter_ids:
                top = max(STRENGTH[by_id[i].status] for i in f.parameter_ids)
                if STRENGTH[f.status] > top:
                    raise ValueError(f"{f.id}: finding status stronger than its parameters support")
        if [f.rank for f in self.findings] != list(range(1, len(self.findings) + 1)):
            raise ValueError("findings must be ranked 1..n in order")
        buckets = {
            "recoverable": Identifiability.IDENTIFIABLE,
            "weakly_constrained": Identifiability.WEAKLY_CONSTRAINED,
            "coupled": Identifiability.COUPLED,
            "unidentifiable": Identifiability.UNIDENTIFIABLE,
        }
        for bucket, ident in buckets.items():
            for i in getattr(self.inverse, bucket):
                if i not in by_id:
                    raise ValueError(f"inverse.{bucket}: unresolved parameter id {i}")
                if by_id[i].identifiability is not ident:
                    raise ValueError(f"inverse.{bucket}: {i} is {by_id[i].identifiability.value}")
        return self
