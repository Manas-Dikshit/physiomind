import pytest

from physiomind.core.ranking import RankingConfig, rank_findings, score_finding
from physiomind.core.schema import CriterionScore, EvidenceStatus as S, Finding, Provenance

PROV = Provenance(evidence_id="e", algorithm="a", algorithm_version="1", assumptions=["x"])


def F(fid, scores: dict, status=S.ESTIMATED):
    crit = [CriterionScore(criterion=k, score=v, basis=f"{k} basis") for k, v in scores.items()]
    return Finding(id=fid, title=fid, description="d", status=status, criteria=crit, evidence=[PROV])


FULL = dict(novelty=0.8, repeatability=0.8, plausibility=0.8, reliability=0.8, significance=0.8, feasibility=0.8)


def test_unknown_criteria_are_neutral():
    a = F("a", FULL)
    b = F("b", {**FULL, "novelty": None, "feasibility": None})
    (sa, ca), (sb, cb) = score_finding(a), score_finding(b)
    assert sa == pytest.approx(sb)          # unknowns neither raise nor lower the score
    assert ca == pytest.approx(1.0) and cb == pytest.approx(0.80)


def test_unknown_does_not_change_order_between_equal_known_scores():
    r = rank_findings([F("b", {**FULL, "novelty": None}), F("a", FULL)])
    assert [f.id for f in r] == ["a", "b"]  # equal S: deterministic tie-break only
    assert r[0].priority_score == pytest.approx(r[1].priority_score)


def test_reliability_required():
    with pytest.raises(ValueError):
        rank_findings([F("a", {**FULL, "reliability": None})])
    with pytest.raises(ValueError):
        rank_findings([F("a", {k: v for k, v in FULL.items() if k != "reliability"})])


def test_reliability_gate_beats_high_other_scores():
    shiny_noise = F("noise", dict(novelty=1, repeatability=1, plausibility=1, reliability=0.05, significance=1, feasibility=1), S.HYPOTHESIS)
    mediocre = F("real", dict(novelty=0.2, repeatability=0.5, plausibility=0.5, reliability=0.7, significance=0.3, feasibility=0.4))
    r = rank_findings([shiny_noise, mediocre])
    assert [f.id for f in r] == ["real", "noise"]
    assert "unreliable_measurement" in r[1].flags
    assert "gate" in r[1].rank_explanation


def test_low_coverage_flag_and_explanation_basis():
    f = F("a", dict(reliability=0.9, significance=0.5), S.HYPOTHESIS)
    (r,) = rank_findings([f])
    assert "low_coverage" in r.flags and r.score_coverage == pytest.approx(0.40)
    assert "hypothesis" in r.rank_explanation and "novelty" in r.rank_explanation
    assert r.rank == 1


def test_measured_vs_estimated_basis_text():
    (m,) = rank_findings([F("m", FULL, S.MEASURED)])
    assert "direct measurement" in m.rank_explanation


def test_config_validation():
    with pytest.raises(ValueError):
        RankingConfig(weights={"novelty": 1.0})
    w = dict(novelty=0.2, repeatability=0.2, plausibility=0.2, reliability=0.2, significance=0.2, feasibility=0.1)
    with pytest.raises(ValueError):
        RankingConfig(weights=w)  # sums to 1.1


def test_deterministic():
    fs = [F(str(i), {**FULL, "significance": i / 10}) for i in range(1, 6)]
    assert [f.id for f in rank_findings(fs)] == [f.id for f in rank_findings(list(reversed(fs)))]
