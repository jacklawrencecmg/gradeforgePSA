"""Real CV pipeline coverage (synthetic photographs, no mocked detectors)."""
import json
import numpy as np
import cv2

from gradeforge.analyze import analyze_card
from gradeforge.cv.view_analysis import CHECKS, new_view, inspect_pixels, summarize_views
from . import synth


def test_all_23_uploads_are_recorded_even_when_registration_fails():
    # Failed full-card detection must not silently drop any submitted close-up.
    img = np.full((80, 80, 3), 127, dtype=np.uint8)
    data = cv2.imencode(".png", img)[1].tobytes()
    slots = ("corner_tl", "corner_tr", "corner_bl", "corner_br",
             "edge_top", "edge_bottom", "edge_left", "edge_right")
    fm = [("front-closeup.png", data)] + [(s+".png", data, s) for s in slots] + [("detail.png", data, "surface")]
    bm = [("back-closeup.png", data)] + [(s+".png", data, s) for s in slots]
    result, _ = analyze_card(data, data, [data, data], None, fm, bm)
    ledger = result["photo_analysis"]
    assert ledger["photo_count"] == 23
    assert ledger["registered_checks"] >= 48
    assert sum(ledger["counts"].values()) == 23 * len(CHECKS)
    assert ledger["photos_with_measurements"] == 23
    assert ledger["photos_used"] == 0
    assert result["analysis_confidence"]["projection_supported"] is False
    assert all(set(p["checks"]) == set(CHECKS) for p in ledger["photos"])
    json.dumps(result, allow_nan=False)


def test_diagnostics_are_actual_pixel_measurements_and_unavailable_geometry():
    image = np.zeros((120, 100, 3), dtype=np.uint8)
    row = new_view(b"a", "front", "macro1", "corner_tl")
    inspect_pixels(row, image)
    assert row["checks"]["width_px"]["value"] == 100
    assert row["checks"]["luminance_mean"]["value"] == 0
    assert row["checks"]["centering_horizontal"]["status"] == "unable_to_assess"
    image[:, ::2] = 180
    other = new_view(b"b", "front", "macro2", "corner_tr")
    inspect_pixels(other, image)
    assert other["checks"]["luminance_mean"]["value"] > 0
    assert other["checks"]["laplacian_variance"]["value"] > row["checks"]["laplacian_variance"]["value"]
    assert summarize_views([row, other])["photo_count"] == 2


def test_valid_full_card_pipeline_returns_measurements():
    card, mask = synth.make_card()
    data = synth.encode(synth.photograph(card, mask))
    result, _ = analyze_card(data, None)
    assert result["front"]["ok"]
    row = result["photo_analysis"]["photos"][0]
    assert row["checks"]["card_detected"]["value"] == 1
    assert row["checks"]["card_width_px"]["value"] > 0
    assert row["status"] == "evaluated"
    json.dumps(result, allow_nan=False)
