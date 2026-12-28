import json
import sqlite3
from types import SimpleNamespace
import pytest
from gradeforge import ordinal_inference as oi
from gradeforge.publication_gate import digest
from gradeforge.prediction_publication import record
from gradeforge.evidence_manifest import seal_images, inventory

@pytest.fixture
def fixture(tmp_path,monkeypatch):
    def connect():
        c=sqlite3.connect(tmp_path/"db.sqlite")
        c.row_factory=sqlite3.Row
        return c
    store=SimpleNamespace(dir=tmp_path,_conn=connect)
    result={"gem":{"card_traits":{"card_type":"sports","finish":"chrome"},
                   "missing_evidence":[],"unresolved_characteristics":[],"unreviewed_findings":[]},
            "analysis_confidence":{"projection_supported":True},
            "integrity":{"assessment_complete":True,"independent_verification":True,"unresolved_features":[]}}
    monkeypatch.setattr(oi.gm,"snapshot",lambda g,r:{"features":{"x":1},"grade_ceiling":{"conservative":9},"finish":g["card_traits"]["finish"]})
    with connect() as c:
        c.execute("CREATE TABLE analyses(id TEXT PRIMARY KEY,result_json TEXT)")
        for aid in ("a","b"):
            folder=tmp_path/"originals"/aid
            folder.mkdir(parents=True)
            (folder/"front_primary.bin").write_bytes(aid.encode())
            c.execute("INSERT INTO analyses VALUES (?,?)",(aid,json.dumps(result)))
            seal_images(c,store,aid,inventory(store,aid))
            record(c,aid,"binary",None,"epoch",None,result)
    return store,result

def test_exact_binding(fixture):
    store,_=fixture
    with store._conn() as c:
        a=oi.bound_inputs(c,store,"a")
        b=oi.bound_inputs(c,store,"b")
    assert a["ceiling"]==9
    assert a["features"]=={"x":1}
    assert a["assessment_publication_id"]!=b["assessment_publication_id"]
    assert a["manifest_sha"]!=b["manifest_sha"]

@pytest.mark.parametrize("field,value",[("features",{"x":2}),("ceiling",10),("finish","paper"),("card_type","tcg"),("evidence",{})])
def test_mismatched_input_rejected(fixture,field,value):
    store,_=fixture
    with store._conn() as c:bound=oi.bound_inputs(c,store,"a")
    args={k:bound[k] for k in ("features","ceiling","evidence","finish","card_type")}
    args[field]=value
    assert oi.predict(SimpleNamespace(store=store),analysis_id="a",**args)["abstention_reason"]=="assessment_input_mismatch"

def test_modified_assessment(fixture):
    store,result=fixture
    result["integrity"]["assessment_complete"]=False
    with store._conn() as c:
        c.execute("UPDATE analyses SET result_json=? WHERE id='a'",(json.dumps(result),))
        with pytest.raises(ValueError,match="publication mismatch"):oi.bound_inputs(c,store,"a")

def test_modified_photo(fixture):
    store,_=fixture
    from gradeforge.evidence_objects import path
    import hashlib
    obj=path(store,hashlib.sha256(b"a").hexdigest())
    obj.chmod(0o600)
    obj.write_bytes(b"changed")
    obj.chmod(0o400)
    with store._conn() as c:
        with pytest.raises(ValueError):oi.bound_inputs(c,store,"a")

def test_unknown_identity(fixture):
    store,_=fixture
    with store._conn() as c:
        with pytest.raises(ValueError):oi.bound_inputs(c,store,"unknown")
