import cv2
import numpy as np
import pytest
from gradeforge.cv.register import bidirectional_patch_validation

@pytest.mark.parametrize("case,expected", [("aligned",True),("subpixel",True),("displaced",False),("wrong_artwork",False),("blank",False)])
def test_patch_witness(case,expected):
    rng=np.random.default_rng(73)
    def artwork():
        gray=cv2.GaussianBlur(rng.integers(0,256,(600,450),dtype=np.uint8),(5,5),.8)
        return cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
    ref=artwork()
    moving=ref.copy()
    if case=="wrong_artwork":
        moving=artwork()
    elif case=="blank":
        moving[:]=100
    elif case in ("subpixel","displaced"):
        dx=.4 if case=="subpixel" else 5.
        moving=cv2.warpAffine(ref,np.float32([[1,0,dx],[0,1,0]]),(450,600))
    result=bidirectional_patch_validation(ref,moving,np.eye(3))
    assert result["verified"] is expected
    if expected:
        assert result["mutual_matches"]>=12
        assert result["coverage"]>=.2
        assert result["p95_error_px"]<=2.
