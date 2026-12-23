import json
import sqlite3
import pytest
from gradeforge import derived_evidence as de
from gradeforge.prediction_publication import record

@pytest.fixture
def bound(monkeypatch):
    c=sqlite3.connect(":memory:")
    c.execute("CREATE TABLE analyses(id TEXT PRIMARY KEY,result_json TEXT)")
    result={"front":{"findings":[{"evidence":{"files":{"primary":{"file":"front_crop.png"}}}}]}}
    c.execute("INSERT INTO analyses VALUES (?,?)",("a",json.dumps(result)))
    de.initialize(c)
    for name in ("rect/front","crop/front_crop.png"):
        c.execute("INSERT INTO derived_evidence VALUES (?,?,?,?)",("a",name,"{}",name))
    monkeypatch.setattr(de,"read",lambda c,aid,name:b"verified")
    key=record(c,"a","binary",None,"epoch",None,result)
    de.bind(c,key,"a",result,"epoch")
    yield c,result,key
    c.close()

def test_valid(bound):
    c,result,key=bound
    assert de.verify_binding(c,"a")[0]==key

def test_revision_changed(bound):
    c,result,key=bound
    result["front"]["overlays"]=[]
    c.execute("UPDATE analyses SET result_json=?",(json.dumps(result),))
    with pytest.raises(ValueError):de.verify_binding(c,"a")

def test_republication_requires_binding(bound):
    c,result,key=bound
    record(c,"a","binary",None,"new_epoch",None,result)
    with pytest.raises(ValueError):de.verify_binding(c,"a")

def test_added_artifact(bound):
    c,_,_=bound
    c.execute("INSERT INTO derived_evidence VALUES ('a','crop/extra.png','{}','extra')")
    with pytest.raises(ValueError):de.verify_binding(c,"a")

def test_remote_failure(bound,monkeypatch):
    c,_,_=bound
    def fail(*args):raise ValueError("Corrupted remote evidence")
    monkeypatch.setattr(de,"read",fail)
    with pytest.raises(ValueError):de.verify_binding(c,"a")

def test_missing_required(bound):
    c,result,_=bound
    result["back"]={}
    with pytest.raises(ValueError):de.manifest(c,"a",result)

def test_binding_immutable(bound):
    c,_,_=bound
    with pytest.raises(sqlite3.IntegrityError):c.execute("DELETE FROM derived_bindings")
    with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE derived_bindings SET generation='other'")
