"""Synthetic geometric controls, not measured holder classification accuracy."""
import cv2
import numpy as np
import pytest

from gradeforge.cv.exterior import screen_exterior


def scene(edges=(), background=42, thickness=3):
    photo = np.full((800, 640, 3), background, np.uint8)
    quad = np.float32([[120,120], [520,120], [520,680], [120,680]])
    cv2.fillConvexPoly(photo, quad.astype(int), (180,180,180))
    # The inset printed border and foil stripe are not exterior objects.
    for offset, level in ((4, 245), (28, 16), (55, 255)):
        cv2.rectangle(photo, (120+offset,120+offset), (520-offset,680-offset), (level,)*3, 3)
    rim = [[90,90], [550,90], [550,710], [90,710]]
    for i in edges:
        cv2.line(photo, rim[i], rim[(i+1)%4], (238,)*3, thickness)
    return photo, quad


@pytest.mark.parametrize("edges", [[], [0], [0,1], [1,3]])
def test_printed_borders_and_isolated_background_lines_do_not_establish_frame(edges):
    image, quad = scene(edges)
    assert screen_exterior(image, quad)["status"] == "no_indicator"


@pytest.mark.parametrize("turn", [False, True])
def test_exterior_parallel_rim_is_only_an_advisory(turn):
    image, quad = scene(range(4))
    before = image.copy()
    if turn:
        target = np.float32([[168,84], [551,167], [467,697], [75,638]])
        image = cv2.warpPerspective(image, cv2.getPerspectiveTransform(quad, target), (640,800))
        quad = target
    result = screen_exterior(image, quad)
    assert result["status"] == "possible_interference"
    assert result["reasons"] == ["outer_frame"]
    assert "holder" in result["guidance"] and "remove" not in result["guidance"]
    if not turn:
        assert np.array_equal(before, image)


def test_low_contrast_and_obstructed_boundary_are_distinguished():
    image, quad = scene(background=179)
    cv2.fillConvexPoly(image, quad.astype(int), (180,180,180))
    assert "low_contrast" in screen_exterior(image, quad)["reasons"]
    image, quad = scene()
    cv2.circle(image, (520,420), 72, (63,95,135), -1)
    result = screen_exterior(image, quad)
    assert result["reasons"] == ["interrupted_outline"]
    assert "right" in result["guidance"]


@pytest.mark.parametrize("quad", [None, np.zeros((4,2)), np.full((4,2),np.nan)])
def test_unidentified_boundary_cannot_support_exterior_screen(quad):
    assert screen_exterior(scene()[0], quad)["status"] == "unavailable"


def test_tight_photo_does_not_treat_image_padding_as_a_holder():
    image, quad = scene()
    result = screen_exterior(image[120:681,120:521], quad-120)
    assert result["status"] == "unavailable"
    assert not result["guidance"]


def test_full_view_preview_records_advisory_independently_of_measurements():
    from gradeforge.cv.pipeline import analyze_side
    from .synth import encode
    image, _ = scene(range(4), thickness=2)
    result, _ = analyze_side(encode(image), "front", preview_only=True)
    assert result["ok"]
    assert result["exterior_screen"]["reasons"] == ["outer_frame"]
    assert result["detection"]["card_width_px"] == pytest.approx(400, abs=5)
    assert result["view_analysis"][0]["usable"]


def test_thick_rim_selected_as_outline_warns_without_guessing_scale():
    from gradeforge.cv.pipeline import analyze_side
    from .synth import encode
    image, _ = scene(range(4))
    result, _ = analyze_side(encode(image), "front", preview_only=True)
    assert result["ok"]
    assert result["exterior_screen"]["status"] == "possible_interference"
    assert result["exterior_screen"]["reasons"] in (["ambiguous_outer_frame"], ["outer_frame"])
    assert "holder" in result["exterior_screen"]["guidance"]
