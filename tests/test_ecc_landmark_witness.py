"""Full-view landmark fallback must never bypass independent verification."""
from unittest.mock import Mock, patch
import numpy as np
import pytest
from gradeforge.cv.register import independent_landmark_validation


@pytest.mark.parametrize("partial,primary,alternative,calls,verified", [
    (False, True, False, 1, True),
    (False, False, True, 2, True),
    (False, False, False, 2, False),
    (True, False, True, 1, False),
])
def test_independent_witness_selection(partial, primary, alternative, calls, verified):
    image = np.zeros((64, 64, 3), np.uint8)
    transform = np.eye(3)
    first = dict(verified=primary, landmarks=[])
    second = dict(verified=alternative, landmarks=[])
    validate = Mock(side_effect=[first, second])
    akaze = Mock(return_value=dict(verified=False, landmarks=[]))

    def witness(*args, **kwargs):
        detector = akaze if kwargs.get("detector") is not None else validate
        return detector(*args, **kwargs)

    with patch("gradeforge.cv.register._validate_landmarks", side_effect=witness), patch(
        "gradeforge.cv.register.bidirectional_patch_validation", return_value={"verified": False}
    ) as patches:
        result = independent_landmark_validation(image, image, transform, partial=partial)
    assert result["verified"] is verified
    fallback = int(not partial and not primary and not alternative)
    assert akaze.call_count == patches.call_count == fallback
    if fallback:
        assert akaze.call_args.args[2] is patches.call_args.args[2] is transform
        assert akaze.call_args.kwargs["detector"].__name__ == "_akaze_landmarks"
    assert validate.call_count == calls
    for call in validate.call_args_list:
        assert call.args[2] is transform
    if calls == 2:
        assert validate.call_args.kwargs["enhance"] is False


def test_invalid_transform_never_reaches_feature_extraction():
    image = np.zeros((64, 64, 3), np.uint8)
    with patch("gradeforge.cv.register.artwork_features", side_effect=AssertionError("Invalid transform")):
        result = independent_landmark_validation(image, image, np.zeros((3, 3)))
    assert not result["verified"]
    assert result["reason"] == "invalid_transform"


@pytest.mark.parametrize("primary,alternative,calls,verified", [(True,False,1,True),(False,True,2,True),(False,False,2,False)])
def test_explicit_macro_recovery_witness(primary,alternative,calls,verified):
    image=np.zeros((64,64,3),np.uint8)
    transform=np.eye(3)
    with patch("gradeforge.cv.register._validate_landmarks",side_effect=[dict(verified=primary,landmarks=[]),dict(verified=alternative,landmarks=[])]) as validate:
        result=independent_landmark_validation(image,image,transform,partial=True,macro_recovery=True)
    assert result["verified"] is verified
    assert validate.call_count==calls
    for call in validate.call_args_list:
        assert call.args[2] is transform
        assert call.kwargs["partial"] is True
    if calls==2:
        assert validate.call_args.kwargs["enhance"] is False


def test_reference_reuse_preserves_independent_validation():
    from gradeforge.cv import register
    rng = np.random.default_rng(412)
    template = rng.integers(0, 256, (260, 200, 3), dtype=np.uint8)
    other = rng.integers(0, 256, template.shape, dtype=np.uint8)
    shifted = np.eye(3)
    shifted[0, 2] = 18
    descriptors = {}

    def reference(key):
        if key not in descriptors:
            descriptors[key] = register.artwork_features(template, enhance=key == "witness_sift")
        return descriptors[key]

    for moving, transform, expected in (
        (template.copy(), np.eye(3), True),
        (other, np.eye(3), False),
        (template.copy(), shifted, False),
    ):
        direct = independent_landmark_validation(template, moving, transform)
        reused = independent_landmark_validation(template, moving, transform, reference_features=reference)
        assert direct == reused
        assert reused["verified"] is expected
    assert set(descriptors) == {"witness_sift", "witness_raw"}


def test_sift_match_reuse_rechecks_each_transform(monkeypatch):
    import gradeforge.cv.register as register

    points = np.float32([(x, y) for x in (10, 30, 50, 70) for y in (10, 30, 50, 70)])
    descriptors = np.eye(len(points), dtype=np.float32)
    calls = []

    def features(image, *, enhance=True):
        calls.append((image, enhance))
        return points, descriptors

    monkeypatch.setattr(register, "artwork_features", features)
    template = np.zeros((80, 80, 3), np.uint8)
    current = template.copy()
    matches = register.sift_landmark_matches(template, current)
    correct = register.independent_landmark_validation(
        template, current, np.eye(3), partial=True, sift_matches=matches)
    wrong = np.eye(3)
    wrong[0, 2] = 5
    invalid = register.independent_landmark_validation(
        template, current, wrong, partial=True, sift_matches=matches)
    assert correct["verified"]
    assert not invalid["verified"]
    assert invalid["p95_error_px"] == 5
    assert len(calls) == 2
