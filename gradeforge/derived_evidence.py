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
    initialize(c)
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
