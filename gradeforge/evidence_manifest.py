"""Immutable provenance records; never backfill missing original evidence as trusted."""
import hashlib
import json
import time

def encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)

def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS evidence_manifests(analysis_id TEXT PRIMARY KEY,payload TEXT NOT NULL,sha TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS certification_manifests(id TEXT PRIMARY KEY,card_uid TEXT NOT NULL,payload TEXT NOT NULL,sha TEXT NOT NULL)")
    for table,key in (("evidence_manifests","analysis_id"),("certification_manifests","id")):
        for op in ("UPDATE","DELETE"):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable provenance'); END")
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_replace BEFORE INSERT ON {table} WHEN EXISTS(SELECT 1 FROM {table} WHERE {key}=NEW.{key}) BEGIN SELECT RAISE(ABORT,'immutable provenance'); END")

def inventory(store,aid):
    directory=store.dir/"originals"/aid
    out={}
    if directory.exists():
        for p in sorted(directory.iterdir()):
            if p.is_symlink() or not p.is_file() or p.suffix!=".bin":raise ValueError("Unexpected original artifact")
            data=p.read_bytes()
            out[p.name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
    return out

def seal_images(c,store,aid,expected):
    initialize(c)
    actual=inventory(store,aid)
    if actual!=expected:raise ValueError("Original evidence changed before sealing")
    c.execute("INSERT INTO evidence_manifests VALUES (?,?,?)",(aid,encode(actual),digest(actual)))

def verify_images(c,store,aid):
    row=c.execute("SELECT payload,sha FROM evidence_manifests WHERE analysis_id=?",(aid,)).fetchone()
    if not row:raise ValueError("Missing original evidence manifest")
    expected=json.loads(row[0])
    if digest(expected)!=row[1] or inventory(store,aid)!=expected:raise ValueError("Original evidence manifest mismatch")
    return expected

def certification(c,uid):
    row=c.execute("SELECT * FROM submissions WHERE card_uid=?",(uid,)).fetchone()
    if not row:raise ValueError("Missing certification")
    return dict(row)

def seal_certification(c,uid):
    initialize(c)
    payload={"submission":certification(c,uid),"recorded":time.time()}
    key=digest(payload)
    c.execute("INSERT INTO certification_manifests VALUES (?,?,?,?)",(key,uid,encode(payload),key))
    return key

def verify_certification(c,uid):
    row=c.execute("SELECT id,payload,sha FROM certification_manifests WHERE card_uid=? ORDER BY rowid DESC LIMIT 1",(uid,)).fetchone()
    if not row:raise ValueError("Missing certification manifest")
    value=json.loads(row[1])
    if digest(value)!=row[0] or row[0]!=row[2] or value["submission"]!=certification(c,uid):raise ValueError("Certification manifest mismatch")
    return value
