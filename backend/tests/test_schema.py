import pytest
from pydantic import ValidationError

from physiomind.core.schema import (CriterionScore, EvidenceStatus as S, Finding, Identifiability as I,
                                    Interval, Parameter, Provenance)

PROV = Provenance(evidence_id="ev_1", algorithm="x", algorithm_version="1", assumptions=["a"])
KW = dict(name="n", unit="bpm", unknown_when=["signal shorter than 5 s"])


def P(**o):
    base = dict(id="cardio.p", value=60.0, status=S.MEASURED, identifiability=I.IDENTIFIABLE, evidence=[PROV], **KW)
    base.update(o)
    return Parameter(**base)


def test_unknown_has_no_value():
    Parameter(id="cardio.p", value=None, status=S.UNKNOWN, identifiability=I.UNIDENTIFIABLE, **KW)
    with pytest.raises(ValidationError):
        P(status=S.UNKNOWN, identifiability=I.UNIDENTIFIABLE)  # carries a value
    with pytest.raises(ValidationError):
        Parameter(id="x", value=None, status=S.UNKNOWN, identifiability=I.IDENTIFIABLE, **KW)


def test_measured_requires_provenance():
    with pytest.raises(ValidationError):
        P(evidence=[])


def test_estimated_requires_assumptions_and_interval_or_flag():
    iv = Interval(low=58, high=62, method="bootstrap")
    P(status=S.ESTIMATED, interval=iv)
    with pytest.raises(ValidationError):
        P(status=S.ESTIMATED, interval=iv, evidence=[PROV.model_copy(update={"assumptions": []})])
    with pytest.raises(ValidationError):
        P(status=S.ESTIMATED)  # no interval, no flag
    P(status=S.ESTIMATED, quality_flags=["no_interval_justified"])


def test_hypothesis_has_no_interval_and_is_not_identifiable():
    iv = Interval(low=1, high=2, method="range")
    with pytest.raises(ValidationError):
        P(status=S.HYPOTHESIS, identifiability=I.WEAKLY_CONSTRAINED, interval=iv)
    with pytest.raises(ValidationError):
        P(status=S.HYPOTHESIS, identifiability=I.IDENTIFIABLE)


def test_unknown_when_required():
    with pytest.raises(ValidationError):
        P(unknown_when=[])


def test_interval_validation():
    with pytest.raises(ValidationError):
        Interval(low=2, high=1, method="range")
    with pytest.raises(ValidationError):
        Interval(low=float("nan"), high=1, method="range")


def test_findings_reject_diagnostic_vocabulary():
    crit = [CriterionScore(criterion="reliability", score=0.9, basis="b")]
    Finding(id="f", title="Irregular RR spacing", description="Beat intervals vary.", status=S.HYPOTHESIS, criteria=crit)
    for bad in ("Atrial fibrillation present", "Signs of myocardial infarction", "Needs treatment"):
        with pytest.raises(ValidationError):
            Finding(id="f", title=bad, description="d", status=S.HYPOTHESIS, criteria=crit)


def test_measured_finding_needs_provenance():
    crit = [CriterionScore(criterion="reliability", score=0.9, basis="b")]
    with pytest.raises(ValidationError):
        Finding(id="f", title="t", description="d", status=S.MEASURED, criteria=crit)
