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


@pytest.mark.parametrize("change", [
    dict(photos=["photo-1", "photo-1"]), dict(photos=[" photo-0 "]),
    dict(reference_photos=["photo-0"]), dict(reference_photos=["photo-1"]),
    dict(related_instance_group="same"), dict(synthetic=True), dict(training_only=True),
])
def test_physical_holdout_contamination(change):
    train = dict(record(0), partition="train", related_instance_group="same")
    for order in ([train, dict(record(1), **change)], [dict(record(1), **change), train]):
        with pytest.raises(ValueError):
            audit(order)


def test_availability_includes_abstentions_and_suppresses_small_grade_bins():
    rows = [record(i) for i in range(20)]
    group = audit(rows+[dict(record(21), predicted=None, actual=8)])[0]
    assert group["availability"]["n"] == 21 and group["abstentions"] == 1
    assert group["by_actual_grade"]["9"]["exact"]["k"] == 0
    assert "exact" not in group["by_actual_grade"]["8"]


def test_returned_grades_follow_company_scale():
    with pytest.raises(ValueError, match="Unsupported grade"):
        audit([dict(record(1), actual=9.5)])
    for company in ("BGS", "CGC", "SGC"):
        audit([dict(record(1), grader=company, actual=9.5)])
    audit([dict(record(1), actual=8.5, predicted=9.5)])
