"""Confidence methodology invariants using controlled evidence, not simulated PSA outcomes."""
from copy import deepcopy

from gradeforge.confidence import WEIGHTS, calculate_confidence, classify


def sample():
    sides = {}
    chars = []
    for name in ("front", "back"):
        sides[name] = {
            "ok": True,
            "detection": {"rectangularity": .99, "source_sha256": name},
            "quality": {"card_width_px": 1600, "sharpness_var": 65, "perspective_skew": .01,
                        "sufficient_for": {"centering": True, "corners": True, "edges": True, "ring_surface": True}},
            "centering": {"measurable": True, "reliable": True, "uncertainty_pct": .5},
            "surface": {"glare": {"clipped_fraction": .005, "border_overexposed": False}},
            "registration": {
                "lighting": [{"ok": True, "cc": .99, "residual_shift_px": .1, "sha256": name+"angle"}],
                "macros": [{"registered": True, "sha256": name+"macro"}] +
                          [{"registered": True, "slot_valid": True, "slot": "corner_"+c, "sha256": name+c}
                           for c in ("tl", "tr", "bl", "br")],
            },
            "completeness": {"rois": [{"id": "centering", "inspectable": "yes"}, {"id": "surface", "inspectable": "yes"}]},
            "findings": [],
        }
        for group in ("centering", "corners", "edges", "surface"):
            chars.append({"id": name+group, "label": name+" "+group, "side": name, "group": group,
                          "status": "clear", "impact": "none", "human_required": False, "roi_state": "yes",
                          "grade_cap": [10,10], "findings": []})
    return {**sides, "gem": {"characteristics": chars, "most_likely": {"grade": 10}}}


def test_weighted_traceability_and_repeatability():
    result = sample()
    c = calculate_confidence(result)
    assert c == calculate_confidence(deepcopy(result))
    assert sum(WEIGHTS.values()) == 100
    assert c["score"] == round(sum(b["contribution"] for b in c["breakdown"]), 1)
    assert c["required_photos_usable"] == 13
    assert 0 <= c["score"] <= 100 and c["calibrated"] is False
    assert c["features_evaluated"] == 8
    assert c["classification"] == classify(c["score"])


def test_quality_missing_conflicts_and_feature_failure_reduce_confidence():
    base = sample()
    initial = calculate_confidence(base)["score"]
    for change in (
        lambda r: r["front"]["quality"].update(sharpness_var=0),
        lambda r: r["front"]["quality"].update(card_width_px=200),
        lambda r: r["front"]["surface"]["glare"].update(clipped_fraction=.5),
        lambda r: r["front"]["registration"]["macros"].pop(),
        lambda r: r["front"]["registration"]["lighting"][0].update(ok=False),
        lambda r: r["front"]["centering"].update(uncertainty_pct=4, reliable=False),
        lambda r: r["gem"]["characteristics"][0].update(status="failed", impact="open"),
        lambda r: r["back"].update(ok=False),
    ):
        result = deepcopy(base)
        change(result)
        assert calculate_confidence(result)["score"] < initial


def test_duplicate_wrong_region_and_unassessable_feature():
    base = sample()
    baseline = calculate_confidence(base)
    base["front"]["registration"]["macros"][1]["sha256"] = "front"
    base["back"]["registration"]["macros"][1]["slot_valid"] = False
    base["gem"]["characteristics"][1].update(human_required=True)
    c = calculate_confidence(base)
    assert c["required_photos_usable"] == 11
    assert c["score"] < baseline["score"]
    assert c["features"][1]["execution_status"] == "unable_to_assess"
    assert c["features"][1]["confidence"] == 0
    assert any("Duplicate" in p["reason"] for p in c["required_photos"])


def test_condition_independent_and_empty():
    base = sample()
    good = calculate_confidence(base)
    base["gem"]["most_likely"]["grade"] = 4
    for c in base["gem"]["characteristics"]:
        c.update(grade_cap=[4,4], status="blocks_10", impact="block")
    damaged = calculate_confidence(base)
    assert damaged["score"] == good["score"]
    assert calculate_confidence({})["score"] == 0
    assert not calculate_confidence({})["projection_supported"]
    assert classify(95) == "Exceptional Confidence"
    assert classify(60) == "Low Confidence"
    assert classify(59.9) == "Insufficient Confidence"
