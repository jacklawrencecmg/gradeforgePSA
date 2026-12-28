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


def measured_sample():
    data = sample()
    views = []
    for name in ("front", "back"):
        reg = data[name]["registration"]
        for macro in reg["macros"]:
            macro.update(inlier_ratio=.9, residual_shift_px=.2)
        roles = [("primary", name), ("light1", name+"angle")]
        roles += [(f"macro{i+1}", m["sha256"]) for i, m in enumerate(reg["macros"])]
        for role, digest in roles:
            values = {"laplacian_variance": 55, "highlight_fraction": 0., "shadow_fraction": .01,
                      "registered_ssim": .95, "registered_gradient_agreement": .95,
                      "centering_horizontal": 51., "centering_uncertainty": .5}
            views.append({"side": name, "role": role, "sha256": digest, "status": "evaluated",
                          "region_verified": True, "usable": True, "resolution": [1600, 2000],
                          "checks": {k: {"status": "evaluated", "value": v} for k, v in values.items()}})
    data["photo_analysis"] = {"photos": views}
    return data


def test_measured_agreement_and_failure_deductions():
    baseline = calculate_confidence(measured_sample())
    for change in (
        lambda v: v["checks"]["registered_gradient_agreement"].update(value=-1),
        lambda v: v["checks"]["registered_ssim"].update(value=.2),
        lambda v: v["checks"]["centering_horizontal"].update(value=60.),
        lambda v: v["checks"]["registered_ssim"].update(status="failed"),
        lambda v: v.update(usable=False),
        lambda v: v.update(region_verified=False),
        lambda v: v.update(sha256="front"),
    ):
        data = measured_sample()
        change(data["photo_analysis"]["photos"][1])
        result = calculate_confidence(data)
        assert result["score"] < baseline["score"]
        assert result["features_evaluated"] == baseline["features_evaluated"]
        assert result["calibrated"] is False


def test_duplicate_primary_and_missing_evidence_never_support_projection():
    for change in ({"sha256": "front"}, {"usable": False}, {"status": "failed"}):
        data = measured_sample()
        next(v for v in data["photo_analysis"]["photos"] if v["side"] == "back").update(change)
        c = calculate_confidence(data)
        assert c["required_photos_usable"] == 7
        assert c["features_evaluated"] == 4
        assert not c["projection_supported"]


def test_optional_duplicate_does_not_reduce_or_inflate_confidence():
    data = sample()
    score = calculate_confidence(data)["score"]
    data["front"]["registration"]["lighting"].append({"ok": True, "sha256": "frontangle"})
    assert calculate_confidence(data)["score"] == score


def test_review_screen_requires_measured_candidates_and_distinct_usable_evidence():
    from gradeforge.confidence import _screen_review_features
    feature = dict(id="front_finish", side="front", assessment_scope="human_review")
    item = dict(status="evaluated", value=2, compared_views=["primary", "light1"])
    views = [dict(side="front", role="primary", checks={"surface_gloss_variation": item})]
    light = dict(usable=True, container="angled_1")
    evidence = {("front", "primary"): dict(usable=True, container="front_full"),
                ("front", "light1"): light}
    stack = dict(diversity_ok=True)

    def screen():
        row = feature.copy()
        _screen_review_features([row], views, evidence, {"front": {"registration": {"lighting_stack": stack}}})
        return row.get("photo_screen")

    assert screen()["candidates"] == 2
    stack["diversity_ok"] = False
    assert screen() is None
    stack["diversity_ok"] = True
    light["usable"] = False
    assert screen() is None
    light["usable"] = True
    item["status"] = "failed"
    item["value"] = 0
    assert screen() is None
    item["status"] = "evaluated"
    item["value"] = float("nan")
    assert screen() is None
