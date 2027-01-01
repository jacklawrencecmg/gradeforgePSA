"""Perimeter measurements and grade limitations must retain their actual source."""
import pytest

from gradeforge.gem import analyze_gem
from tests.gem_fixtures import finding, result, side


def test_back_centering_still_limits_when_front_unavailable():
    report = analyze_gem(result(front=side(measurable=False), back=side("back", pct=82)))
    assert report["grade_ceiling"]["optimistic"] == 9
    assert report["dominance"]["binding_characteristics"] == ["centering"]
    assert report["most_likely"]["grade"] is None
    assert "front_centering" in report["most_likely"]["decision_blockers"]["unresolved_characteristics"]


def test_multiple_flaws_do_not_blame_clean_centering():
    marks = [finding("front", "corner_whitening", "corner_tr", status="confirmed"),
             finding("front", "edge_whitening", "edge_top", status="confirmed")]
    report = analyze_gem(result(front=side(findings=marks)))
    assert report["dominance"]["binding_characteristics"] == ["multiple_flaw_sites"]


@pytest.mark.parametrize("state", ["yes", "no", "partial"])
def test_primary_geometry_requires_inspected_region(state):
    face = side("back", corners=state, edges=state)
    face["wear"]["corners"][0]["radius_mm"] = 0.18
    report = analyze_gem(result(back=face))
    by_id = {c["id"]: c for c in report["characteristics"]}
    for region, name, value in [("back_corner_tl", "radius_mm", 0.18),
                                ("back_edge_top", "roughness_rms_mm", 0.02)]:
        item = by_id[region]
        if state == "yes":
            assert item["detail"][name] == value
            assert item["status"] == "clear"
        else:
            assert item["detail"] is None
            assert item["impact"] == "open"
