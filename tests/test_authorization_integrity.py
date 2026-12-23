import sqlite3
import pytest
from gradeforge import publication_gate as gate
from gradeforge.storage import Store

@pytest.mark.parametrize("hosted",[False,True])
def test_missing_token_rejected(hosted):
    class Fixture:
        registry_only=hosted
    with sqlite3.connect(":memory:") as c:
        with pytest.raises(gate.AuthorizationChanged):
            gate.verify(c,Fixture(),None)

def test_epoch_detects_aba():
    with sqlite3.connect(":memory:") as c:
        c.execute("CREATE TABLE ordinal_activation(id INTEGER PRIMARY KEY,version TEXT)")
        c.execute("INSERT INTO ordinal_activation VALUES (1,'a')")
        before=gate.generation(c)
        c.execute("UPDATE ordinal_activation SET version='b'")
        c.execute("UPDATE ordinal_activation SET version='a'")
        assert gate.generation(c)!=before
        assert c.execute("SELECT epoch FROM authorization_epoch").fetchone()[0]==2

def test_epoch_transaction_rollback():
    with sqlite3.connect(":memory:") as c:
        c.execute("CREATE TABLE ordinal_activation(id INTEGER PRIMARY KEY,version TEXT)")
        before=gate.generation(c)
        c.commit()
        c.execute("INSERT INTO ordinal_activation VALUES (1,'a')")
        c.rollback()
        assert gate.generation(c)==before

@pytest.mark.parametrize("sql",["DELETE FROM authorization_epoch","UPDATE authorization_epoch SET epoch=0","INSERT OR REPLACE INTO authorization_epoch VALUES (1,0)"])
def test_epoch_cannot_reset(sql):
    with sqlite3.connect(":memory:") as c:
        gate.initialize(c)
        with pytest.raises(sqlite3.IntegrityError):c.execute(sql)

@pytest.mark.parametrize("sql",["DELETE FROM prediction_log","UPDATE prediction_log SET model_version='changed'","INSERT OR REPLACE INTO prediction_log(id) VALUES (1)"])
def test_actual_audit_immutable(tmp_path,sql):
    store=Store(tmp_path)
    with store._conn() as c:
        c.execute("INSERT INTO prediction_log(id,analysis_id) VALUES (1,'fixture')")
        with pytest.raises(sqlite3.IntegrityError):c.execute(sql)
        assert c.execute("SELECT analysis_id FROM prediction_log").fetchone()[0]=='fixture'
