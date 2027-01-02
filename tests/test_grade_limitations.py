from gradeforge.plain import plain_summary


def report():
    return dict(gem=dict(grade_ceiling=dict(optimistic=10, conservative=10),
                         most_likely=dict(grade=None, decision_blockers={})),
                analysis_confidence=dict(grade_available=False, projection_supported=True),
                integrity={})


def test_calibration_only_never_asks_for_a_retake_or_predicts_ten():
    data = report()
    data["integrity"]["completion_evidence"] = dict(calibration_only=True)
    data["gem"]["additional_inspection"] = [
        dict(type="photo", priority=2, what="Another angle", how="Tilt"),
        dict(type="in_hand", priority=1, what="Check gloss", how="Inspect")]
    result = plain_summary(data)
    assert result["grade_result_kind"] == "ceiling_only" and result["most_likely_grade"] is None
    assert "validated model" in result["grade_line"] and "upper bound" in result["grade_line"]
    assert [step["kind"] for step in result["next_steps"]] == ["in_hand"]


def test_partial_grade_names_specific_unmeasured_regions_without_exposing_diagnostics():
    data = report()
    data["analysis_confidence"]["projection_supported"] = False
    data["gem"]["most_likely"]["decision_blockers"] = dict(
        unresolved_characteristics=["front_linear_marks","back_dents","back_dents"],
        missing_evidence=["front centering could not be measured", "private debugging string"])
    result = plain_summary(data)
    assert "front centering" in result["grade_line"]
    assert "front scratches" in result["grade_line"]
    assert result["grade_line"].count("back dents") == 1
    assert "debugging" not in result["grade_line"] and "PSA 10" not in result["grade_line"]


def test_no_false_two_face_clearance_on_partial_legacy_report():
    data = report()
    data["gem"]["characteristics"] = [dict(id="front_corner_tl", group="corners", side="front",status="clear")]
    data["analysis_confidence"] = dict(projection_supported=False)
    result = plain_summary(data)
    assert not result["looks_good"]
    assert result["best_possible"] is None and result["if_all_flags_real"] is None


def test_complete_perimeter_clearance_requires_each_region_once():
    data = report()
    features = data["gem"]["characteristics"] = [
        dict(id=f"{side}_edge_{name}", group="edges", side=side, status="clear")
        for side in ("front", "back") for name in ("left","right","top","bottom")]
    assert plain_summary(data)["looks_good"][0]["area"] == "Edges"
    features[-1] = features[0]
    assert plain_summary(data)["looks_good"] == []
