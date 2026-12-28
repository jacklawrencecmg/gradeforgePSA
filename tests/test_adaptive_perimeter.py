import numpy as np
import pytest
from gradeforge.cv.local_inspection import validate_perimeter_registration
from gradeforge.cv import pipeline, register
from .benchmark_perimeter import SITES, scene
from .synth import textured_side, encode


@pytest.mark.parametrize("slot",list(SITES))
def test_all_perimeter_locations(slot):
    w,h=500,700
    ref=np.full((h,w,3),190,np.uint8)
    img=np.full((h+60,w+60,3),35,np.uint8)
    img[30:30+h,30:30+w]=ref
    H=np.array([[1.,0.,-30.],[0.,1.,-30.],[0.,0.,1.]])
    points=[dict(point=[x,y],error_px=.25)
            for x in range(20,w-10,15) for y in range(20,h-10,15)]
    validation=dict(verified=True,landmarks=points)
    result=validate_perimeter_registration(ref,img,H,slot,validation)
    assert result["verified"],result
    assert result["local_error_px"]<=2.
    # No exterior pixels: physical boundary cannot be observed.
    assert not validate_perimeter_registration(ref,ref,np.eye(3),slot,validation)["verified"]


@pytest.mark.parametrize("case",["wrong_slot","clipped"])
@pytest.mark.parametrize("slot",list(SITES))
def test_pipeline_rejects_invalid_perimeter(slot,case):
    card,mask=textured_side(3)
    img,_,_=scene(card,mask,slot,case)
    features=dict(orb=register.orb_features(card),sift=register.artwork_features(card))
    row,meta,_=pipeline._inspect_macro(("test",encode(img),slot),0,"front",card,mask,features.get,False)
    assert not row["usable"]
    assert not meta["registered"]
    assert "view_to_card" not in row
    assert "to_canvas" not in meta


def test_orb_validation_failure_retries_sift(monkeypatch):
    card,mask=textured_side(3)
    img,_,_=scene(card,mask,"edge_top","baseline")
    calls=[]
    def orb(*args,**kwargs):
        calls.append("orb")
        return dict(ok=True,to_template=np.eye(3),landmark_validation=dict(verified=False))
    def sift(*args,**kwargs):
        calls.append("sift")
        return None
    monkeypatch.setattr(pipeline,"register_orb",orb)
    monkeypatch.setattr(pipeline,"register_artwork",sift)
    monkeypatch.setattr(register,"refine_macro_artwork",lambda *args,**kwargs:None)
    row,meta,_=pipeline._inspect_macro(("test",encode(img),"edge_top"),0,"front",card,mask,lambda _:None,False)
    assert calls==["orb","sift"]
    assert not row["usable"]
    assert not meta["registered"]
    assert len(meta["registration_attempts"])==2
