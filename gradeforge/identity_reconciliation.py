import json
import hashlib
import time
from . import duplicate_review as duplicates

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS canonical_aliases(alias TEXT PRIMARY KEY,canonical TEXT NOT NULL,reviewer TEXT NOT NULL,reason TEXT NOT NULL,created REAL NOT NULL)")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS canonical_aliases_{op.lower()} BEFORE {op} ON canonical_aliases BEGIN SELECT RAISE(ABORT,'immutable identity reconciliation'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS canonical_aliases_replace BEFORE INSERT ON canonical_aliases WHEN EXISTS(SELECT 1 FROM canonical_aliases WHERE alias=NEW.alias) BEGIN SELECT RAISE(ABORT,'immutable identity reconciliation'); END")

def canonical(c,uid):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='canonical_aliases' AND type='table'").fetchone():return uid
    seen=set()
    while True:
        if uid in seen:raise ValueError("Canonical identity cycle")
        seen.add(uid)
        row=c.execute("SELECT canonical FROM canonical_aliases WHERE alias=?",(uid,)).fetchone()
        if not row:return uid
        uid=row[0]

def members(c,uid):
    root=canonical(c,uid)
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='canonical_aliases' AND type='table'").fetchone():return {root}
    return {root}|{r[0] for r in c.execute("SELECT alias FROM canonical_aliases") if canonical(c,r[0])==root}

def reconcile(c,a,b,reviewer,reason):
    initialize(c)
    if a==b or not reviewer or not reason.strip():raise ValueError("Distinct identities and documented reviewer required")
    for uid in (a,b):
        if not c.execute("SELECT 1 FROM cards WHERE card_uid=?",(uid,)).fetchone():raise ValueError("Unknown card")
    cases=c.execute("""SELECT d.id,d.actor,r.decision FROM duplicate_cases d LEFT JOIN duplicate_reviews r ON r.case_id=d.id WHERE (d.card_a=? AND d.card_b=?) OR (d.card_a=? AND d.card_b=?)""",(a,b,b,a)).fetchall()
    if not cases or not any(r["decision"]=="duplicate" for r in cases) or any(r["decision"]=="distinct" or r["actor"]==reviewer for r in cases):raise ValueError("Independent confirmed duplicate evidence required")
    left,right=members(c,a),members(c,b)
    root_a,root_b=canonical(c,a),canonical(c,b)
    if root_a==root_b:return root_a
    for row in c.execute("SELECT d.card_a,d.card_b,r.decision FROM duplicate_cases d JOIN duplicate_reviews r ON r.case_id=d.id WHERE r.decision='distinct'"):
        if (row[0] in left and row[1] in right) or (row[1] in left and row[0] in right):
            raise ValueError("Contradictory identity evidence across components")
    for r in cases:
        if r["decision"] is None:duplicates.review(c,r["id"],reviewer,"duplicate",reason)
    c.execute("INSERT INTO canonical_aliases VALUES (?,?,?,?,?)",(root_b,root_a,reviewer,reason,time.time()))
    from .model_revocation import revoke_cards
    revoke_cards(c,left|right,"Canonical physical identity reconciled")
    # Both records remain quarantined; no historical cohort is rewritten.
    return root_a

def validate_rows(c,rows):
    if not rows:raise ValueError("Missing scientific evidence")
    for r in rows:
        uid=r["card_uid"]
        if canonical(c,uid)!=uid or duplicates.quarantined(c,uid):raise ValueError("Scientific evidence quarantined or reconciled")
        card=c.execute("SELECT * FROM cards WHERE card_uid=?",(uid,)).fetchone()
        sub=c.execute("SELECT * FROM submissions WHERE card_uid=?",(uid,)).fetchone()
        if not card or card["excluded"] or not sub or sub["verification_status"]!="verified":raise ValueError("Scientific evidence invalidated")
        if card["origin"]!="real_physical_card" or not card["rights_attested"]:raise ValueError("Scientific rights or origin invalidated")
        if not sub["cert"] or sub["cert_page_grade"]!=sub["grade"] or not sub["verified_by"]:raise ValueError("Certification evidence invalidated")
        if "qualifier" in r and (sub["qualifier"] or "")!=(r["qualifier"] or ""):raise ValueError("Scientific qualifier changed")
        grade=r.get("psa_grade",r.get("grade"))
        if grade is not None and sub["grade"]!=grade:raise ValueError("Scientific grade changed")
        if "group_key" in r and card["group_key"]!=r["group_key"]:raise ValueError("Scientific group changed")
        if "partition" in r and card["partition"]!=r["partition"]:raise ValueError("Scientific partition changed")
        if "analysis_id" in r and grade is not None:
            frz=c.execute("SELECT analysis_id,snapshot_sha FROM frozen WHERE card_uid=?",(uid,)).fetchone()
            snap=c.execute("SELECT snapshot_json,frozen FROM gem_snapshots WHERE analysis_id=?",(r["analysis_id"],)).fetchone()
            if not frz or frz[0]!=r["analysis_id"] or not snap or not snap["frozen"]:raise ValueError("Frozen evidence changed")
            if hashlib.sha256(snap["snapshot_json"].encode()).hexdigest()!=frz[1]:raise ValueError("Frozen evidence hash changed")
            img=c.execute("SELECT * FROM card_images WHERE analysis_id=? AND card_uid=?",(r["analysis_id"],uid)).fetchone()
            if not img or img["phase"]!="pre_grading" or not img["captured_on"] or not sub["submitted_on"] or img["captured_on"]>sub["submitted_on"]:raise ValueError("Image provenance invalidated")
            value=json.loads(snap["snapshot_json"])
            if "snapshot" in r and value!=r["snapshot"]:raise ValueError("Frozen features changed")
            if "snapshot_sha" in r and hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()!=r["snapshot_sha"]:raise ValueError("Frozen feature hash changed")

def validate_binary(c,sid):
    row=c.execute("SELECT manifest_json,sha FROM dataset_snapshots WHERE id=?",(sid,)).fetchone()
    if not row:raise ValueError("Missing binary snapshot")
    rows=json.loads(row[0])
    if hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()!=row[1]:raise ValueError("Binary snapshot integrity failure")
    validate_rows(c,rows)
