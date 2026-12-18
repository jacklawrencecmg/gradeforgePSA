import pytest
from gradeforge.outcome_audit import audit


def record(i):
    return dict(physical_card=str(i),photos=[f"photo-{i}"],grader="PSA",actual=9,
                predicted=10,professionally_verified=True,frozen_before_submission=True,
                partition="test",evidence_score=81,finish="Chrome",era="modern",card_type="Base")


def test_holdout_rejects_leakage_and_unverified_cards():
    for change in (dict(physical_card="0"),dict(photos=["photo-0"]),
                   dict(professionally_verified=False),dict(frozen_before_submission=False)):
        with pytest.raises(ValueError):
            audit([dict(record(0),partition="train"),dict(record(1),**change)])


def test_outcomes_are_stratified_without_exposing_identifiers():
    rows=[record(i) for i in range(20)]
    groups=audit(rows+[dict(record(21),grader="BGS")])
    assert all("suppressed" in g for g in groups if g["grader"]=="BGS")
    assert len(groups)==10
    for g in groups:
        if g["grader"]=="PSA":
            assert g["false_tens"]==20 and g["missed_tens"]==0
            assert g["accuracy"]["mean_error"]==1
