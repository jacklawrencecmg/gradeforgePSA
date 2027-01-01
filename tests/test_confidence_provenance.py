"""Scope partial and conflicting observations to their physical face."""
import pytest
from gradeforge.confidence import calculate_confidence
from .test_analysis_confidence import measured_sample


def test_surface_finding_id_is_local_to_its_side():
    data = measured_sample()
    chars = data["gem"]["characteristics"]
    for face, width in (("front", .1), ("back", .5)):
        data[face]["findings"] = [dict(id="F1", side=face, measurements={"width_mm": width},
                                       classification="indeterminate" if face=="front" else "physical")]
        next(c for c in chars if c["id"] == face+"surface")["findings"] = ["F1"]
    chars.append(dict(id="eye_appeal",side="both",group="eye_appeal",
                      findings=["F1","F1"],human_required=True))
    features = {f["id"]:f for f in calculate_confidence(data)["features"]}
    assert features["frontsurface"]["imperfections"][0]["measurement"]["width_mm"] == .1
    assert features["backsurface"]["imperfections"][0]["measurement"]["width_mm"] == .5
    assert features["frontsurface"]["confidence"] < features["backsurface"]["confidence"]
    assert [f["side"] for f in features["eye_appeal"]["imperfections"]] == ["front", "back"]


@pytest.mark.parametrize("group,key", [("corners","radius_mm"),("edges","roughness_rms_mm")])
def test_outline_survives_unavailable_wear_without_condition_credit(group, key):
    data = measured_sample()
    item = next(c for c in data["gem"]["characteristics"] if c["id"] == "front"+group)
    item.update(status="not_assessable",impact="open",roi_state="no",detail={key: 0.})
    def feature():
        return next(f for f in calculate_confidence(data)["features"] if f["id"] == item["id"])
    result = feature()
    assert result["measurement"] == {key:0.}
    assert result["assessment_scope"] == "partial"
    assert result["execution_status"] == "unable_to_assess"
    assert result["confidence"] == 0 and result["grade_ceiling"] is None
    data["photo_analysis"]["photos"][0]["usable"] = False
    assert feature()["measurement"] is None
    data["photo_analysis"]["photos"][0]["usable"] = True
    item.update(detail=None)
    assert feature()["assessment_scope"] == "unable_to_assess"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, True, "invalid"])
def test_invalid_clipping_does_not_mean_unobstructed_surface(bad):
    data = measured_sample()
    data["front"]["surface"]["glare"]["clipped_fraction"] = bad
    report = calculate_confidence(data)["categories"]
    assert report["front_surface"]["evaluated"] == 0
    assert report["front_surface"]["confidence"] is None
    assert report["back_surface"]["confidence"] > 0
