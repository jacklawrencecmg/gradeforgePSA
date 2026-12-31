"""Smart Scan readiness, camera negotiation and capture limits.

These checks exercise decisions. They do not treat a field name as proof
that a grade, a still photograph, or a clean corner exists.
"""
from gradeforge.scan_session import (
    MAX_AUTOMATIC_CAPTURES,
    motion_cue,
    near_duplicate,
    negotiate_camera,
    readiness,
)


def _sides(ready=True, structure="visible"):
    face = {
        "ready": {key: ready for key in ("centering", "corners", "edges", "surface")},
        "structure": structure,
        "suggestions": [],
        "limitations": [],
    }
    return {"front": dict(face), "back": dict(face)}


def test_camera_report_keeps_video_and_still_apart_and_does_not_upscale():
    report = negotiate_camera({
        "requested_width": 8000,
        "requested_height": 6000,
        "negotiated_width": 1920,
        "negotiated_height": 1080,
        "video_width": 1920,
        "video_height": 1080,
        "supports": {"image_capture": False, "torch": False, "zoom": "not-a-bool"},
    })
    assert report["requested"] == {"width": 8000, "height": 6000}
    assert report["negotiated"] == {"width": 1920, "height": 1080}
    assert report["delivered"]["still_width"] is None
    assert report["video_pixels"] == 1920 * 1080
    assert report["still_pixels"] is None
    assert report["video_is_still"] is False
    assert report["upscaling"] is False
    assert report["supports"] == {"image_capture": False, "torch": False, "zoom": True}
    assert "not a higher-resolution still" in report["note"]
    assert "focus_mode" not in report["supports"]


def test_missing_camera_does_not_invent_a_resolution():
    report = negotiate_camera({})
    assert report["delivered"]["video_width"] is None
    assert "Upload a full-resolution photo" in report["note"]
    assert negotiate_camera(None)["upscaling"] is False


def test_higher_still_is_not_described_as_the_video_frame():
    report = negotiate_camera({
        "video_width": 1920, "video_height": 1080,
        "still_width": 4000, "still_height": 3000,
        "supports": {"image_capture": True},
    })
    assert report["still_pixels"] > report["video_pixels"]
    assert "higher-resolution still" in report["note"]
    assert report["video_is_still"] is False


def test_tilt_without_movement_is_not_a_new_view():
    assert motion_cue(0, 0, tilt=0.2, translated=False).startswith("Tilt gently")
    assert motion_cue(0.01, -0.01) == "Hold steady."
    assert motion_cue(0.2, 0.01) == "Move slightly left."
    assert motion_cue(-0.2, 0.05) == "Move slightly right."
    assert motion_cue(0.01, 0.2) == "Move toward the top."
    assert motion_cue(0.01, -0.3) == "Move toward the bottom."


def test_near_duplicate_frames_are_rejected_and_malformed_signatures_are_not():
    assert near_duplicate([0, 0, 0], [0.01, 0, -0.01]) is True
    assert near_duplicate([0, 0], [1, 1]) is False
    assert near_duplicate([0], [0, 0]) is False
    assert near_duplicate(["a"], ["b"]) is False
    assert near_duplicate(None, [0]) is False


def test_unseen_side_is_not_clean_and_grade_is_not_issued():
    report = readiness({"front": _sides()["front"]}, photos=1, experience="flat")
    assert report["status"] == "needs_flip"
    assert report["grade_available"] is False
    assert report["crops_counted_as_photographs"] is False
    assert report["photographs"] == 1
    back = {item["id"]: item for item in report["characteristics"] if item["side"] == "back"}
    assert back["back_corners"]["status"] == "not_observed"
    assert "not treated as clean" in back["back_corners"]["reason"] or "No accepted" in back["back_corners"]["reason"]
    assert "grade probability" in report["coverage_meaning"]
    assert report["coverage"] < 1


def test_outline_only_is_measurable_not_confirmed_wear():
    report = readiness(_sides(ready=False, structure="visible_outline_only"), photos=2)
    structure = next(item for item in report["characteristics"] if item["id"] == "front_structure")
    assert structure["status"] == "measurable"
    assert "Wear is not confirmed" in structure["reason"]
    assert report["grade_available"] is False
    assert report["status"] == "collecting"


def test_ready_evidence_can_be_analyzed_without_claiming_a_grade():
    report = readiness(_sides(ready=True, structure="visible"), photos=4, experience="upload")
    assert report["status"] == "ready_to_analyze"
    assert report["next"] is None
    assert report["grade_available"] is False
    assert report["unresolved"] == []
    assert "numerical grade appears only" in report["summary"]


def test_capture_limit_stops_the_loop_and_keeps_the_unresolved_item():
    sides = _sides(ready=False)
    sides["front"]["suggestions"] = [
        {"slot": "angled_1", "priority": 40, "message": "Tilt the front under a different light.", "category": "surface"},
        {"slot": "angled_1", "priority": 40, "message": "duplicate slot", "category": "surface"},
    ]
    report = readiness(sides, photos=3, captures=MAX_AUTOMATIC_CAPTURES)
    assert report["status"] == "stopped"
    assert report["capture_limit_reached"] is True
    assert report["next"] is None
    assert report["automatic_capture_limit"] == 12
    assert "front_surface" in report["unresolved"]
    assert report["grade_available"] is False


def test_stand_obstruction_is_not_marked_clean_and_one_action_is_chosen():
    sides = _sides(ready=True)
    sides["front"]["suggestions"] = [
        {"slot": "front_corner_tl", "priority": 10, "message": "Closer corner.", "category": "corners"},
        {"slot": "angled_1", "priority": 80, "message": "Change the light.", "category": "surface"},
    ]
    report = readiness(sides, photos=2, experience="stand", obstructed=("front_corners",))
    corners = next(item for item in report["characteristics"] if item["id"] == "front_corners")
    assert corners["status"] == "not_observed"
    assert "not treated as clean" in corners["reason"]
    assert report["next"]["slot"] == "angled_1"
    assert any("stand" in note.lower() for note in report["limitations"])
    assert report["status"] != "ready_to_analyze"
    assert report["camera"] is None


def test_camera_facts_attach_without_becoming_a_grade():
    report = readiness(_sides(), photos=2, camera={"video_width": 1280, "video_height": 720,
                                                    "supports": {"image_capture": False}})
    assert report["camera"]["video_pixels"] == 1280 * 720
    assert report["grade_available"] is False
    assert report["camera"]["upscaling"] is False
