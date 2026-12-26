import sqlite3
from concurrent.futures import ThreadPoolExecutor
import pytest
from gradeforge import ordinal_leakage as ledger

@pytest.fixture
def db(tmp_path):
    path=tmp_path/"ledger.db"
    with sqlite3.connect(path) as c: ledger.initialize(c)
    return path

def row():
    return dict(card_uid="card",analysis_id="analysis",group_key="group")

@pytest.mark.parametrize("field",ledger.FIELDS)
@pytest.mark.parametrize("owner",["heldout-v1","prospective:p1"])
def test_validation_identity_never_develops(db,field,owner):
    with sqlite3.connect(db) as c:
        ledger.reserve(c,[row()],"validation",owner)
        alias={k:"new-"+k for k in ledger.FIELDS};alias[field]=row()[field]
        with pytest.raises(ValueError,match=field):
            ledger.reserve(c,[alias],"development","v2")

@pytest.mark.parametrize("field",ledger.FIELDS)
def test_development_identity_never_validates(db,field):
    with sqlite3.connect(db) as c:
        ledger.reserve(c,[row()],"development","v1")
        alias={k:"new-"+k for k in ledger.FIELDS};alias[field]=row()[field]
        with pytest.raises(ValueError,match=field):
            ledger.reserve(c,[alias],"validation","v2")

def test_stale_snapshot_and_reuse(db):
    old=row()
    with sqlite3.connect(db) as c: ledger.reserve(c,[old],"validation","v1")
    with sqlite3.connect(db) as c:
        with pytest.raises(ValueError): ledger.reserve(c,[old],"development","v2")
        with pytest.raises(ValueError): ledger.reserve(c,[old],"validation","v2")
        ledger.reserve(c,[old],"validation","v1")

@pytest.mark.parametrize("sql",["DELETE FROM ordinal_identity_ledger",
    "UPDATE ordinal_identity_ledger SET role='development'",
    "INSERT OR REPLACE INTO ordinal_identity_ledger VALUES ('card_uid','card','development','v2')"])
def test_reservation_immutable(db,sql):
    with sqlite3.connect(db) as c:
        ledger.reserve(c,[row()],"validation","v1")
        with pytest.raises(sqlite3.IntegrityError): c.execute(sql)

@pytest.mark.parametrize("field",ledger.FIELDS)
def test_missing_identity(db,field):
    r=row();del r[field]
    with sqlite3.connect(db) as c:
        with pytest.raises(ValueError): ledger.reserve(c,[r],"development","v1")

def test_concurrent_role_conflict(db):
    def attempt(role):
        with sqlite3.connect(db,timeout=10) as c:
            c.execute("BEGIN IMMEDIATE")
            try: ledger.reserve(c,[row()],role,role)
            except ValueError: return False
            return True
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt,["development","validation"]))==[False,True]

def test_development_reuse_allowed(db):
    with sqlite3.connect(db) as c:
        ledger.reserve(c,[row()],"development","v1")
        ledger.reserve(c,[row()],"development","v2")
        assert c.execute("SELECT COUNT(*) FROM ordinal_identity_ledger").fetchone()[0]==3
