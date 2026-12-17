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
    result, _ = analyze_card(data, None, [data], None,
                             [("corner.png", data, "corner_tl"), ("detail.png", data, "surface")], None)
    ledger = result["photo_analysis"]
    assert ledger["photo_count"] == 4
    assert ledger["photos_with_measurements"] == 4
    assert ledger["photos_used"] == 1
    assert all(not row["usable"] for row in ledger["photos"] if row["role"] != "primary")
    json.dumps(result, allow_nan=False)
