"""Comprehensive fixture must supply observable exterior at every perimeter site."""
import cv2
import numpy as np
import pytest
from .synth import comprehensive_photos


@pytest.fixture(scope="module")
def photos():
    return comprehensive_photos()


@pytest.mark.parametrize("side", ["front", "back"])
@pytest.mark.parametrize("slot,borders", [
    ("corner_tl", ("top", "left")), ("corner_tr", ("top", "right")),
    ("corner_bl", ("bottom", "left")), ("corner_br", ("bottom", "right")),
    ("edge_top", ("top",)), ("edge_bottom", ("bottom",)),
    ("edge_left", ("left",)), ("edge_right", ("right",)),
])
def test_perimeter_fixture_has_exterior(photos, side, slot, borders):
    image = cv2.imdecode(np.frombuffer(photos[side + "_" + slot], np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    strips = dict(top=image[:20], bottom=image[-20:], left=image[:, :20], right=image[:, -20:])
    for border in borders:
        assert np.mean(np.max(np.abs(strips[border].astype(float) - 160), axis=2) <= 5) > .99
    assert np.mean(np.max(np.abs(image.astype(float) - 160), axis=2) > 25) > .1
