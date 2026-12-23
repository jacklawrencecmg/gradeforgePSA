"""Full-view landmark fallback must never bypass independent verification."""
from unittest.mock import patch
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
    with patch("gradeforge.cv.register._validate_landmarks", side_effect=[first, second]) as validate:
        result = independent_landmark_validation(image, image, transform, partial=partial)
    assert result["verified"] is verified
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
