import sqlite3
from types import SimpleNamespace
import json
import pytest
from gradeforge.publication_gate import publication_transaction, AuthorizationChanged
from gradeforge import model_revocation as rev

@pytest.mark.parametrize("registry",["binary","ordinal","both"])
def test_revocation_survives_rejected_publication(tmp_path,registry):
    path=tmp_path/"test.sqlite"
    def connect():
        c=sqlite3.connect(path)
        c.row_factory=sqlite3.Row
        return c
    store=SimpleNamespace(_conn=connect,dir=tmp_path,original_path=lambda *args:None)
    with connect() as c:
        c.execute("CREATE TABLE card_images(card_uid,analysis_id,phase,content_sha)")
        c.execute("INSERT INTO card_images VALUES ('card','photo','pre_grading',NULL)")
        c.execute("CREATE TABLE frozen(card_uid,analysis_id,snapshot_sha)")
        c.execute("CREATE TABLE gem_snapshots(analysis_id,snapshot_json,frozen)")
        c.execute("CREATE TABLE predictions(id)")
        if registry in ("binary","both"):
            c.execute("CREATE TABLE model_versions(version,snapshot_id,status)")
            c.execute("INSERT INTO model_versions VALUES ('b','s','champion')")
            c.execute("CREATE TABLE dataset_snapshots(id,manifest_json)")
            c.execute("INSERT INTO dataset_snapshots VALUES (?,?)",("s",json.dumps([{"card_uid":"card"}])))
            c.execute("CREATE TABLE binary_activation(version)")
            c.execute("INSERT INTO binary_activation VALUES ('b')")
        if registry in ("ordinal","both"):
            c.execute("CREATE TABLE ordinal_versions(id,snapshot)")
            c.execute("INSERT INTO ordinal_versions VALUES ('o','s')")
            c.execute("CREATE TABLE ordinal_snapshots(id,payload)")
            c.execute("INSERT INTO ordinal_snapshots VALUES (?,?)",("s",json.dumps([{"card_uid":"card"}])))
            c.execute("CREATE TABLE ordinal_activation(version)")
            c.execute("INSERT INTO ordinal_activation VALUES ('o')")
    with pytest.raises(AuthorizationChanged):
        with publication_transaction(store) as c:
            c.execute("INSERT INTO predictions VALUES (1)")
    with connect() as c:
        assert c.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]==0
        for name,version in (("binary","b"),("ordinal","o")):
            if registry in (name,"both"):
                assert rev.revoked(c,name,version)
                assert c.execute(f"SELECT COUNT(*) FROM {name}_activation").fetchone()[0]==0
                with pytest.raises(ValueError):rev.require(c,name,version)

def test_valid_preflight_does_not_commit_failed_prediction(tmp_path):
    path=tmp_path/"test.sqlite"
    store=SimpleNamespace(_conn=lambda:sqlite3.connect(path))
    with store._conn() as c:c.execute("CREATE TABLE predictions(id)")
    with pytest.raises(RuntimeError):
        with publication_transaction(store) as c:
            c.execute("INSERT INTO predictions VALUES (1)")
            raise RuntimeError("publication failed")
    with store._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]==0
