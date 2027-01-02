from uuid import uuid4

from gradeforge.cv.pipeline import analyze_side
from gradeforge.cv.reuse import alignment
from tests.synth import comprehensive_photos


def test_repeated_closeups_keep_independent_registration():
    photos = comprehensive_photos()
    scope = uuid4().hex
    macros = [(slot + ".jpg", photos["front_" + slot], slot)
              for slot in ("corner_tl", "edge_top")]

    def inspect():
        result, _ = analyze_side(photos["front_full"], "front", macros=macros,
                                 reuse_scope=scope, preview_only=True)
        return result["registration"]["macros"]

    first = inspect()
    repeat = inspect()
    assert len(first) == len(repeat) == 2
    for original, reused in zip(first, repeat):
        assert original["registered"] and reused["registered"]
        assert reused["alignment_reused"]
        assert original["landmark_validation"]["verified"]
        assert reused["landmark_validation"] == original["landmark_validation"]
        assert reused["perimeter_validation"]["verified"]


def test_failed_landmarks_recompute_and_cached_witness_is_isolated():
    key = uuid4().hex
    match = {"ok": True, "landmark_validation": {"verified": False}, "image": b"raw"}
    assert not alignment(key, lambda: match)[1]
    match["landmark_validation"]["verified"] = True
    assert not alignment(key, lambda: match)[1]
    match["landmark_validation"]["verified"] = False
    cached, hit = alignment(key, lambda: match)
    assert hit and cached["landmark_validation"]["verified"]
    assert "image" not in cached
