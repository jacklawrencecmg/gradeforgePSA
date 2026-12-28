"""Mechanics of image measurements, without physical dimensions or grade truth."""
import pytest

from gradeforge.twin_defects import inventory, category_review
from .test_twin_defects import finding, report


def reviewed(**kwargs):
    return finding(status="confirmed", review={"action": "confirm"}, **kwargs)


def edge(fid, start, span, target="edge_top", **kwargs):
    box = [start, 0, span, 5] if target == "edge_top" else [0, start, 4, span]
    return reviewed(id=fid, category="edge_notch", target=target, box=box,
                    detector={"id": "edge.edge_notch"}, **kwargs)


def test_reviewed_edge_union_preserves_sites_without_double_counting():
    rows = inventory(report(edge("a", 3, 15), edge("b", 15, 10),
                            edge("c", 30, 5), edge("d", 40, 20, "edge_left")), "copy")
    assert len(rows) == 4
    review, = category_review(rows)
    assert review["reviewed_edge_span_fraction"] == pytest.approx({"edge_top": .27, "edge_left": .10})
    assert review["reviewed_regions"] == ["edge_left", "edge_top"]
    assert review["strongest_reviewed_label"] == "minor"
    assert all(r["physical_dimensions"] is None and r["severity_level"] is None for r in rows)


def test_uncertain_measurements_never_become_minor_by_default():
    rows = inventory(report(edge("a", 3, 15, severity_interval=["minor", "moderate"]),
                            edge("b", 15, 10, registration_uncertainty_unavailable=True)), "copy")
    assert all(r["severity"] == "unresolved" for r in rows)
    review, = category_review(rows)
    assert not review["reviewed_edge_span_fraction"]
    assert review["strongest_reviewed_label"] is None
    assert "boundary" in rows[0]["severity_rationale"]
    assert "alignment" in rows[1]["severity_rationale"]


def test_normalized_measurements_separate_nominal_scale_and_registration():
    r = report(finding(measurements={"length_mm": 5, "width_px": 2},
                       measurement_intervals={"length_mm": {"lower": 4.8, "upper": 5.2}}))
    r["front"]["detection"].update(px_per_mm=2)
    row, = inventory(r, "copy")
    geometry = row["geometry_evidence"]
    assert geometry["length_in_canvas_widths"] == pytest.approx(.1)
    assert geometry["registration_span_in_canvas_widths"] == pytest.approx([.096, .104])
    assert geometry["line_width_in_canvas_widths"] == pytest.approx(.02)
    assert geometry["scale"] == "rectified_image"
    assert row["severity"] == "unresolved" and row["physical_dimensions"] is None


def test_box_cannot_manufacture_area_or_length():
    r = report(finding(category="surface_relief_dipole",
                       measurements={"positive_area_px": 10, "negative_area_px": 15}))
    row, = inventory(r, "copy")
    assert row["geometry_evidence"]["response_fraction"] == pytest.approx(25/20000)
    assert "length_in_canvas_widths" not in row["geometry_evidence"]
    assert "depth" not in row["geometry_evidence"]
    assert row["physical_dimensions"] is None


@pytest.mark.parametrize("overrides", [
    {"resolvability": {"at_resolution_limit": True}},
    {"box": None}, {"classification": "indeterminate_resolution"},
])
def test_bad_geometry_retains_review_without_promoting_measurement(overrides):
    row, = inventory(report(reviewed(**overrides)), "copy")
    assert row["review_status"] == "confirmed" and row["severity"] == "unresolved"
    assert row["geometry_evidence"] is None


def test_disagreement_missing_primary_and_rejections():
    rows = inventory(report(reviewed(), reviewed(id="g", severity="moderate")), "copy")
    assert all(r["severity"] == "unresolved" and r["conflicts"] for r in rows)
    r = report(reviewed())
    r["photo_analysis"]["photos"][0]["verified_evidence"] = False
    row, = inventory(r, "copy")
    assert row["severity"] == "unresolved" and row["geometry_evidence"] is None
    assert category_review(inventory(report(finding(status="rejected")), "copy")) == []


def test_corner_band_is_not_area_of_physical_damage():
    row, = inventory(report(reviewed(category="corner_whitening", target="corner_tl",
                                     measurements={"whitening_fraction": .15})), "card1")
    assert row["geometry_evidence"]["near_white_band_fraction"] == .15
    assert "15.0% of the inspected corner band" in row["measurement_scope"]
    assert row["physical_dimensions"] is None


def test_nonfinite_degree_and_unsupported_calibration_do_not_enable_measurements():
    r = report(reviewed(measurements={"length_mm": float("nan"), "width_px": -1}))
    r["front"]["detection"].update(px_per_mm=20)
    r["absolute_scale"] = 1.234
    row, = inventory(r, "copy")
    assert row["geometry_evidence"] is None and row["physical_dimensions"] is None
