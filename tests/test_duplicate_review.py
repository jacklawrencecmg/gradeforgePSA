import sqlite3
import numpy as np
import pytest
from gradeforge import duplicate_review as d
from gradeforge import ordinal_leakage as ledger

@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as c:
        d.initialize(c)
        ledger.initialize(c)
        yield c

@pytest.mark.parametrize("decision,blocked",[("distinct",False),("duplicate",True),("unresolved",True)])
def test_review_quarantine(db,decision,blocked):
    key=d.open_case(db,"a","b","reporter",{"method":"fixture"})
    assert d.quarantined(db,"a") and d.quarantined(db,"b")
    d.review(db,key,"reviewer",decision,"documented fixture")
    assert d.quarantined(db,"a")==blocked
    assert d.quarantined(db,"b")==blocked

def test_self_review_denied(db):
    key=d.open_case(db,"a","b","Reporter",{})
    with pytest.raises(ValueError):d.review(db,key," reporter ","distinct","reason")

def test_stale_snapshot_blocked(db):
    rows=[dict(card_uid="a",analysis_id="x",group_key="g")]
    ledger.reserve(db,rows,"development","v1")
    d.open_case(db,"a","b","reporter",{})
    with pytest.raises(ValueError,match="quarantine"):ledger.reserve(db,rows,"development","v2")

def test_registration_failure_abstains(monkeypatch):
    monkeypatch.setattr(d,"artwork_features",lambda a:None)
    monkeypatch.setattr(d,"register_artwork",lambda *a,**k:None)
    im=np.zeros((100,100,3),np.uint8)
    assert d.compare_images(im,im)=={"registered":False,"physical_identity":"undetermined"}

def test_defect_correspondence_requires_corroboration():
    a=[dict(kind="scratch",point=[10,10],corroborated=True)]
    b=[dict(kind="scratch",point=[11,10],corroborated=False)]
    reg=dict(registered=True,transform=np.eye(3).tolist())
    assert d.defect_correspondence(a,b,reg)==[]
    b[0]["corroborated"]=True
    assert len(d.defect_correspondence(a,b,reg))==1
    assert d.defect_correspondence(a,b+b,reg)==[]

@pytest.mark.parametrize("sql",["DELETE FROM duplicate_cases","UPDATE duplicate_cases SET actor='x'","DELETE FROM duplicate_reviews"])
def test_immutable_review(db,sql):
    key=d.open_case(db,"a","b","reporter",{})
    d.review(db,key,"reviewer","distinct","reason")
    with pytest.raises(sqlite3.IntegrityError):db.execute(sql)
