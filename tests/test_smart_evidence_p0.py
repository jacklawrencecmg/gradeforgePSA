"""Synthetic submission controls. No PSA ground truth is implied."""
import pytest

from gradeforge.analyze import analyze_card
from gradeforge.integrity import REQUIRED
from gradeforge.smart_capture import inputs_for
from tests.synth import comprehensive_photos, reverse_exposure


def submission(count, duplicate=False):
    photos = comprehensive_photos()
    if count == 24:
        photos["back_light_1"] = reverse_exposure()
    if count == 13:
        photos = {k: photos[k] for k in REQUIRED}
    if count in (2, 4, 7):
        keys = ["front_full", "back_full"]
        if count == 4:
            photos["back_light_1"] = reverse_exposure()
            keys.extend(["angled_1", "back_light_1"])
        if count == 7:
            keys.extend(["front_corner_tl", "front_edge_left", "back_corner_br"])
            photos.update(front_closeup=photos["angled_1"], back_closeup=reverse_exposure())
            keys.extend(["front_closeup", "back_closeup"])
        photos = {k: photos[k] for k in keys}
    assert len(photos) == count
    if duplicate:
        photos = {key: photos["back_full" if key.startswith("back_") else "front_full"]
                  for key in photos}
    f, fl, fm = inputs_for(photos, "front")
    b, bl, bm = inputs_for(photos, "back")
    result, _ = analyze_card(f, b, fl, bl, fm, bm, submission={"mode": "smart"})
    inventory = result["photo_analysis"]["photos"]
    assert len(inventory) == count
    assert {row["container"] for row in inventory} == set(photos)
    assert sum(bool(row["verified_evidence"]) for row in inventory) == result["integrity"]["verified_photos"]
    return result


@pytest.mark.parametrize("duplicate", [False, True])
def test_seven_photo_recovery(duplicate):
    result = submission(7, duplicate)
    integrity = result["integrity"]
    assert integrity["verified_photos"] == (2 if duplicate else 7)
    for side in ("front", "back"):
        stack = result[side]["registration"]["lighting_stack"]
        assert stack["images"] == (1 if duplicate else 2)
        assert bool(stack["diversity_ok"]) is not duplicate
    confidence = result["analysis_confidence"]
    screens = {f["id"]: f["photo_screen"] for f in confidence["features"] if "photo_screen" in f}
    assert confidence["review_features_screened"] == len(screens)
    assert all(f["assessment_scope"] == "human_review" and f["grade_ceiling"] is None
               for f in confidence["features"] if "photo_screen" in f)
    if duplicate:
        assert "back_finish" not in screens and "front_print_lines" not in screens
        assert not confidence["grade_available"]
        assert integrity["outcome"] == "partial"
        assert integrity["next_photo"]
        assert all(row["limitation"] for row in result["photo_analysis"]["photos"]
                   if not row["verified_evidence"])
    else:
        assert len(screens) == 9
        assert confidence["features_evaluated"] == 22
        assert confidence["features_total"] == 31
        assert screens["front_finish"]["sources"] == ["front_full", "front_closeup"]
        assert screens["back_print_lines"]["sources"] == ["back_full", "back_closeup"]
        assert not confidence["grade_available"]
        assert not integrity.get("next_photo")
        assert not confidence["projection_limitations"]
        assert confidence["categories"]["surface"]["evaluated"] > 0


def test_unmatched_and_duplicate_views_warn_before_submission():
    from gradeforge.smart_capture import advise
    rows = [
        dict(role="macro1", slot="edge_top", decoded=True, usable=True, region_verified=False),
        dict(role="light1", decoded=True, duplicate_of="primary"),
    ]
    advice = advise("front", dict(ok=False, view_analysis=rows),
                    {"front_full", "front_edge_top", "angled_2"}, [])
    warnings = advice["photo_warnings"]
    assert "artwork" in warnings["front_edge_top"]
    assert "duplicate" in warnings["angled_2"].lower()


if __name__ == "__main__":
    # python -m tests.test_smart_evidence_p0
    import json
    import time
    import cv2

    cv2.setNumThreads(1)
    for count in (2, 4, 7, 13, 23, 24):
        for duplicate in ([False, True] if count > 2 else [False]):
            started = time.monotonic()
            result = submission(count, duplicate)
            confidence = result["analysis_confidence"]
            integrity = result["integrity"]
            if duplicate:
                assert integrity["verified_photos"] == 2
                assert not confidence["grade_available"]
            print(json.dumps(dict(photos=count, repeated_extras=duplicate,
                                  verified=integrity["verified_photos"],
                                  assessed=confidence["features_evaluated"],
                                  available=confidence["grade_available"],
                                  outcome=integrity["outcome"],
                                  seconds=round(time.monotonic()-started, 3))), flush=True)


@pytest.mark.parametrize("duplicate", [True, False])
def test_four_photo_reliability_and_actions(duplicate):
    result = submission(4, duplicate)
    confidence = result["analysis_confidence"]
    integrity = result["integrity"]
    surface = confidence["categories"]["surface"]
    assert integrity["verified_photos"] == (2 if duplicate else 4)
    assert bool(surface["evaluated"]) is not duplicate
    assert (surface["measured_reliability"] is None) is duplicate
    assert len(confidence["recommendations"]) <= 1
    assert confidence["recommendations"] == [s["how"] for s in result["plain"]["next_steps"] if s["kind"]=="photo"]
    if duplicate:
        assert not confidence["grade_available"]
        assert integrity["next_photo"]["message"] in confidence["recommendations"]
    else:
        assert all(surface["measured_by_side"].values())
        assert surface["human_review"] > 0
