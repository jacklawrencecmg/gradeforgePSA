import cv2
import numpy as np
import pytest
from gradeforge.cv.local_inspection import validate_perimeter_registration

@pytest.mark.parametrize("mode",["blurred","flat","displaced","unverified"])
def test_multiscale_outline(mode):
    reference=np.full((300,200,3),70,np.uint8)
    image=np.full((340,240,3),45,np.uint8)
    boundary=25 if mode=="displaced" else 20
    if mode!="flat":
        image[boundary:320,20:220]=70
    image=cv2.GaussianBlur(image,(7,7),1.5)
    transform=np.array([[1.,0.,-20.],[0.,1.,-20.],[0.,0.,1.]])
    validation=dict(verified=mode!="unverified",landmarks=[
        dict(point=[x,y],error_px=.1) for x in (85,95,105,115) for y in (8,16)])
    result=validate_perimeter_registration(reference,image,transform,"edge_top",validation)
    assert result["verified"] is (mode=="blurred"),result
    if mode=="blurred":
        assert result["edges"][0]["aperture"]==6
        assert result["local_error_px"]<=2.
