import cv2
import numpy as np
import pytest
from gradeforge.cv.register import independent_landmark_validation, local_landmark_error
from gradeforge.precision import project
from .synth import textured_side


@pytest.mark.parametrize("shift",[(12,8),(-15,10)])
def test_known_transform_landmarks(shift):
    card,_=textured_side(17)
    dx,dy=shift
    H=np.array([[1.,0.,dx],[0.,1.,dy],[0.,0.,1.]])
    moving=cv2.warpPerspective(card,H,card.shape[1::-1])
    correct=independent_landmark_validation(card,moving,np.linalg.inv(H))
    wrong=independent_landmark_validation(card,moving,np.eye(3))
    assert correct["verified"], correct
    assert correct["p95_error_px"]<=2
    assert not wrong["verified"], wrong
    assert wrong["p95_error_px"]>2
    h,w=card.shape[:2]
    box=[w/2-30,h/2-5,60,10]
    error=local_landmark_error(correct,box,radius_px=200)
    assert error is not None and error<=2
    assert local_landmark_error(wrong,box) is None


@pytest.mark.parametrize("scale",[.75,1.,1.5])
def test_known_transform_defect_length(scale):
    H=np.array([[scale,0.,20.],[0.,scale,30.],[0.,0.,1.]])
    # Known axis-aligned scratch of 100 canonical pixels, 10 pixels/mm.
    box=np.array([200.,300.,100.,6.])
    observed=project(box,(1.,1.),H)
    recovered=project(observed,(1.,1.),np.linalg.inv(H))
    assert np.max(np.abs(recovered-box))<1e-6
    assert abs(recovered[2]/10.-10.)<1e-6


def test_local_uncertainty_requires_surrounding_landmarks():
    v=dict(verified=True,landmarks=[dict(point=[x,y],error_px=.5)
                                   for x,y in [(0,0),(10,0),(10,10),(0,10)]])
    assert local_landmark_error(v,[2,2,4,4])==.5
    assert local_landmark_error(v,[20,20,4,4]) is None
