import json
import cv2
import numpy as np
import pytest
from gradeforge.cv.register import register_orb, register_artwork, orb_features, artwork_features
from .synth import textured_side

@pytest.mark.parametrize("method",["orb","sift"])
def test_missing_reference_diagnostics(method):
    image=np.zeros((100,100,3),np.uint8)
    trace=[]
    if method=="orb":
        result=register_orb(image,image,features=([],None),diagnostics=trace)
        assert not result["ok"]
    else:
        result=register_artwork(image,image,(np.empty((0,2)),None),diagnostics=trace)
        assert result is None
    assert len(trace)==1
    assert trace[0]["reason"]=="insufficient_reference_features"
    assert trace[0]["reference_features"]==0

def test_orb_each_attempted_scale_is_recorded():
    card,_=textured_side(3)
    blank=np.zeros((100,100,3),np.uint8)
    trace=[]
    result=register_orb(card,blank,scales=(1.,.5,.25),diagnostics=trace)
    assert not result["ok"]
    assert [r["scale"] for r in trace]==[1.,.5,.25]
    assert all(r["reason"] for r in trace)
    json.dumps(trace,default=lambda x:x.tolist())

@pytest.mark.parametrize("method",["orb","sift"])
def test_diagnostics_do_not_change_registration(method):
    cv2.setNumThreads(1)
    card,_=textured_side(17)
    moving=card[100:500,100:500].copy()
    trace=[]
    if method=="orb":
        features=orb_features(card)
        run=lambda **kw: register_orb(card,moving,features=features,**kw)
    else:
        features=artwork_features(card)
        run=lambda **kw: register_artwork(card,moving,features,**kw)
    cv2.setRNGSeed(17)
    baseline=run()
    cv2.setRNGSeed(17)
    observed=run(diagnostics=trace)
    assert bool(baseline and baseline.get("ok"))==bool(observed and observed.get("ok"))
    assert trace and all(r["reason"] for r in trace)
    if baseline and baseline.get("ok"):
        np.testing.assert_allclose(baseline["to_template"],observed["to_template"])
        assert any(r["reason"]=="accepted_proposal" for r in trace)
    json.dumps(trace,default=lambda x:x.tolist())
