"""Permanent role separation for ordinal development and validation."""
import json
import hashlib

FIELDS=("card_uid","analysis_id","group_key")

def identities(rows):
    result=set()
    for row in rows:
        for field in FIELDS:
            value=row.get(field)
            if not isinstance(value,str) or not value.strip():
                raise ValueError("Missing cohort identity: "+field)
            result.add((field,value))
    return result

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS ordinal_identity_ledger(kind TEXT NOT NULL, identity TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('development','validation')), owner TEXT NOT NULL, PRIMARY KEY(kind,identity))")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS ordinal_identity_no_{op.lower()} BEFORE {op} ON ordinal_identity_ledger BEGIN SELECT RAISE(ABORT,'permanent cohort reservation'); END")
    # Also block INSERT OR REPLACE, which can bypass delete triggers.
    c.execute("""CREATE TRIGGER IF NOT EXISTS ordinal_identity_no_replace BEFORE INSERT ON ordinal_identity_ledger
        WHEN EXISTS(SELECT 1 FROM ordinal_identity_ledger WHERE kind=NEW.kind AND identity=NEW.identity)
        BEGIN SELECT RAISE(ABORT,'permanent cohort reservation'); END""")

def check(c,rows,role,owner=None):
    for kind,value in identities(rows):
        prior=c.execute("SELECT role,owner FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(kind,value)).fetchone()
        if prior and (prior[0]!=role or (role=="validation" and prior[1]!=owner)):
            raise ValueError("Permanent cohort leakage: "+kind)

def reserve(c,rows,role,owner):
    check(c,rows,role,owner)
    for kind,value in sorted(identities(rows)):
        if not c.execute("SELECT 1 FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(kind,value)).fetchone():
            c.execute("INSERT INTO ordinal_identity_ledger VALUES (?,?,?,?)",(kind,value,role,owner))

def _decode(payload,sha):
    value=json.loads(payload)
    actual=hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()
    if actual!=sha: raise ValueError("Legacy cohort evidence integrity failure")
    return value

def backfill(c):
    """Recover all historical development and reserved validation identities."""
    for v in c.execute("SELECT id,snapshot,status FROM ordinal_versions"):
        s=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(v["snapshot"],)).fetchone()
        if not s: raise ValueError("Missing historical snapshot")
        rows=_decode(s[0],v["snapshot"])
        reserve(c,[r for r in rows if r["partition"] in ("train","val")],"development",v["id"])
        if v["status"] in ("testing","research_evaluated"):
            reserve(c,[r for r in rows if r["partition"]=="test"],"validation",v["id"])
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='prospective_predictions'").fetchone():
        for p in c.execute("SELECT payload,sha FROM prospective_predictions"):
            row=_decode(p[0],p[1])
            reserve(c,[row],"validation","prospective:"+row["protocol"])
    for table,field in (("ordinal_test_cards","card_uid"),("ordinal_test_groups","group_key")):
        for row in c.execute(f"SELECT {field},version FROM {table}"):
            prior=c.execute("SELECT role,owner FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(field,row[0])).fetchone()
            if not prior or tuple(prior)!=("validation",row[1]):
                raise ValueError("Unresolved historical test reservation")
