import cv2
import numpy as np
import pytest
from gradeforge.cv import pipeline, register
from .benchmark_perimeter import SITES, scene
from .synth import textured_side, encode, CW, CH


@pytest.mark.parametrize("slot",list(SITES))
def test_successful_sift_recovery(slot,monkeypatch):
    card,mask=textured_side(3)
    img,H,_=scene(card,mask,slot,"baseline")
    # Force only the initial proposal to fail; all SIFT, outline, slot,
    # quality and coordinate checks run without mocks.
    monkeypatch.setattr(pipeline,"register_orb",lambda *a,**k:dict(ok=False,inliers=0,reason="forced ORB failure"))
    features=dict(sift=register.artwork_features(card),orb=register.orb_features(card))
    row,meta,_=pipeline._inspect_macro(("recovery",encode(img),slot),0,"front",card,mask,features.get,False)
    assert row["usable"] and meta["registered"] and meta["slot_valid"],meta
    assert meta["method"]=="sift"
    assert meta["registration_attempts"][0]["method"]=="orb"
    assert_coordinates(img,H,meta)


def assert_coordinates(img,H,meta):
    n=img.shape[0]
    pts=np.float32([[x,y] for x in np.linspace(.1*n,.9*n,9) for y in np.linspace(.1*n,.9*n,9)])
    truth=cv2.perspectiveTransform(pts[None],np.linalg.inv(H))[0]
    inside=(truth[:,0]>=0)&(truth[:,0]<CW)&(truth[:,1]>=0)&(truth[:,1]<CH)
    assert inside.sum()>=9
    mapped=cv2.perspectiveTransform(pts[inside][None],np.asarray(meta["to_canvas"],float))[0]
    errors=np.linalg.norm(mapped-truth[inside],axis=1)*63.5/CW
    assert np.isfinite(errors).all()
    assert errors.mean()<=.15
    assert np.percentile(errors,95)<=.25
    assert errors.max()<=.50


@pytest.mark.parametrize("slot",["edge_top","corner_tl"])
def test_outline_failure_refinement(slot,monkeypatch):
    card,mask=textured_side(3)
    img,H,_=scene(card,mask,slot,"baseline")
    # Inject a biased initial proposal with an optimistic validation report
    # to exercise the outline rejection branch. Refinement itself is real.
    biased=np.array([[1.,0.,0.],[0.,1.,5.],[0.,0.,1.]])@np.linalg.inv(H)
    geometry=register.macro_geometry(biased,img.shape,card.shape)
    assert geometry is not None
    points=[dict(point=[x,y],error_px=.25) for x in range(20,CW,20) for y in range(20,CH,20)]
    proposal=dict(ok=True,method="orb",to_template=biased,inliers=100,inlier_ratio=.8,
                  residual_shift_px=.25,landmark_validation=dict(verified=True,landmarks=points),**geometry)
    monkeypatch.setattr(pipeline,"register_orb",lambda *a,**k:proposal)
    monkeypatch.setattr(pipeline,"register_artwork",lambda *a,**k:None)
    features=dict(sift=register.artwork_features(card),orb=register.orb_features(card))
    row,meta,_=pipeline._inspect_macro(("refinement",encode(img),slot),0,"front",card,mask,features.get,False)
    assert row["usable"] and meta["registered"] and meta["slot_valid"],meta
    assert meta["method"]=="sift_refined"
    assert any(a["reason"]=="Perimeter validation failed" for a in meta["registration_attempts"])
    assert_coordinates(img,H,meta)
