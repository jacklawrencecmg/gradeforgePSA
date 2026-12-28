import json
import sqlite3
import pytest
from gradeforge import model_revocation as r, duplicate_review as d

@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as c:
        c.executescript("""
        CREATE TABLE model_versions(version TEXT,snapshot_id TEXT,status TEXT);
        CREATE TABLE dataset_snapshots(id TEXT,manifest_json TEXT);
        CREATE TABLE ordinal_versions(id TEXT,snapshot TEXT);
        CREATE TABLE ordinal_snapshots(id TEXT,payload TEXT);
        CREATE TABLE ordinal_activation(id INTEGER,version TEXT);
        """)
        for uid in ("a","z"):
            payload=json.dumps([{"card_uid":uid}])
            c.execute("INSERT INTO dataset_snapshots VALUES (?,?)",(uid,payload))
            c.execute("INSERT INTO ordinal_snapshots VALUES (?,?)",(uid,payload))
            c.execute("INSERT INTO model_versions VALUES (?,?,?)",("b"+uid,uid,"champion" if uid=="a" else "retired"))
            c.execute("INSERT INTO ordinal_versions VALUES (?,?)",("o"+uid,uid))
        c.execute("INSERT INTO ordinal_activation VALUES (1,'oa')")
        d.initialize(c)
        r.initialize(c)
        c.commit()
        yield c

def test_quarantine_revokes_both(db):
    d.open_case(db,"a","b","actor",{})
    assert r.revoked(db,"binary","ba")
    assert r.revoked(db,"ordinal","oa")
    assert not r.revoked(db,"binary","bz")
    assert not r.revoked(db,"ordinal","oz")
    assert db.execute("SELECT status FROM model_versions WHERE version='ba'").fetchone()[0]=="revoked"
    assert db.execute("SELECT * FROM ordinal_activation").fetchone() is None

def test_atomic_rollback(db):
    db.execute("BEGIN IMMEDIATE")
    d.open_case(db,"a","b","actor",{})
    db.rollback()
    assert not d.quarantined(db,"a")
    assert not r.revoked(db,"binary","ba")
    assert db.execute("SELECT version FROM ordinal_activation").fetchone()[0]=="oa"

@pytest.mark.parametrize("registry,version",[("binary","ba"),("ordinal","oa")])
def test_resolution_does_not_restore(db,registry,version):
    key=d.open_case(db,"a","b","actor",{})
    d.review(db,key,"reviewer","distinct","fixture")
    assert not d.quarantined(db,"a")
    with pytest.raises(ValueError):r.require(db,registry,version)
    r.require(db,registry,"new-version")

@pytest.mark.parametrize("sql",["DELETE FROM model_revocations","UPDATE model_revocations SET reason='changed'","INSERT OR REPLACE INTO model_revocations VALUES ('binary','ba','changed',0)"])
def test_immutable(db,sql):
    r.revoke(db,"binary","ba","fixture")
    with pytest.raises(sqlite3.IntegrityError):db.execute(sql)

def test_idempotent(db):
    r.revoke(db,"binary","ba","first")
    r.revoke(db,"binary","ba","second")
    assert db.execute("SELECT reason FROM model_revocations").fetchall()==[("first",)]
