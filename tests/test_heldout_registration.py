import cv2
import numpy as np
import pytest
from gradeforge.cv.register import heldout_registration_validation, local_landmark_error


@pytest.mark.parametrize("offset,expected",[(0.,True),(1.,True),(3.,False)])
def test_known_heldout_transform(offset,expected):
    source=np.float32([[20,20],[100,20],[180,20],[20,100],[100,100],[180,100],
                       [20,180],[100,180],[180,180]])
    H=np.array([[1.2,0,30],[0,1.2,40],[0,0,1.]])
    target=cv2.perspectiveTransform(source[None],H)[0]
    proposal=H.copy()
    proposal[0,2]+=offset
    result=heldout_registration_validation(proposal,source,target,(400,400))
    assert result["verified"] is expected
    assert result["p95_error_px"]==pytest.approx(offset,abs=1e-4)
    if expected:
        assert local_landmark_error(result,[145,155,10,10],radius_px=150)==pytest.approx(offset,abs=1e-4)
        assert local_landmark_error(result,[350,350,10,10],radius_px=30) is None


def test_collinear_holdout_rejected():
    source=np.float32([[i*20,20] for i in range(8)])
    assert not heldout_registration_validation(np.eye(3),source,source,(400,400))["verified"]
