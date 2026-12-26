import hashlib
import sqlite3
import cv2
import numpy as np
import pytest
from gradeforge import defect_provenance as p, duplicate_ingestion as ingestion, duplicate_review as review

@pytest.fixture
def setup(tmp_path):
    path=tmp_path/"image.png"
    cv2.imwrite(str(path),np.zeros((40,40,3),np.uint8))
    class Store:
        def image_bytes(self,aid,side):return path.read_bytes()
    with sqlite3.connect(":memory:") as c:
        p.initialize(c)
        yield c,Store(),hashlib.sha256(path.read_bytes()).hexdigest()

def add(c,s,sha,aid="a",reviewer="one",point=(10,10),ref=None):
    return p.observe(c,s,aid,"front","scratch",point,reviewer,sha,ref)

def test_independence_and_hash(setup):
    c,s,sha=setup
    a=add(c,s,sha)
    assert p.verified(c,"a","front",sha,(40,40))==[]
    with pytest.raises(ValueError):add(c,s,sha,ref=a)
    with pytest.raises(ValueError):add(c,s,"wrong",reviewer="two",ref=a)
    with pytest.raises(ValueError):add(c,s,sha,reviewer="two",point=(20,20),ref=a)
    b=add(c,s,sha,reviewer="two",ref=a)
    assert p.verified(c,"a","front",sha,(40,40))[0]["evidence_refs"]==[a,b]
    assert p.verified(c,"a","front","changed",(40,40))==[]
    assert p.verified(c,"a","front",sha,(41,40))==[]

@pytest.mark.parametrize("point",[(-1,0),(40,1),(float("nan"),0),(True,1)])
def test_invalid_coordinates(setup,point):
    c,s,sha=setup
    with pytest.raises(ValueError):add(c,s,sha,point=point)

def test_immutable(setup):
    c,s,sha=setup
    add(c,s,sha)
    with pytest.raises(sqlite3.IntegrityError):c.execute("DELETE FROM defect_observations")

def test_ingestion_matches_verified_evidence(setup,monkeypatch):
    c,s,sha=setup
    for aid in ("a","b"):
        ref=add(c,s,sha,aid=aid)
        add(c,s,sha,aid=aid,reviewer="two",ref=ref)
    monkeypatch.setattr(review,"compare_images",lambda *args:dict(registered=True,transform=np.eye(3).tolist()))
    result=ingestion.compare_candidate(s,"a","b","front",conn=c)
    assert result["defect_status"]=="human_corroborated"
    assert len(result["defect_matches"])==1
    assert result["physical_identity"]=="undetermined"
    assert len(result["defect_matches"][0]["reference_evidence"])==2
