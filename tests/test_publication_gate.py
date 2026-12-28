import sqlite3
import threading
import pytest
from gradeforge import publication_gate as gate, model_revocation as rev

class Store:
    registry_only=True

def test_missing_token():
    with sqlite3.connect(":memory:") as c:
        with pytest.raises(gate.AuthorizationChanged):gate.verify(c,Store(),None)

@pytest.mark.parametrize("revoke_first",[True,False])
def test_concurrent_publication(tmp_path,revoke_first):
    db=tmp_path/"gate.db"
    with sqlite3.connect(db) as c:
        rev.initialize(c)
        c.execute("CREATE TABLE results(id INTEGER)")
        token=(gate.generation(c),None)
    locked=threading.Event()
    release=threading.Event()
    errors=[]
    def first():
        try:
            with sqlite3.connect(db,timeout=5) as c:
                c.execute("BEGIN IMMEDIATE")
                if revoke_first:rev.revoke(c,"ordinal","v","fixture")
                else:
                    gate.verify(c,Store(),token)
                    c.execute("INSERT INTO results VALUES (1)")
                locked.set()
                assert release.wait(5)
        except BaseException as e:errors.append(e)
    def second():
        try:
            assert locked.wait(5)
            with sqlite3.connect(db,timeout=5) as c:
                c.execute("BEGIN IMMEDIATE")
                if revoke_first:
                    with pytest.raises(gate.AuthorizationChanged):gate.verify(c,Store(),token)
                else:rev.revoke(c,"ordinal","v","fixture")
        except BaseException as e:errors.append(e)
    a=threading.Thread(target=first);b=threading.Thread(target=second)
    a.start();b.start()
    assert locked.wait(5)
    release.set()
    a.join(6);b.join(6)
    assert not a.is_alive() and not b.is_alive() and not errors
    with sqlite3.connect(db) as c:
        assert rev.revoked(c,"ordinal","v")
        assert c.execute("SELECT COUNT(*) FROM results").fetchone()[0]==int(not revoke_first)

def test_generation_changes_on_activation_history():
    with sqlite3.connect(":memory:") as c:
        c.execute("CREATE TABLE ordinal_activation_history(seq INTEGER,version TEXT)")
        token=(gate.generation(c),None)
        c.execute("INSERT INTO ordinal_activation_history VALUES (1,'a')")
        with pytest.raises(gate.AuthorizationChanged):gate.verify(c,Store(),token)
