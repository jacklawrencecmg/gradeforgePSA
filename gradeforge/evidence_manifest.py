"""Immutable provenance records; never backfill missing original evidence as trusted."""
import hashlib
import json
import time
import os
import stat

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

def signature(s):
    return (s.st_dev,s.st_ino,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def inventory(store,aid):
    directory=store.dir/"originals"/aid
    out={}
    if directory.is_symlink():raise ValueError("Unexpected evidence directory")
    if directory.exists():
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            before=os.fstat(fd)
            names=sorted(os.listdir(fd))
            for name in names:
                if not name.endswith(".bin"):raise ValueError("Unexpected original artifact")
                filefd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
                with os.fdopen(filefd,"rb") as stream:
                    first=os.fstat(stream.fileno())
                    if not stat.S_ISREG(first.st_mode) or first.st_nlink!=1:raise ValueError("Unexpected original artifact")
                    data=stream.read()
                    last=os.fstat(stream.fileno())
                    current=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    if signature(first)!=signature(last) or signature(last)!=signature(current):raise ValueError("Concurrent evidence modification")
                    out[name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
            if names!=sorted(os.listdir(fd)) or signature(before)!=signature(os.fstat(fd)) or signature(before)!=signature(directory.lstat()):
                raise ValueError("Concurrent evidence directory modification")
        finally:os.close(fd)
    return out

def seal_images(c,store,aid,expected,original_bytes=None):
    initialize(c)
    from .evidence_backend import required
    if required() and original_bytes is None:raise ValueError('In-memory production evidence required')
    actual=({name:{'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)} for name,data in original_bytes.items()} if original_bytes is not None else inventory(store,aid))
    if actual!=expected:raise ValueError("Original evidence changed before sealing")
    from .evidence_objects import put
    from .evidence_backend import backend
    writer=backend(write=True)
    reader=backend() if writer else None
    for name,meta in actual.items():
        data=original_bytes[name] if original_bytes is not None else (store.dir/"originals"/aid/name).read_bytes()
        if writer:
            sealed=writer.put(data)
            if any(sealed[k]!=meta[k] for k in ("sha256","bytes")):
                raise ValueError("Evidence changed during object creation")
            reader.read(sealed)
            actual[name]=sealed
        elif put(store,data)!=meta:
            raise ValueError("Evidence changed during object creation")
    c.execute("INSERT INTO evidence_manifests VALUES (?,?,?)",(aid,encode(actual),digest(actual)))

def verify_images(c,store,aid):
    row=c.execute("SELECT payload,sha FROM evidence_manifests WHERE analysis_id=?",(aid,)).fetchone()
    if not row:raise ValueError("Missing original evidence manifest")
    expected=json.loads(row[0])
    if not isinstance(expected,dict) or digest(expected)!=row[1]:raise ValueError("Original evidence manifest mismatch")
    from .evidence_objects import verify
    from .evidence_backend import backend
    reader=backend()
    for meta in expected.values():
        if reader:reader.read(meta)
        else:
            if "version_id" in meta:raise ValueError("Remote evidence backend required")
            verify(store,meta["sha256"],meta["bytes"])
    return expected

def original_object(c,store,aid,name):
    """Resolve only a sealed object; never fall back to mutable staging paths."""
    from .evidence_objects import verify
    manifest=verify_images(c,store,aid)
    if name not in manifest:return None
    meta=manifest[name]
    from .evidence_backend import backend
    reader=backend()
    if reader:raise ValueError("Production evidence paths prohibited")
    return verify(store,meta["sha256"],meta["bytes"])

def original_bytes(c,store,aid,name):
    from .evidence_backend import backend
    from .evidence_objects import verify
    manifest=verify_images(c,store,aid)
    if name not in manifest:return None
    meta=manifest[name]
    reader=backend()
    if reader:return reader.read(meta)
    data=verify(store,meta["sha256"],meta["bytes"]).read_bytes()
    if len(data)!=meta["bytes"] or hashlib.sha256(data).hexdigest()!=meta["sha256"]:
        raise ValueError("Evidence changed during read")
    return data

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
