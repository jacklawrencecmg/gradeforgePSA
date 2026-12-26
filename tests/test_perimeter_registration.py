import cv2
import numpy as np
import pytest
from gradeforge.cv.local_inspection import validate_perimeter_registration


@pytest.mark.parametrize("slot",["corner_tl","edge_top"])
def test_perimeter_outside_artwork_hull(slot):
    reference=np.full((700,500,3),190,np.uint8)
    image=np.full((760,560,3),35,np.uint8)
    image[30:730,30:530]=reference
    H=np.array([[1.,0.,-30.],[0.,1.,-30.],[0.,0.,1.]])
    points=([(25,25),(50,25),(25,50),(50,50),(65,65)]
            if slot=="corner_tl" else [(220,20),(280,20),(220,45),(280,45)])
    validation=dict(verified=True,landmarks=[dict(point=p,error_px=.5) for p in points])
    result=validate_perimeter_registration(reference,image,H,slot,validation)
    assert result["verified"],result
    assert result["local_error_px"]<=2
    wrong=H.copy()
    wrong[1,2]+=5
    assert not validate_perimeter_registration(reference,image,wrong,slot,validation)["verified"]
    assert not validate_perimeter_registration(reference,image,H,slot,
                                                dict(verified=True,landmarks=[]))["verified"]
    assert not validate_perimeter_registration(reference,np.full_like(image,190),H,slot,validation)["verified"]
