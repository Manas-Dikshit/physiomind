"""Parameter constructors shared by domain engines."""
from __future__ import annotations

from dataclasses import dataclass, field

from .schema import EvidenceStatus as S, Finding, Identifiability as I, Interval, Parameter


@dataclass
class AnalysisOutput:
    parameters: list[Parameter] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def interval(lo, hi, pt, method="range", floor=0.0) -> Interval:
    return Interval(low=float(min(lo, pt) - floor), high=float(max(hi, pt) + floor), method=method)


class ParamFactory:
    def __init__(self, domain: str):
        self.d = domain

    def est(self, id, name, value, unit, iv, prov, unknown_when, limits=(), ident=I.IDENTIFIABLE, flags=()):
        flags = list(flags)
        if iv is None and "no_interval_justified" not in flags:
            flags.append("no_interval_justified")
        return Parameter(id=f"{self.d}.{id}", name=name, value=value, unit=unit, status=S.ESTIMATED, interval=iv,
                         identifiability=ident, evidence=[prov], unknown_when=list(unknown_when),
                         limitations=list(limits), quality_flags=flags)

    def meas(self, id, name, value, unit, prov, unknown_when, iv=None, limits=(), flags=()):
        return Parameter(id=f"{self.d}.{id}", name=name, value=value, unit=unit, status=S.MEASURED, interval=iv,
                         identifiability=I.IDENTIFIABLE, evidence=[prov], unknown_when=list(unknown_when),
                         limitations=list(limits), quality_flags=list(flags))

    def unk(self, id, name, unit, why, unknown_when, ident=I.UNIDENTIFIABLE):
        return Parameter(id=f"{self.d}.{id}", name=name, value=None, unit=unit, status=S.UNKNOWN, identifiability=ident,
                         unknown_when=list(unknown_when), limitations=[f"Unknown in this recording: {why}"])
