"""Exercise difficult captures with generated image data only."""
import cv2
import numpy as np

from gradeforge.cv.detect import _recover_tight_outline
from gradeforge.cv.local_inspection import inspect_corner_crop
from gradeforge.cv.register import artwork_features, register_artwork
from gradeforge.cv.view_analysis import CHECKS, inspect_pixels, new_view, summarize_views
from gradeforge.shots import check_slot
from . import synth


def test_tight_outline_follows_the_card_not_the_frame():
    # The original global background estimate has bled into the camera frame.
    image = np.full((820, 600, 3), (58, 74, 96), np.uint8)
    cv2.rectangle(image, (22, 18), (578, 800), (195, 182, 168), -1)
    cv2.rectangle(image, (301, 18), (316, 42), (58, 74, 96), -1)
    cv2.circle(image, (420, 310), 65, (84, 47, 181), -1)
    bad = np.int32([[[0, 0]], [[520, 0]], [[570, 800]], [[0, 810]]])
    contour = _recover_tight_outline(image, bad, .89)
    assert contour is not None
    assert np.max(np.abs(np.asarray(cv2.boundingRect(contour)) - [22, 18, 557, 783])) <= 3
    # A missing piece must not get painted back by an idealized rectangle.
    assert cv2.pointPolygonTest(contour, (310, 26), False) < 0
    assert _recover_tight_outline(image, contour, .89) is None
    assert _recover_tight_outline(np.full_like(image, 90), bad, .89) is None


def test_scaled_closeup_is_verified_and_wrong_corner_is_rejected():
    reference, _ = synth.textured_side(61)
    template = artwork_features(reference)
    crop = cv2.resize(reference[:460, :410], None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    match = register_artwork(reference, crop, template)
    assert match and match["method"] == "sift" and match["residual_shift_px"] <= 2
    h, w = reference.shape[:2]
    assert check_slot("corner_tl", match["footprint"], w, h, match["polygon"])["ok"]
    assert not check_slot("corner_br", match["footprint"], w, h, match["polygon"])["ok"]
    other, _ = synth.textured_side(62)
    assert register_artwork(reference, other[:460, :410], template) is None
    assert register_artwork(reference, cv2.flip(crop, 1), template) is None
    assert register_artwork(reference, np.full_like(crop, 128), template) is None


def test_projective_light_recovers_only_visible_pixels():
    reference, _ = synth.textured_side(21)
    h, w = reference.shape[:2]
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    target = np.float32([[80, 10], [w-30, -30], [w-70, h-30], [-46, h-80]])
    warp = cv2.getPerspectiveTransform(corners, target)
    moving = cv2.warpPerspective(reference, warp, (w, h))
    features = artwork_features(reference)
    match = register_artwork(reference, moving, features, angled=True)
    assert match and .92 < match["coverage"] < 1
    assert not match["valid"][5, -5] and match["valid"][h//2, w//2]
    assert match["cc"] > .55 and match["residual_shift_px"] <= 2
    other, _ = synth.textured_side(19)
    assert register_artwork(reference, other, features, angled=True) is None
    assert register_artwork(reference, reference[:h//2, :w//2], features, angled=True) is None


def test_corner_without_registration_keeps_local_observations_only():
    image = np.full((640, 480, 3), 80, np.uint8)
    image[84:, :406] = [135, 170, 215]
    cv2.line(image, (140, 201), (280, 218), (48, 40, 51), 3)
    detail = inspect_corner_crop(image)
    assert not detail["location_verified"]
    assert 89 < detail["image_angle_deg"] < 91
    assert detail["inspection"]["candidate_count"] > 0
    assert detail["inspection"]["heatmap"][0][-1] is None
    assert inspect_corner_crop(np.full_like(image, 120)) is None
    assert inspect_corner_crop(image, np.eye(3), "corner_bl", image.shape) is None
    transform = np.array([[1., 0, 74], [0, 1., -84], [0, 0, 1.]])
    assert inspect_corner_crop(image, transform, "corner_tr", image.shape)["location_verified"]


def test_scope_preserves_failures_and_does_not_score_inapplicable_checks():
    crop = new_view(b"crop", "front", "macro1", "corner_tl")
    inspect_pixels(crop, np.full((120, 100, 3), 90, np.uint8))
    crop["checks"]["edge_notch"] = {"status": "failed", "reason": "test"}
    primary = new_view(b"primary", "front", "primary")
    inspect_pixels(primary, np.full((120, 100, 3), 110, np.uint8))
    summary = summarize_views([primary, crop])
    assert summary["photos_with_measurements"] == 2
    assert summary["photos_used"] == 0
    assert sum(summary["counts"].values()) == 2 * len(CHECKS)
    assert summary["counts"]["failed"] == 1
    assert primary["checks"]["registration"]["status"] == "not_applicable"
    assert primary["checks"]["centering_horizontal"]["status"] == "unable_to_assess"
    assert crop["checks"]["centering_horizontal"]["status"] == "not_applicable"
    assert crop["checks"]["registered_ssim"]["status"] == "unable_to_assess"
    assert crop["checks"]["edge_density"]["status"] == "evaluated"


def test_matched_edges_work_with_small_gaps_but_require_both_edges():
    from gradeforge.cv.local_inspection import _matched_edges

    image = np.full((520, 480, 3), 75, np.uint8)
    image[60:, 50:] = [185, 162, 155]
    # Short gaps break long segments without removing the overall edge.
    for pos in (85, 108, 130):
        image[pos:pos+3, 50:58] = 75
        image[60:68, pos:pos+3] = 75
    matrix = np.array([[1., 0, -50], [0, 1., -60], [0, 0, 1.]])
    shape = (1540, 1100)
    detail = _matched_edges(image, matrix, "corner_tl", shape)
    assert detail["location_verified"]
    assert 88 < detail["image_angle_deg"] < 92
    assert np.allclose(detail["tip_normalized"], [50/480, 60/520], atol=.01)
    assert _matched_edges(image, matrix, "corner_br", shape) is None
    # Even a strong single edge cannot establish the tip or an angle.
    image[60:, :] = 185
    assert _matched_edges(image, matrix, "corner_tl", shape) is None


def test_partial_corner_needs_a_registered_correct_and_overlapping_crop():
    from types import SimpleNamespace
    from gradeforge.cv.completeness import assess_completeness

    quality = {"sufficient_for": dict(corners=True, edges=True, centering=True, ring_surface=True)}
    ctx = SimpleNamespace(w=400, h=560)
    stack = SimpleNamespace(count=1, clip=[], diversity_ratio=0)
    match = dict(registered=True, slot="corner_tl", slot_valid=True,
                 corner_angle_deg=89.9, footprint=[0, 0, 90, 90])

    def check(**overrides):
        corner = {"id": "tl", "status": "not_measurable", "box": [0, 0, 40, 40]}
        wear = {"corners": [corner], "edges": []}
        coverage = assess_completeness(quality, ctx, stack, wear, [{**match, **overrides}], [])
        assert corner["status"] == "not_measurable"
        return coverage["rois"][0]["inspectable"]

    assert check() == "partial"
    assert check(registered=False) == "no"
    assert check(slot_valid=False) == "no"
    assert check(slot="corner_bl") == "no"
    assert check(corner_angle_deg=None) == "no"
    assert check(footprint=[250, 100, 380, 400]) == "no"
    quality["sufficient_for"]["corners"] = False
    assert check() == "partial"
    assert check(slot_valid=False) == "no"
    assert check(corner_angle_deg=None) == "no"


def test_suggest_unique_slot_only():
    from gradeforge.shots import matching_slot
    box = [0, 0, 250, 250]
    poly = [[0,0],[250,0],[250,250],[0,250]]
    assert matching_slot("corner_br",box,1000,1400,poly) == "corner_tl"
    assert matching_slot("corner_tl",box,1000,1400,poly) is None
    assert matching_slot("corner_br",box,1000,1400,None) is None
    assert matching_slot("corner_br",[0,0,1000,1400],1000,1400,poly) is None


def test_alignment_reuse_is_scoped_and_keeps_no_pixels():
    from gradeforge.cv.reuse import alignment
    key=("owner","front","primary",(400,300),"macro")
    calls=[]
    def compute():
        calls.append(True)
        return dict(ok=True,footprint=[0,0,10,20],pixels=b"private")
    assert not alignment(key,compute)[1]
    value,reused=alignment(key,compute)
    assert reused and "pixels" not in value
    value["footprint"][0]=20
    assert alignment(key,compute)[0]["footprint"][0]==0
    assert not alignment(("stranger",*key[1:]),compute)[1]
    assert not alignment((*key[:-1],"replacement"),compute)[1]
    assert len(calls)==3
