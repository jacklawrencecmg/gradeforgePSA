"""Readiness must not infer unobserved structure or ask for impossible captures."""
import pytest
from gradeforge.scan_session import MAX_AUTOMATIC_CAPTURES, negotiate_camera, readiness


def faces():
    return {side: {"ready": dict(centering=True, corners=True, edges=True, surface=True),
                   "structure": "visible_outline_only"} for side in ("front", "back")}


def test_outline_only_allows_analysis_without_claiming_hidden_structure():
    result = readiness(faces(), photos=2)
    assert result["status"] == "ready_to_analyze"
    assert result["unresolved"] == ["front_structure", "back_structure"]
    assert result["grade_available"] is False


@pytest.mark.parametrize("bad", ["unavailable", "unknown", "failed", False, None])
def test_missing_or_failed_outline_is_not_ready(bad):
    sides = faces()
    sides["back"]["structure"] = bad
    result = readiness(sides, photos=2)
    assert result["status"] != "ready_to_analyze"
    assert "back_structure" in result["unresolved"]
    assert "limited" in result["summary"].lower()
    assert result["next"] is None


def test_stand_blocking_whole_side_hides_structure_too():
    result = readiness(faces(), photos=2, experience="stand", obstructed=["back_stand"])
    assert all(item["status"] == "not_observed" for item in result["characteristics"]
               if item["side"] == "back")
    assert result["status"] != "ready_to_analyze"


def test_retake_first_before_flip():
    sides = faces()
    sides.pop("back")
    sides["front"]["ready"] = {}
    sides["front"]["suggestions"] = [dict(slot="front_full", priority=100, message="Retake front.")]
    result = readiness(sides, photos=1)
    assert result["status"] == "collecting"
    assert result["summary"] == "Retake front."
    assert result["next"]["slot"] == "front_full"


def test_upload_does_not_stop_at_automatic_shutter_limit():
    sides = faces()
    sides["back"]["ready"]["surface"] = False
    sides["back"]["suggestions"] = [dict(slot="back_light_1", priority=90)]
    result = readiness(sides, photos=MAX_AUTOMATIC_CAPTURES+1, experience="upload")
    assert not result["capture_limit_reached"]
    assert result["next"]["slot"] == "back_light_1"


def test_malformed_camera_resolution_does_not_create_pixels():
    report = negotiate_camera({"video_width":float("inf"),"video_height":100.25})
    assert report["video_pixels"] is None
    assert report["delivered"]["video_width"] is None
    assert report["delivered"]["video_height"] is None
    assert report["requested"] == {"width":None, "height":None}
