"""Deterministic thread interleavings; model math and champion selection are fixtures."""
import json
import hashlib
from gradeforge.evidence_objects import path as object_path
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
import pytest
from gradeforge import ordinal_inference as oi
from gradeforge.evidence_manifest import seal_images, inventory
from gradeforge.prediction_publication import record
from gradeforge.model_revocation import revoke, revoked, require

@pytest.fixture
def setup(tmp_path, monkeypatch):
    def connect():
        c=sqlite3.connect(tmp_path/"race.sqlite",timeout=10)
        c.row_factory=sqlite3.Row
        return c
    store=SimpleNamespace(dir=tmp_path,_conn=connect)
    from gradeforge.publication_gate import generation
    from gradeforge.model_revocation import initialize
    features={k:0.5 for k in oi.gm.FEATURE_NAMES}
    model={"feature_version":oi.gm.FEATURE_VERSION,"validated_scope":{
        "card_type_finish_pairs":[["sports","chrome"]],
        "feature_bounds":{k:[0,1] for k in features}}}
    def authorized(c,v):
        require(c,"ordinal",v)
        return model
    registry=SimpleNamespace(store=store,load_champion=lambda:model,_authorized=authorized)
    monkeypatch.setattr(oi.gm,"snapshot",lambda g,r:{"features":features,"grade_ceiling":{"conservative":9},"finish":"chrome"})
    result={"gem":{"card_traits":{"card_type":"sports","finish":"chrome"},
                    "missing_evidence":[],"unresolved_characteristics":[],"unreviewed_findings":[]},
            "analysis_confidence":{"projection_supported":True},
            "integrity":{"assessment_complete":True,"independent_verification":True,"unresolved_features":[]}}
    with connect() as c:
        c.execute("CREATE TABLE analyses(id TEXT PRIMARY KEY,result_json TEXT)")
        c.execute("CREATE TABLE ordinal_activation(id INTEGER PRIMARY KEY,version TEXT)")
        c.execute("INSERT INTO ordinal_activation VALUES (1,'v1')")
        for aid in ("a","b"):
            folder=tmp_path/"originals"/aid
            folder.mkdir(parents=True)
            (folder/"front_primary.bin").write_bytes(aid.encode())
            c.execute("INSERT INTO analyses VALUES (?,?)",(aid,json.dumps(result)))
            seal_images(c,store,aid,inventory(store,aid))
            record(c,aid,"binary",None,"epoch",None,result)
        initialize(c)
        generation(c)
    entered,release=Event(),Event()
    def distribution(*args):
        entered.set()
        if not release.wait(10):raise RuntimeError("Test synchronization timeout")
        return {"probabilities":{str(i):float(i==9) for i in range(1,11)}}
    monkeypatch.setattr(oi,"research_distribution",distribution)
    def predict(aid):
        with connect() as c:b=oi.bound_inputs(c,store,aid)
        return oi.predict(registry,analysis_id=aid,**{k:b[k] for k in ("features","ceiling","evidence","finish","card_type")})
    return store,result,entered,release,predict

@pytest.mark.parametrize("mutation",["assessment","substitution","republish","photo_bytes","photo_added","photo_removed","revocation","activation_aba"])
def test_concurrent_mutation_blocks_publication(setup,mutation):
    store,result,entered,release,predict=setup
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(predict,"a")
        try:
            assert entered.wait(10),"Inference did not reach model execution"
            with store._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                if mutation=="assessment":
                    result["integrity"]["assessment_complete"]=False
                    c.execute("UPDATE analyses SET result_json=? WHERE id='a'",(json.dumps(result),))
                elif mutation=="substitution":
                    # A different assessment with the same features, but distinct metadata.
                    result["gem"]["card_traits"]["card_type"]="tcg"
                    c.execute("UPDATE analyses SET result_json=? WHERE id='b'",(json.dumps(result),))
                    c.execute("UPDATE analyses SET result_json=(SELECT result_json FROM analyses WHERE id='b') WHERE id='a'")
                elif mutation=="republish":
                    record(c,"a","binary",None,"epoch",None,result)
                elif mutation=="photo_bytes":
                    obj=object_path(store,hashlib.sha256(b"a").hexdigest())
                    obj.chmod(0o600)
                    obj.write_bytes(b"tampered")
                    obj.chmod(0o400)
                elif mutation=="photo_added":
                    obj=object_path(store,hashlib.sha256(b"a").hexdigest())
                    # An added hard link violates the sealed object single-link invariant.
                    (obj.parent/"extra-link").hardlink_to(obj)
                elif mutation=="photo_removed":
                    object_path(store,hashlib.sha256(b"a").hexdigest()).unlink()
                elif mutation=="revocation":
                    revoke(c,"ordinal","v1","concurrent evidence invalidation")
                elif mutation=="activation_aba":
                    c.execute("UPDATE ordinal_activation SET version='v2'")
                    c.execute("UPDATE ordinal_activation SET version='v1'")
        finally:
            release.set()
        output=future.result(timeout=15)
    assert output["grade"] is None
    assert output["probabilities"] is None
    with store._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM prediction_publications WHERE registry='ordinal'").fetchone()[0]==0
        if mutation=="revocation":
            assert revoked(c,"ordinal","v1")
            assert not c.execute("SELECT 1 FROM ordinal_activation").fetchone()
            with pytest.raises(ValueError):require(c,"ordinal","v1")

def test_identical_features_distinct_physical_evidence(setup):
    store,_,entered,release,predict=setup
    release.set()
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=list(pool.map(predict,("a","b")))
    assert a["grade"]==b["grade"]==9
    assert a["assessment_publication_id"]!=b["assessment_publication_id"]
    assert a["manifest_sha"]!=b["manifest_sha"]
    assert a["publication_id"]!=b["publication_id"]
    with store._conn() as c:
        rows=c.execute("SELECT analysis_id,payload FROM prediction_publications WHERE registry='ordinal' ORDER BY analysis_id").fetchall()
        assert [r[0] for r in rows]==["a","b"]
        for row,output in zip(rows,(a,b)):
            assert json.loads(row[1])["manifest_sha"]==output["manifest_sha"]


@pytest.mark.parametrize("mutation",["photo_bytes","photo_added","photo_removed"])
def test_staging_isolation_during_inference(setup,mutation):
    store,_,entered,release,predict=setup
    with store._conn() as c:
        before=oi.bound_inputs(c,store,"a")
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(predict,"a")
        try:
            assert entered.wait(10)
            folder=store.dir/"originals/a"
            if mutation=="photo_bytes":
                (folder/"front_primary.bin").write_bytes(b"tampered")
            elif mutation=="photo_added":
                (folder/"extra.bin").write_bytes(b"extra")
            else:
                (folder/"front_primary.bin").unlink()
            with store._conn() as c:
                assert oi.bound_inputs(c,store,"a")==before
        finally:
            release.set()
        output=future.result(timeout=15)
    assert output["grade"]==9
    assert output["manifest_sha"]==before["manifest_sha"]
    with store._conn() as c:
        rows=c.execute("SELECT analysis_id,payload FROM prediction_publications WHERE registry='ordinal'").fetchall()
        assert len(rows)==1
        assert rows[0][0]=="a"
        assert json.loads(rows[0][1])["manifest_sha"]==before["manifest_sha"]

@pytest.mark.parametrize("statement",[
    "UPDATE evidence_manifests SET payload='{}' WHERE analysis_id='a'",
    "DELETE FROM evidence_manifests WHERE analysis_id='a'",
    "INSERT OR REPLACE INTO evidence_manifests VALUES ('a','{}','fake')"])
def test_sealed_manifest_mutation_rejected(setup,statement):
    store,_,_,_,_=setup
    with store._conn() as c:
        before=oi.bound_inputs(c,store,"a")
        with pytest.raises(sqlite3.IntegrityError,match="immutable provenance"):
            c.execute(statement)
        assert oi.bound_inputs(c,store,"a")==before
