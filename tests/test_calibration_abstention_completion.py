import pytest
from gradeforge.gem import numerical_grade_decision
from gradeforge.integrity import verify, CORE


@pytest.mark.parametrize("fault", [None, "missing", "unreviewed", "uncertainty", "duplicate", "technical", "unresolved"])
def test_calibration_abstention_completion(fault):
    decision, _ = numerical_grade_decision(
        9 if fault == "uncertainty" else 10, 10,
        ["missing"] if fault == "missing" else [], [],
        ["candidate"] if fault == "unreviewed" else [], None)
    features = [dict(side=s, category=g, execution_status="evaluated",
                     assessment_scope="evaluated")
                for s in ("front", "back") for g in CORE]
    rows = [dict(side=s, role="primary", decoded=True, required=True,
                 container=s+"_full", status="evaluated") for s in ("front","back")]
    evidence = [dict(side=s, role="primary", usable=True) for s in ("front","back")]
    if fault == "duplicate":
        rows[0]["duplicate_of"] = "back_full"
    if fault == "unresolved":
        features.append(dict(side="back", category="surface", execution_status="unable_to_assess",
                             assessment_scope="partial"))
    result = dict(requested_mode="comprehensive", gem=dict(most_likely=decision),
                  analysis_confidence=dict(photo_evidence=evidence, projection_supported=True,
                      grading_status="projected", assessed_sides=["front","back"], features=features),
                  photo_analysis=dict(photos=rows, photo_count=2,
                      counts=dict(failed=int(fault=="technical"), unable_to_assess=0)))
    verify(result)
    assert decision["grade"] is None
    assert not result["analysis_confidence"]["grade_available"]
    assert result["integrity"]["assessment_complete"] is (fault is None)
    assert result["integrity"]["outcome"] == ("complete_with_limitations" if fault is None else "partial")
    if fault is None:
        assert result["integrity"]["retake"] is None
        assert not result["integrity"].get("next_photo")


def test_validated_model_requirement_preserved():
    decision, sufficient = numerical_grade_decision(10, 10, [], [], [], None)
    assert sufficient and decision["grade"] is None
    assert decision["abstention_reason"] == "validated_model_required"
    decision, sufficient = numerical_grade_decision(10, 10, [], [], [],
        dict(validated=True, prediction=dict(p_psa10=.95), threshold=.9))
    assert sufficient and decision["grade"] == 10


@pytest.mark.parametrize("mode,count", [("smart",4), ("comprehensive",24)])
@pytest.mark.parametrize("unavailable", [0, 17])
@pytest.mark.parametrize("failed", [0, 1])
def test_completion_uses_card_evidence_not_per_photo_diagnostic_count(mode,count,unavailable,failed):
    decision, sufficient = numerical_grade_decision(10,10,[],[],[],None)
    assert sufficient and decision["grade"] is None
    rows = [dict(side="front" if i%2==0 else "back", role="primary" if i<2 else f"macro{i}",
                 decoded=True, required=True, container=f"slot{i}", status="evaluated")
            for i in range(count)]
    evidence = [dict(side=r["side"],role=r["role"],usable=True) for r in rows]
    features = [dict(side=s,category=g,execution_status="evaluated",assessment_scope="evaluated")
                for s in ("front","back") for g in CORE]
    result = dict(requested_mode=mode, gem=dict(most_likely=decision),
        analysis_confidence=dict(photo_evidence=evidence,projection_supported=True,
            grading_status="projected",assessed_sides=["front","back"],features=features),
        photo_analysis=dict(photos=rows,photo_count=count,
            counts=dict(failed=failed,unable_to_assess=unavailable)))
    verify(result)
    integrity = result["integrity"]
    assert integrity["verified_photos"] == count
    assert integrity["assessment_complete"] is (failed == 0)
    assert integrity["completion_evidence"]["unavailable_photo_checks"] == unavailable
    assert integrity["completion_evidence"]["failed_photo_checks"] == failed
    assert not result["analysis_confidence"]["grade_available"]
    assert decision["grade"] is None
