import hashlib
import json
from .evidence_backend import backend
from .publication_gate import digest

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS derived_evidence(aid TEXT,name TEXT,payload TEXT,sha TEXT,PRIMARY KEY(aid,name))")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS derived_no_{op.lower()} BEFORE {op} ON derived_evidence BEGIN SELECT RAISE(ABORT,'immutable derived evidence'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS derived_no_replace BEFORE INSERT ON derived_evidence WHEN EXISTS(SELECT 1 FROM derived_evidence WHERE aid=NEW.aid AND name=NEW.name) BEGIN SELECT RAISE(ABORT,'immutable derived evidence'); END")

def read(c,aid,name):
    # Reads must not acquire a second SQLite writer lock during publication.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='derived_evidence'").fetchone():
        return None
    row=c.execute("SELECT payload,sha FROM derived_evidence WHERE aid=? AND name=?",(aid,name)).fetchone()
    if not row:return None
    meta=json.loads(row[0])
    if digest(meta)!=row[1]:raise ValueError("Derived manifest mismatch")
    reader=backend()
    if reader is None:raise ValueError("Remote derived evidence required")
    return reader.read(meta)

def seal(c,aid,name,data):
    initialize(c)
    data=bytes(data)
    existing=read(c,aid,name)
    if existing is not None:
        if existing!=data:raise ValueError("Derived evidence replacement prohibited")
        return existing
    writer=backend(write=True)
    reader=backend()
    if writer is None or reader is None:raise ValueError("Remote derived evidence required")
    meta=writer.put(data)
    if reader.read(meta)!=data:raise ValueError("Derived evidence mismatch")
    c.execute("INSERT INTO derived_evidence VALUES (?,?,?,?)",(aid,name,json.dumps(meta,sort_keys=True),digest(meta)))
    return data

def required_names(result):
    names=set()
    for side in ("front","back"):
        s=result.get(side)
        if not isinstance(s,dict):continue
        names.add("rect/"+side)
        for finding in s.get("findings",[]):
            for item in finding.get("evidence",{}).get("files",{}).values():
                if isinstance(item,dict) and item.get("file"):
                    names.add("crop/"+item["file"])
    return names

def manifest(c,aid,result):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='derived_evidence'").fetchone():
        raise ValueError("Missing derived evidence table")
    rows=c.execute("SELECT name,sha FROM derived_evidence WHERE aid=? AND name NOT LIKE 'report/%' ORDER BY name",(aid,)).fetchall()
    entries=dict(rows)
    if not entries or not required_names(result)<=entries.keys():
        raise ValueError("Required derived evidence missing")
    for name in entries:
        if read(c,aid,name) is None:raise ValueError("Derived artifact missing")
    return entries

def binding_table(c):
    c.execute("CREATE TABLE IF NOT EXISTS derived_bindings(publication_id TEXT PRIMARY KEY,aid TEXT,revision TEXT,generation TEXT,manifest_sha TEXT)")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS derived_binding_no_{op.lower()} BEFORE {op} ON derived_bindings BEGIN SELECT RAISE(ABORT,'immutable binding'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS derived_binding_no_replace BEFORE INSERT ON derived_bindings WHEN EXISTS(SELECT 1 FROM derived_bindings WHERE publication_id=NEW.publication_id) BEGIN SELECT RAISE(ABORT,'immutable binding'); END")

def bind(c,key,aid,result,epoch):
    binding_table(c)
    sha=digest(manifest(c,aid,result))
    c.execute("INSERT INTO derived_bindings VALUES (?,?,?,?,?)",(key,aid,digest(result),epoch,sha))
    return sha

def verify_binding(c,aid):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='derived_bindings'").fetchone():
        raise ValueError("Missing derived binding table")
    row=c.execute("SELECT id,result_sha,generation FROM prediction_publications WHERE analysis_id=? AND registry='binary' ORDER BY rowid DESC LIMIT 1",(aid,)).fetchone()
    current=c.execute("SELECT result_json FROM analyses WHERE id=?",(aid,)).fetchone()
    if not row or not current:raise ValueError("Missing assessment publication")
    result=json.loads(current[0])
    expected=(aid,digest(result),row[2],digest(manifest(c,aid,result)))
    bound=c.execute("SELECT aid,revision,generation,manifest_sha FROM derived_bindings WHERE publication_id=?",(row[0],)).fetchone()
    if not bound or tuple(bound)!=expected or row[1]!=expected[1]:raise ValueError("Derived publication binding mismatch")
    return (row[0],*expected)
