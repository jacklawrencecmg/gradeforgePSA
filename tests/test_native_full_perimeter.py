import numpy as np
from gradeforge.cv.local_inspection import full_perimeter_observations


def inspect(image, **overrides):
    quality = dict(card_width_px=1200, sharpness_var=65, perspective_skew=0)
    quality.update(overrides)
    return full_perimeter_observations(image, np.array([[.5,0,-20],[0,.5,-20],[0,0,1.]]),
        (841,601), quality, {"border_overexposed":False}, "b"*64)


def test_source_strips_and_corner_flanks():
    image = np.full((1761,1281,3),35,np.uint8)
    image[40:1721,40:1241] = 160
    result = inspect(image)
    assert set(result["corner_flanks"]) == {"tl","tr","bl","br"}
    assert result["sha256"] == "b"*64 and result["grade_effect"] is None
    top = result["edges"]["top"]
    assert top["estimated_min_source_px_per_mm"] == round(1200/63.5,2)
    assert sum(x["samples"] for x in top["deciles"]) > 1100
    assert top["deciles"][-1]["source_endpoints_px"][-1][0] == 1240
    assert top["deciles"][4]["transition_rms_card_px"] == 0
    image[40:43,530:560] = 35
    assert inspect(image)["edges"]["top"]["deciles"][4]["transition_rms_card_px"] > .3
    image[40:55,40:240] = 255
    partial = inspect(image)
    assert "tl" not in partial["corner_flanks"] and "br" in partial["corner_flanks"]
    assert partial["edges"]["top"]["deciles"][0] is None
    assert inspect(image, sharpness_var=1) is None
    assert inspect(image, card_width_px=500) is None
    assert inspect(image, perspective_skew=float("nan")) is None
    assert inspect(np.full_like(image,35)) is None


def test_full_view_binds_native_strips_to_original():
    from hashlib import sha256
    from tests.synth import textured_side, photograph, encode
    from gradeforge.cv.pipeline import _full_view, _safe_decode, detect_card

    data = encode(photograph(*textured_side(3), scale=1., seed=3))
    image = _safe_decode(data)
    row, rect, *_ = _full_view(data, "front", "primary", image, detect_card(image), 800)
    strips = row["source_perimeter"]
    assert strips["sha256"] == sha256(data).hexdigest()
    assert rect.shape[1] == 800
    assert strips["edges"]["top"]["minimum_source_px_per_canvas_px"] > 1
    assert row["source_resolution"] == list(image.shape[1::-1])
