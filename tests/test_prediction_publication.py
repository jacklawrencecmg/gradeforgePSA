import threading
import pytest
from gradeforge.storage import Store
from gradeforge import publication_gate as gate, model_revocation as rev

def test_store_atomic_audit(tmp_path,monkeypatch):
    store=Store(tmp_path)
    from gradeforge import learning
    monkeypatch.setattr(learning,"freeze",lambda *args:None)
    def fail(*args,**kwargs):raise RuntimeError("audit failed")
    monkeypatch.setattr(store,"log_prediction",fail)
    with pytest.raises(RuntimeError,match="audit failed"):
        store.save("fixture",{}, {},authorization=gate.capture(store)[1])
    with store._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM analyses").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM prediction_log").fetchone()[0]==0

def test_actual_store_concurrent_revocation(tmp_path,monkeypatch):
    store=Store(tmp_path)
    from gradeforge import learning
    monkeypatch.setattr(learning,"freeze",lambda *args:None)
    with store._conn() as c:
        rev.initialize(c)
        token=(gate.generation(c),None)
    locked=threading.Event()
    release=threading.Event()
    errors=[]
    def revoke():
        try:
            with store._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                rev.revoke(c,"binary","fixture","test")
                locked.set()
                assert release.wait(5)
        except BaseException as e:errors.append(e)
    def save():
        try:
            assert locked.wait(5)
            with pytest.raises(gate.AuthorizationChanged):
                store.save("fixture",{}, {},authorization=token)
        except BaseException as e:errors.append(e)
    a=threading.Thread(target=revoke)
    b=threading.Thread(target=save)
    a.start();b.start()
    assert locked.wait(5)
    release.set()
    a.join(6);b.join(6)
    assert not a.is_alive() and not b.is_alive() and not errors
    with store._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM analyses").fetchone()[0]==0
        assert c.execute("SELECT COUNT(*) FROM prediction_log").fetchone()[0]==0

def test_actual_store_publication(tmp_path,monkeypatch):
    store=Store(tmp_path)
    from gradeforge import learning
    monkeypatch.setattr(learning,"freeze",lambda *args:None)
    aid=store.save("fixture",{}, {},authorization=gate.capture(store)[1])
    with store._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM prediction_log WHERE analysis_id=?",(aid,)).fetchone()[0]==1
        assert c.execute("SELECT COUNT(*) FROM prediction_publications WHERE analysis_id=?",(aid,)).fetchone()[0]==1
    assert store.get_public(aid)["result"]["prediction_publication_status"]=="rules_only"
