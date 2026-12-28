import sqlite3
import pytest
from gradeforge import identity_reconciliation as identity, ordinal_leakage as ledger
from gradeforge import duplicate_review as duplicates

@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as c:
        c.row_factory=sqlite3.Row
        c.execute("CREATE TABLE cards(card_uid TEXT PRIMARY KEY,group_key TEXT)")
        c.executemany("INSERT INTO cards VALUES (?,?)",[(x,"g"+x) for x in "abcd"])
        identity.initialize(c)
        duplicates.initialize(c)
        ledger.initialize(c)
        yield c

def confirm(c,a,b,decision="duplicate"):
    key=duplicates.open_case(c,a,b,"actor",{"fixture":True})
    duplicates.review(c,key,"reviewer",decision,"reviewed")

def row(uid):
    return {"card_uid":uid,"analysis_id":"photo"+uid,"group_key":"g"+uid}

def test_transitive_merge(db):
    confirm(db,"a","b")
    identity.reconcile(db,"a","b","third","confirmed")
    confirm(db,"b","c")
    identity.reconcile(db,"c","b","third","confirmed")
    assert identity.members(db,"a")=={"a","b","c"}
    assert identity.canonical(db,"b")==identity.canonical(db,"c")

def test_contradiction_across_components(db):
    confirm(db,"a","b")
    identity.reconcile(db,"a","b","third","confirmed")
    confirm(db,"a","c","distinct")
    confirm(db,"b","c")
    with pytest.raises(ValueError,match="Contradictory"):
        identity.reconcile(db,"b","c","third","confirmed")

@pytest.mark.parametrize("role,owner,new_role,new_owner",[
    ("development","binary:v","validation","ordinal:v"),
    ("validation","binary:v","development","ordinal:v"),
    ("validation","binary:v","validation","prospective:p"),
    ("validation","prospective:p","validation","binary:v")])
def test_alias_cannot_escape_reservation(db,monkeypatch,role,owner,new_role,new_owner):
    ledger.reserve(db,[row("a")],role,owner)
    confirm(db,"a","b")
    identity.reconcile(db,"a","b","third","confirmed")
    # Isolate cohort enforcement from the independent quarantine gate.
    monkeypatch.setattr(duplicates,"quarantined",lambda c,u:False)
    with pytest.raises(ValueError,match="Permanent cohort leakage"):
        ledger.check(db,[row("b")],new_role,new_owner)

def test_historical_backfill_preserves_quarantine(db):
    confirm(db,"a","b")
    identity.reconcile(db,"a","b","third","confirmed")
    ledger.historical_reserve(db,[row("a")],"validation","binary:v")
    assert db.execute("SELECT owner FROM ordinal_identity_ledger WHERE kind='card_uid' AND identity='a'").fetchone()[0]=="binary:v"
    with pytest.raises(ValueError):ledger.check(db,[row("b")],"development")

def test_alias_immutable(db):
    confirm(db,"a","b")
    identity.reconcile(db,"a","b","third","confirmed")
    for sql in ("DELETE FROM canonical_aliases","UPDATE canonical_aliases SET canonical='d'","INSERT OR REPLACE INTO canonical_aliases VALUES ('b','d','x','x',0)"):
        with pytest.raises(sqlite3.IntegrityError):db.execute(sql)
