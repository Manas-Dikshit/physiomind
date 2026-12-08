"""Scientific priority queue.

S = sum_{k in K} w_k s_k / sum_{k in K} w_k, K = criteria with a known score.
Unknown criteria drop out and the remaining weights are renormalised, so missing
evidence neither raises nor lowers priority; `coverage` reports how much of the
weight was actually known.

Reliability is always computable (signal quality), so it is required, and it acts
as a gate: a finding below the gate cannot outrank any finding above it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping

from .schema import CriterionScore, EvidenceStatus, Finding

CRITERIA = ("novelty", "repeatability", "plausibility", "reliability", "significance", "feasibility")
DEFAULT_WEIGHTS: Mapping[str, float] = {
    "novelty": 0.15,
    "repeatability": 0.25,
    "plausibility": 0.15,
    "reliability": 0.25,
    "significance": 0.15,
    "feasibility": 0.05,
}
_BASIS = {
    EvidenceStatus.MEASURED: "direct measurement",
    EvidenceStatus.ESTIMATED: "estimation under stated assumptions",
    EvidenceStatus.HYPOTHESIS: "a hypothesis requiring further evidence",
}


@dataclass(frozen=True)
class RankingConfig:
    weights: Mapping[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    reliability_gate: float = 0.3
    low_coverage: float = 0.5

    def __post_init__(self) -> None:
        if set(self.weights) != set(CRITERIA):
            raise ValueError(f"weights must define exactly {CRITERIA}")
        if any(w <= 0 for w in self.weights.values()):
            raise ValueError("weights must be positive")
        if not math.isclose(sum(self.weights.values()), 1.0, abs_tol=1e-9):
            raise ValueError("weights must sum to 1")


def _scores(f: Finding) -> dict[str, CriterionScore]:
    out: dict[str, CriterionScore] = {}
    for c in f.criteria:
        if c.criterion in out:
            raise ValueError(f"{f.id}: duplicate criterion {c.criterion}")
        out[c.criterion] = c
    return out


def score_finding(f: Finding, cfg: RankingConfig = RankingConfig()) -> tuple[float, float]:
    """Return (priority_score, coverage)."""
    sc = _scores(f)
    rel = sc.get("reliability")
    if rel is None or rel.score is None:
        raise ValueError(f"{f.id}: reliability must always be scored (it is computable from signal quality)")
    known = {k: c.score for k, c in sc.items() if c.score is not None}
    w_known = sum(cfg.weights[k] for k in known)
    s = sum(cfg.weights[k] * v for k, v in known.items()) / w_known
    return s, w_known  # weights sum to 1, so w_known is the coverage fraction


def rank_findings(findings: list[Finding], cfg: RankingConfig = RankingConfig()) -> list[Finding]:
    scored = []
    for f in findings:
        s, cov = score_finding(f, cfg)
        sc = _scores(f)
        rel = sc["reliability"].score
        rep = sc["repeatability"].score if "repeatability" in sc else None
        gated = rel < cfg.reliability_gate  # type: ignore[operator]
        scored.append((f, s, cov, rel, rep, gated))

    def key(t):
        f, s, _cov, rel, rep, gated = t
        # Tie-break on reliability then repeatability; unknown repeatability is neutral (0.5).
        return (gated, -round(s, 9), -rel, -(0.5 if rep is None else rep), f.id)

    scored.sort(key=key)
    n = len(scored)
    out: list[Finding] = []
    for i, (f, s, cov, rel, _rep, gated) in enumerate(scored, start=1):
        flags = set(f.flags)
        if cov < cfg.low_coverage:
            flags.add("low_coverage")
        if gated:
            flags.add("unreliable_measurement")
        sc = _scores(f)
        known = {k: c for k, c in sc.items() if c.score is not None}
        unknown = [k for k in CRITERIA if k not in known]
        hi = max(known.values(), key=lambda c: c.score)  # type: ignore[arg-type,return-value]
        lo = min(known.values(), key=lambda c: c.score)  # type: ignore[arg-type,return-value]
        parts = [
            f"Rank {i} of {n}. Rests on {_BASIS[f.status]}.",
            f"Priority {s:.2f} over {len(known)} of {len(CRITERIA)} criteria (coverage {cov:.0%}).",
        ]
        if unknown:
            parts.append(f"Unknown, excluded neutrally: {', '.join(unknown)}.")
        parts.append(
            f"Highest: {hi.criterion} {hi.score:.2f} ({hi.basis}). "
            f"Lowest: {lo.criterion} {lo.score:.2f} ({lo.basis})."
        )
        if gated:
            parts.append(
                f"Reliability {rel:.2f} is below the {cfg.reliability_gate:.2f} gate, "
                "so this finding ranks below every reliably measured finding."
            )
        out.append(
            f.model_copy(
                update={
                    "priority_score": round(s, 6),
                    "score_coverage": round(cov, 6),
                    "rank": i,
                    "rank_explanation": " ".join(parts),
                    "flags": sorted(flags),
                }
            )
        )
    return out
