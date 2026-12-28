import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace
import pytest
from gradeforge.ordinal_prospective import ProspectiveRegistry

@pytest.fixture
def registry(tmp_path):
    class Store:
        @contextmanager
        def _conn(self):
            c=sqlite3.connect(tmp_path/"test.db")
            c.row_factory=sqlite3.Row
            try:
                with c: yield c
            finally: c.close()
    store=Store()
    return ProspectiveRegistry(SimpleNamespace(store=store,ds=object()))

@pytest.mark.parametrize("table",["prospective_protocols","prospective_predictions","prospective_outcomes"])
@pytest.mark.parametrize("operation",["UPDATE","DELETE"])
def test_evidence_immutable(registry,table,operation):
    with registry.store._conn() as c:
        registry._put(c,table,"id",{"value":1})
    with pytest.raises(sqlite3.IntegrityError):
        with registry.store._conn() as c:
            c.execute(f"UPDATE {table} SET payload='{{}}'" if operation=="UPDATE" else f"DELETE FROM {table}")
    with registry.store._conn() as c:
        assert registry._get(c,table,"id")=={"value":1}

def test_incomplete_cohort_rejected(registry):
    with registry.store._conn() as c:
        registry._put(c,"prospective_protocols","p",{"target_n":200})
    with pytest.raises(ValueError,match="not fully enrolled"):
        registry.report("p")

@pytest.mark.parametrize("n",[199,True,200.5])
def test_invalid_protocol_size(registry,n):
    with pytest.raises(ValueError,match="200"):
        registry.preregister("v",target_n=n,reviewer="reviewer")

def test_unknown_prediction_rejected(registry):
    with pytest.raises(ValueError,match="Missing prospective evidence"):
        registry.record_outcome("unknown")
