"""Lighting controls use synthetic scenes, not physical device validation."""
import numpy as np
import pytest

from gradeforge.cv.lighting import illumination_change
from tests import synth


def test_registered_gradient_rejects_exposure_and_insufficient_overlap():
    y, x = np.indices((320, 240))
    image = (100 + 20*np.sin(x/13) + 10*np.cos(y/9)).astype(np.float32)
    valid = np.ones_like(image, bool)
    for other in (image, 1.15*image, image+25):
        measurement = illumination_change(image, other, valid)
        assert measurement["exposure_only"]
        assert not measurement["directional"]
    ramp = (x/240-.5)*22
    for sign, direction in ((-1, "left"), (1, "right")):
        light = image+sign*ramp
        result = illumination_change(image, light, valid)
        assert result["direction"] == direction and result["directional"]
        assert result["uncertainty"] < 1
        assert not illumination_change(image, light, x < 70)["directional"]


@pytest.mark.parametrize("different", [True, False])
def test_capture_check_needs_distinct_lighting(client, different):
    photos = synth.comprehensive_photos()
    data = photos["back_full"]
    other = synth.reverse_exposure() if different else data
    response = client.post("/api/photo/capture-check", data={"slot": "back_light_1"},
                           files={"primary": ("base.jpg", data, "image/jpeg"),
                                  "photo": ("side.jpg", other, "image/jpeg")})
    assert response.status_code == 200
    result = response.json()
    assert result["accepted"] is different, result
    if different:
        assert result["lighting"]["direction"] == "left"
    else:
        assert result["reason"]
