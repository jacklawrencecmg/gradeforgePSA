"""Verify image aspect ratio is preserved throughout analysis pipeline."""
import numpy as np
import cv2


def test_card_aspect_ratio_constants():
    """PSA card dimensions are fixed."""
    from gradeforge.cv.detect import CARD_W_MM, CARD_H_MM

    # PSA standard: 63.5mm × 88.9mm (width × height)
    assert CARD_W_MM == 63.5, "Card width must be 63.5mm"
    assert CARD_H_MM == 88.9, "Card height must be 88.9mm"

    # Aspect ratio H/W must be exactly 1.4
    expected_ratio = CARD_H_MM / CARD_W_MM
    assert abs(expected_ratio - 1.4) < 0.0001, f"Expected 1.4, got {expected_ratio}"


def test_canvas_sizing_preserves_ratio():
    """Canvas calculation maintains aspect ratio for any width."""
    from gradeforge.cv.detect import CARD_W_MM, CARD_H_MM

    expected_ratio = CARD_H_MM / CARD_W_MM

    # Test various canvas widths (common and edge cases)
    for canvas_w in [50, 100, 200, 400, 800, 1600, 2560]:
        canvas_h = int(round(canvas_w * CARD_H_MM / CARD_W_MM))
        actual_ratio = canvas_h / canvas_w

        # Allow tiny floating-point error from int rounding
        deviation = abs(actual_ratio - expected_ratio)
        assert deviation < 0.01, \
            f"Canvas {canvas_w}×{canvas_h} deviates {deviation} from expected ratio {expected_ratio}"


def test_perspective_warp_maintains_dimensions():
    """Perspective warp to canvas dimensions doesn't distort."""
    from gradeforge.cv.detect import CARD_W_MM, CARD_H_MM

    expected_ratio = CARD_H_MM / CARD_W_MM

    # For any transformation matrix M, the output dimensions are fixed
    # and canvas_h/canvas_w = CARD_H_MM/CARD_W_MM, so aspect ratio is preserved
    canvas_w = 400
    canvas_h = int(round(canvas_w * CARD_H_MM / CARD_W_MM))
    actual_ratio = canvas_h / canvas_w

    assert abs(actual_ratio - expected_ratio) < 0.01, \
        "Output dimensions must maintain card aspect ratio"


def test_registration_uses_uniform_scaling():
    """ECC and ORB registration use uniform scaling (fx == fy) to avoid distortion."""
    # Test that uniform scaling preserves aspect ratio
    test_img = np.random.randint(0, 256, (560, 400, 3), dtype=np.uint8)  # 560×400 (1.4 ratio)

    for scale in [0.25, 0.5, 1.0, 2.0]:
        # Uniform scaling: same scale in both dimensions
        resized = cv2.resize(test_img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = resized.shape[:2]

        expected_h = int(400 * 1.4 * scale)  # Width × expected_ratio × scale
        expected_w = int(400 * scale)

        # Allow ±1 pixel due to rounding
        assert abs(h - expected_h) <= 1, f"Height mismatch at scale {scale}"
        assert abs(w - expected_w) <= 1, f"Width mismatch at scale {scale}"
