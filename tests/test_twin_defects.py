from copy import deepcopy

import pytest

from gradeforge.twin_defects import inventory


def finding(**overrides):
    f = dict(id="f001", side="front", target="artwork", box=[10, 20, 5, 30],
             category="surface_relief_line", severity="minor", status="candidate",
             classification="physical_probable_relief", measurements={"length_mm": 1.2},
             detector={"id": "relief"}, resolvability={"at_resolution_limit": False},
             support={"per_image": [dict(role=role, valid=True, present=True)
                                    for role in ("primary", "light1")]})
    return {**f, **overrides}


def report(*findings):
    return dict(front=dict(ok=True, findings=list(findings), detection={"canvas": [100, 200]},
                           registration={"lighting_stack": {"diversity_ok": True}}),
                gem={"characteristics": [dict(id="front_linear_marks", impact="possible",
                                             findings=["f001"])]},
                photo_analysis={"photos": [dict(side="front", role=role, verified_evidence=True,
                                               sha256=sha*64) for role, sha in
                                           (("primary", "a"), ("light1", "b"))]})


def test_correlated_detectors_do_not_create_new_defects_or_exposures():
    result = report(finding(), finding(id="f002", detector={"id": "line"}),
                    finding(id="f003", box=[11, 20, 5, 30]))
    original = deepcopy(result)
    first, nearby = inventory(result, "card1")
    assert result == original
    assert first["box"] == [.1, .1, .05, .15]
    assert first["aliases"] == ["f002"] and len(first["detectors"]) == 2
    assert first["id"] != nearby["id"] and len(first["sources"]) == 2
    assert first["grade_impacts"] == [{"characteristic": "front_linear_marks", "impact": "possible"}]
    assert first["status"] == "probable" and first["severity"] == "unresolved"
    assert first["physical_dimensions"] is None and first["severity_level"] is None
    assert first["id"] != inventory(result, "card2")[0]["id"]
    result["front"]["findings"].reverse()
    assert first["id"] in {r["id"] for r in inventory(result, "card1")}


@pytest.mark.parametrize("change", [dict(duplicate_of="primary"), dict(sha256="a"*64),
                                    dict(side="back"), dict(verified_evidence=False)])
def test_independent_sources_required(change):
    result = report(finding())
    result["photo_analysis"]["photos"][1].update(change)
    row, = inventory(result, "card1")
    assert row["sources"] == ["a"*64] and row["status"] == "suspected"


def test_visibility_disagreement_does_not_erase_or_confirm_damage():
    f = finding()
    f["support"]["per_image"][1]["present"] = False
    row, = inventory(report(f), "card1")
    assert row["status"] == "suspected" and row["not_seen_in"] == ["b"*64]
    g = finding(id="f002")
    g["support"]["per_image"][0]["present"] = False
    row, = inventory(report(f, g), "card1")
    assert row["status"] == "suspected"


def test_lighting_resolution_and_geometry_are_independent():
    r = report(finding())
    r["front"]["registration"]["lighting_stack"]["diversity_ok"] = False
    assert inventory(r, "card1")[0]["status"] == "suspected"
    for box in (None, [0, 0, 0, 1], [0, float("nan"), 1, 1], [97, 0, 8, 2]):
        row, = inventory(report(finding(box=box)), "card1")
        assert row["box"] is None and row["status"] == "not_assessable"


def test_conflicting_reviews_and_uncertain_severity():
    f = finding(status="confirmed", review={"action": "confirm"})
    row, = inventory(report(f), "card1")
    assert row["status"] == "confirmed" and row["severity"] == "minor"
    f["severity_interval"] = ["minor", "moderate"]
    updated, = inventory(report(f), "card1")
    assert row["id"] == updated["id"] and updated["severity"] == "unresolved"
    a, b = inventory(report(f, finding(id="f002", status="rejected")), "card1")
    assert a["status"] == b["status"] == "contradicted"
    assert a["conflicts"] == ["f002"] and b["conflicts"] == ["f001"]


def test_glare_and_missing_photos_are_not_clean_findings():
    assert inventory({}, "card1") == []
    row, = inventory(report(finding(classification="artifact_glare")), "card1")
    assert row["status"] == "rejected" and row["severity_level"] is None
