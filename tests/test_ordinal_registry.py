import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace
import pytest
from gradeforge.ordinal_registry import OrdinalRegistry

class Store:
    def __init__(self,path):
        self.path=path
    @contextmanager
    def _conn(self):
        c=sqlite3.connect(self.path)
        c.row_factory=sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

@pytest.fixture
def registry(tmp_path):
    row=dict(card_uid="fixture",analysis_id="fixture-analysis",eligible=True,synthetic=False,partition="train",
             psa_grade=8,features={"fixture":1})
    card=dict(eligible_for_training=True,origin="real_physical_card",partition="train",
              group_key="fixture-group",submission=dict(verification_status="verified",grade=8))
    ds=SimpleNamespace(store=Store(tmp_path/"test.db"),rows=lambda:[row],get_card=lambda _:card)
    return OrdinalRegistry(ds),row,card

def test_snapshot_is_immutable(registry):
    reg,row,card=registry
    sid=reg.snapshot()
    row["features"]["fixture"]=2
    assert reg._partitions(sid)[0][0]["features"]["fixture"]==1
    assert reg.snapshot()!=sid

def test_snapshot_tampering_detected(registry):
    reg,_,_=registry
    sid=reg.snapshot()
    with reg.store._conn() as c:
        c.execute("UPDATE ordinal_snapshots SET payload='[]' WHERE id=?",(sid,))
    with pytest.raises(ValueError,match="integrity"):
        reg._partitions(sid)

def test_unverified_snapshot_rejected(registry):
    reg,_,card=registry
    card["submission"]["verification_status"]="unverified"
    with pytest.raises(ValueError,match="Unverified"):
        reg.snapshot()

def test_release_and_rollback_blocked(registry):
    reg,_,_=registry
    with pytest.raises(ValueError,match="promotion blocked"):
        reg.promote("fixture")
    with pytest.raises(ValueError,match="No authorized"):
        reg.rollback()

def test_explicit_test_confirmation(registry):
    reg,_,_=registry
    with pytest.raises(ValueError,match="confirmation"):
        reg.evaluate("fixture")
