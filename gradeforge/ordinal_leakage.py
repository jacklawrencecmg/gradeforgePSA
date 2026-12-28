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

def expanded(c,rows):
    from .identity_reconciliation import members
    result=identities(rows)
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for row in rows:
        for uid in members(c,row["card_uid"]):
            result.add(("card_uid",uid))
            if "cards" in tables:
                card=c.execute("SELECT group_key FROM cards WHERE card_uid=?",(uid,)).fetchone()
                if card and card[0]:result.add(("group_key",card[0]))
            if "card_images" in tables:
                result.update(("analysis_id",r[0]) for r in c.execute("SELECT analysis_id FROM card_images WHERE card_uid=?",(uid,)))
    return result

def check(c,rows,role,owner=None):
    from .duplicate_review import quarantined
    from .identity_reconciliation import members
    rows=list(rows)
    identities(rows)  # Validate required identifiers before indexing or resolving aliases.
    from .identity_reconciliation import canonical
    roots=[canonical(c,r["card_uid"]) for r in rows]
    if len(roots)!=len(set(roots)):
        raise ValueError("Repeated canonical physical card in cohort")
    if any(quarantined(c,uid) for r in rows for uid in members(c,r["card_uid"])):
        raise ValueError("Unresolved duplicate quarantine")
    for kind,value in expanded(c,rows):
        prior=c.execute("SELECT role,owner FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(kind,value)).fetchone()
        if prior and (prior[0]!=role or (role=="validation" and prior[1]!=owner)):
            raise ValueError("Permanent cohort leakage: "+kind)

def reserve(c,rows,role,owner):
    rows=list(rows)
    check(c,rows,role,owner)
    for kind,value in sorted(expanded(c,rows)):
        if not c.execute("SELECT 1 FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(kind,value)).fetchone():
            c.execute("INSERT INTO ordinal_identity_ledger VALUES (?,?,?,?)",(kind,value,role,owner))

def historical_reserve(c,rows,role,owner):
    # Preserve original reservations even after a card becomes quarantined.
    # New uses still check the entire current identity component.
    for kind,value in sorted(identities(rows)):
        prior=c.execute("SELECT role,owner FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(kind,value)).fetchone()
        if prior:
            if prior[0]!=role or (role=="validation" and prior[1]!=owner):
                raise ValueError("Conflicting historical cohort reservation")
        else:c.execute("INSERT INTO ordinal_identity_ledger VALUES (?,?,?,?)",(kind,value,role,owner))

def _decode(payload,sha):
    value=json.loads(payload)
    actual=hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()
    if actual!=sha: raise ValueError("Legacy cohort evidence integrity failure")
    return value

def backfill(c):
    """Recover all historical development and reserved validation identities."""
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for v in (c.execute("SELECT id,snapshot,status FROM ordinal_versions") if "ordinal_versions" in tables else []):
        s=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(v["snapshot"],)).fetchone()
        if not s: raise ValueError("Missing historical snapshot")
        rows=_decode(s[0],v["snapshot"])
        historical_reserve(c,[r for r in rows if r["partition"] in ("train","val")],"development",v["id"])
        if v["status"] in ("testing","research_evaluated"):
            historical_reserve(c,[r for r in rows if r["partition"]=="test"],"validation",v["id"])
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='prospective_predictions'").fetchone():
        for p in c.execute("SELECT payload,sha FROM prospective_predictions"):
            row=_decode(p[0],p[1])
            historical_reserve(c,[row],"validation","prospective:"+row["protocol"])
    for table,field in (("ordinal_test_cards","card_uid"),("ordinal_test_groups","group_key")):
        for row in (c.execute(f"SELECT {field},version FROM {table}") if table in tables else []):
            prior=c.execute("SELECT role,owner FROM ordinal_identity_ledger WHERE kind=? AND identity=?",(field,row[0])).fetchone()
            if not prior or tuple(prior)!=("validation",row[1]):
                raise ValueError("Unresolved historical test reservation")

    if "model_versions" in tables:
        for v in c.execute("SELECT version,snapshot_id,status,test_json FROM model_versions"):
            s=c.execute("SELECT manifest_json,sha FROM dataset_snapshots WHERE id=?",(v["snapshot_id"],)).fetchone()
            if not s: raise ValueError("Missing binary historical snapshot")
            rows=json.loads(s[0])
            if hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()!=s[1]:
                raise ValueError("Binary historical snapshot integrity failure")
            for r in rows:
                card=c.execute("SELECT group_key FROM cards WHERE card_uid=?",(r["card_uid"],)).fetchone()
                if not card: raise ValueError("Missing historical card identity")
                if r.get("group_key") and r["group_key"]!=card[0]:raise ValueError("Historical group identity changed")
                r["group_key"]=r.get("group_key") or card[0]
            owner="binary:"+v["version"]
            historical_reserve(c,[r for r in rows if r["partition"] in ("train","val")],"development",owner)
            if v["test_json"] or v["status"] in ("passed_test","failed_test","champion","retired","rolled_back"):
                historical_reserve(c,[r for r in rows if r["partition"]=="test"],"validation",owner)
