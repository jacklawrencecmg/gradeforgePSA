import sqlite3
import pytest
from gradeforge import binary_activation as a, model_revocation as r

@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as c:
        c.row_factory=sqlite3.Row
        a.initialize(c)
        c.commit()
        yield c

@pytest.mark.parametrize("sql",["DELETE FROM binary_artifacts","UPDATE binary_artifacts SET sha='bad'","INSERT OR REPLACE INTO binary_artifacts VALUES ('v','{}','bad','bad')"])
def test_seal_immutable(db,sql):
    a.seal(db,"v",{"version":"v"},{})
    with pytest.raises(sqlite3.IntegrityError):db.execute(sql)

def test_activation_rollback(db,monkeypatch):
    monkeypatch.setattr(a,"verified",lambda c,v:{})
    a.activate(db,"a",None,"promote")
    db.commit()
    a.activate(db,"b","a","promote")
    db.rollback()
    assert a.active(db)=="a"
    assert db.execute("SELECT COUNT(*) FROM binary_activation_history").fetchone()[0]==1

def test_stale_activation(db,monkeypatch):
    monkeypatch.setattr(a,"verified",lambda c,v:{})
    a.activate(db,"a",None,"promote")
    with pytest.raises(ValueError):a.activate(db,"b",None,"promote")
    assert a.active(db)=="a"

def test_revocation_removes_pointer(db,monkeypatch):
    monkeypatch.setattr(a,"verified",lambda c,v:{})
    a.activate(db,"a",None,"promote")
    r.revoke(db,"binary","a","fixture")
    assert a.active(db) is None
    with pytest.raises(ValueError):a.seal(db,"a",{},{})

def test_atomic_file_failure(tmp_path,monkeypatch):
    path=tmp_path/"model.json"
    a.atomic_write(path,{"version":"a"})
    def fail(*args):raise OSError("simulated crash before replace")
    monkeypatch.setattr(a.os,"replace",fail)
    with pytest.raises(OSError):a.atomic_write(path,{"version":"b"})
    assert path.read_text()==a.encode({"version":"a"})
    assert list(tmp_path.iterdir())==[path]
