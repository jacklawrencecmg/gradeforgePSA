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

def test_optical_diagnostics_respond_to_real_directional_texture():
    from gradeforge.cv.optical import optical_metrics
    y,x = np.mgrid[:160,:160]
    vertical = (127 + 70*np.sin(2*np.pi*x/6)).astype(np.uint8)
    horizontal = vertical.T.copy()
    valid = np.ones(vertical.shape, bool)
    a,b = optical_metrics(vertical,valid),optical_metrics(horizontal,valid)
    assert a["gabor_orientation_0"] > a["gabor_orientation_90"]
    assert b["gabor_orientation_90"] > b["gabor_orientation_0"]
    assert abs(sum(a[f"frequency_{band}_fraction"] for band in ("low","mid","high"))-1)<1e-6
    assert 0 <= a["texture_lbp_uniform_fraction"] <= 1
    assert optical_metrics(vertical,np.zeros_like(valid)) == {}


def test_registered_comparison_changes_with_pixels():
    from gradeforge.cv.optical import compare_registered
    rng = np.random.default_rng(17)
    gray = rng.integers(30,220,(120,120),dtype=np.uint8)
    image = cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
    changed = image.copy()
    changed[30:90,30:90] = 120
    valid = np.ones(gray.shape,bool)
    same = compare_registered(image,image,valid)
    different = compare_registered(image,changed,valid)
    assert same["registered_ssim"] > .999
    assert same["registered_gradient_agreement"] > .999
    assert different["registered_ssim"] < same["registered_ssim"]
    assert compare_registered(image,image,np.zeros_like(valid)) == {}


def test_optical_checks_in_photo_ledger_only_with_verified_region():
    image = np.tile(np.arange(120,dtype=np.uint8),(120,1))
    image = cv2.cvtColor(image,cv2.COLOR_GRAY2BGR)
    row = new_view(b"a","front","macro1")
    inspect_pixels(row,image)
    assert row["checks"]["gabor_orientation_0"]["status"] == "unable_to_assess"
    row = new_view(b"b","front","macro1")
    inspect_pixels(row,image,mask=np.ones(image.shape[:2],np.uint8)*255)
    assert row["checks"]["gabor_orientation_0"]["status"] == "evaluated"
    assert row["checks"]["registered_ssim"]["status"] == "unable_to_assess"

def test_independent_local_inspection_and_heatmap():
    from gradeforge.cv.local_inspection import inspect_local
    clean=np.full((160,160,3),120,np.uint8)
    marked=clean.copy()
    cv2.line(marked,(35,80),(125,80),(210,210,210),2)
    mask=np.ones(clean.shape[:2],np.uint8)*255
    a,b=inspect_local(clean,mask),inspect_local(marked,mask)
    assert a["candidate_count"] == 0
    assert b["measurements"]["local_linear_candidate_count"] >= 1
    assert b["measurements"]["local_candidate_coverage"] > 0
    assert len(b["heatmap"]) == 16
    assert any(x and x>0 for row in b["heatmap"] for x in row)
    assert inspect_local(marked,np.zeros_like(mask)) is None
    row=new_view(b"sample","front","macro1","corner_tl")
    inspect_pixels(row,marked,mask=mask)
    assert row["checks"]["local_linear_candidate_count"]["status"] == "evaluated"
    assert row["local_inspection"]["coordinate_space"] == "inspected_image_normalized"
    assert row["checks"]["centering_horizontal"]["status"] == "unable_to_assess"

def test_local_heatmap_preview_uses_same_image_coordinates():
    import base64
    from gradeforge.cv.local_inspection import inspect_local
    img=np.full((160,100,3),120,np.uint8)
    mask=np.ones((160,100),np.uint8)
    mask[:20]=0
    img[70:75,40:60]=220
    out=inspect_local(img,mask)
    assert out and len(out["heatmap"])==16
    data=np.frombuffer(base64.b64decode(out["preview_jpeg_base64"]),dtype=np.uint8)
    preview=cv2.imdecode(data,cv2.IMREAD_COLOR)
    assert preview.shape[:2]==(160,100)
    assert preview[5,50].mean()>220
    assert preview[100,50].mean()<140


def test_registration_exception_does_not_drop_later_photos(monkeypatch):
    from gradeforge.cv import pipeline
    card, mask = synth.make_card()
    data = synth.encode(synth.photograph(card, mask))
    def fail(*args, **kwargs):
        raise cv2.error("synthetic registration failure")
    monkeypatch.setattr(pipeline, "register_orb", fail)
    monkeypatch.setattr(pipeline, "register_ecc", fail)
    light = synth.encode(synth.photograph(card, mask, seed=12))
    result, _ = analyze_card(data, None, [light], None,
                             [("corner.png", synth.encode(card[:420, :400]), "corner_tl"),
                              ("detail.png", synth.encode(card[300:900, 200:800]), "surface")], None)
    assert "Registration failed" in result["front"]["registration"]["lighting"][0]["reason"]
    assert all("registration failed" in m["reason"] for m in result["front"]["registration"]["macros"])
    ledger = result["photo_analysis"]
    assert ledger["photo_count"] == 4
    assert ledger["photos_with_measurements"] == 4
    assert ledger["photos_used"] == 1
    assert all(not row["usable"] for row in ledger["photos"] if row["role"] != "primary")
    json.dumps(result, allow_nan=False)


def test_missing_primary_preserves_supplemental_inventory_and_measurements(client):
    card, mask = synth.textured_side(3)
    light = synth.encode(synth.photograph(card, mask))
    files = [("front", ("broken.jpg", b"broken", "image/jpeg")),
             ("back_light", ("light.jpg", light, "image/jpeg")),
             ("shot__back__corner_tr", ("corner.jpg", synth.encode(card[:420, -400:]), "image/jpeg"))]
    response = client.post("/api/analyze", files=files)
    assert response.status_code == 200
    data = response.json()
    assert data["photos"]["totals"] == {"uploaded": 3, "used": 0, "not_used": 3}
    assert data["processing"]["photos_received"] == 3
    assert data["processing"]["photos_processed"] == 2
    exposure, detail = data["back"]["view_analysis"]
    assert "independent_condition" in exposure and not exposure["usable"]
    assert detail["checks"]["edge_density"]["status"] == "evaluated"
    assert "gabor_orientation_0" in detail["frame_texture"]["measurements"]
    assert detail["checks"]["gabor_orientation_0"]["status"] == "unable_to_assess"
    assert detail["checks"]["registration"]["value"] == 0
    assert not data["analysis_confidence"]["projection_supported"]


def test_duplicate_exposure_does_not_confirm_damage_and_wrong_corner_is_not_credited():
    card, mask = synth.textured_side(3)
    data = synth.encode(synth.photograph(card, mask, scale=1.))
    crop = synth.encode(cv2.resize(card[:420, :400], None, fx=1.5, fy=1.5))
    result, _ = analyze_card(data, None, [data], None, [("wrong.jpg", crop, "corner_br")])
    front = result["front"]
    assert front["registration"]["lighting_stack"]["images"] == 1
    assert front["completeness"]["macros_registered"] == 0
    assert result["analysis_confidence"]["required_photos_usable"] == 1
    _, light, close = result["photo_analysis"]["photos"]
    assert light["duplicate_of"] == "front primary"
    assert "local_inspection" in close and not close["usable"]
    assert close["checks"]["registered_ssim"]["status"] == "evaluated"
    assert not front["registration"]["macros"][0]["slot_valid"]


def test_projected_geometry_rejects_reflections_off_card_and_projective_poles():
    from gradeforge.cv.register import macro_geometry
    from gradeforge.shots import check_slot

    for transform in (
        [[-1, 0, 400], [0, 1, 0], [0, 0, 1]],
        [[1, 0, 1100], [0, 1, 1500], [0, 0, 1]],
        [[1, 0, 0], [0, 1, 0], [-.01, 0, 1]],
        [[1, 0, 0], [0, .01, 0], [0, 0, 1]],
        [[1, 0, np.nan], [0, 1, 0], [0, 0, 1]],
    ):
        assert macro_geometry(transform, (400, 400), (1400, 1000)) is None
    diamond = [[180, 0], [360, 180], [180, 360], [0, 180]]
    assert not check_slot("corner_tl", [0, 0, 360, 360], 1000, 1400, diamond)["ok"]


def test_matching_border_cannot_register_different_artwork():
    from gradeforge.cv.register import register_ecc

    first, mask = synth.make_card(seed=1)
    other, _ = synth.make_card(seed=8)
    assert not register_ecc(first, other, mask)["ok"]


def test_native_macro_evidence_uses_projected_polygon_and_preserves_original_pixels():
    import hashlib
    from gradeforge.cv.evidence import write_evidence

    rect = np.zeros((400, 400, 3), np.uint8)
    photo = np.full_like(rect, 152)
    data = synth.encode(photo)
    matches = {"registered": True, "slot_valid": True, "index": 0, "original": data,
               "scale": 1., "to_canvas": np.eye(3), "footprint": [0, 0, 400, 400],
               "polygon": [[200, 0], [400, 200], [200, 400], [0, 200]]}
    findings = [{"id": str(i), "box": [x, x, 10, 10], "evidence": {}} for i, x in enumerate((30, 190))]
    files = write_evidence(findings, "front", rect, rect, np.eye(3), 1., [], None, [matches], [])
    assert "macro_0" not in findings[0]["evidence"]["files"]
    record = findings[1]["evidence"]["files"]["macro_0"]
    image = files[record["file"]]
    assert hashlib.sha256(image).hexdigest() == record["sha256"]
    assert cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR).mean() == 152


def test_block_ratios_use_native_pixels_at_full_resolution():
    from gradeforge.cv.view_analysis import _native_block_ratios
    y, x = np.mgrid[:825, :1059]
    image = (40 + (x % 2) + y % 2 + 80 * ((x // 8) % 2)).astype(np.uint8)
    source = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    rect = cv2.resize(source, (300, 300))
    quad = np.asarray([[80, 120], [950, 125], [945, 762], [70, 765]], np.float32)
    row = new_view(b"native", "front", "primary")
    inspect_pixels(row, rect, source=source, quad=quad)
    assert row["checks"]["jpeg_horizontal_block_ratio"]["value"] > 70
    assert row["checks"]["jpeg_vertical_block_ratio"]["value"] == 1
    assert _native_block_ratios(source, mask=np.zeros_like(image)) == {}
    assert _native_block_ratios(np.zeros_like(source)) == {}


def test_unavailable_layer_and_outline_evidence_is_not_a_clean_result():
    from types import SimpleNamespace
    from gradeforge.cv.pipeline import _alteration_indicators, _record_condition

    quad = np.array([[0, 0], [900, 0], [900, 1400], [0, 1400]])
    det = SimpleNamespace(card_width_px=900, card_height_px=1400, quad=quad, warnings=[])
    assert _alteration_indicators(det, "front", 900, 1400)[0]["category"] == "alteration_indicator"
    det.warnings = ["outline uncertain"]
    assert _alteration_indicators(det, "front", 900, 1400) is None
    row = new_view(b"edge", "front", "primary")
    rect = np.zeros((80, 60, 3), np.uint8)
    edges = [{"layer_windows_usable": n} for n in (5, 6, 7, 3)]
    _record_condition(row, rect, [], edges, [], False)
    assert row["checks"]["edge_layer_anomaly"]["status"] == "unable_to_assess"
    edges[-1]["layer_windows_usable"] = 4
    _record_condition(row, rect, [], edges, [], False)
    assert row["checks"]["edge_layer_anomaly"] == {"status": "evaluated", "value": 0}


def test_unverified_frame_and_optional_failure_are_isolated(monkeypatch):
    from gradeforge.cv import pipeline
    import numpy as np
    pixels = np.random.default_rng(42).integers(20,230,(240,320,3),dtype=np.uint8)
    frame = pipeline._view(b"frame", "front", "macro1", pixels)
    assert frame["frame_inspection"]["heatmap"] and not frame["usable"]
    assert frame["checks"]["local_candidate_coverage"]["status"] != "evaluated"

    def offline(*args):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(pipeline, "inspect_models", offline)
    view = pipeline._view(b"frame", "front", "primary", pixels, mask=np.ones((240,320),np.uint8))
    assert view["model_failure"] == "RuntimeError"
    assert view["status"] == "evaluated" and view["pixel_inspection_ms"] > 0
    assert view["checks"]["local_candidate_coverage"]["status"] == "evaluated"
