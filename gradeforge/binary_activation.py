import hashlib
import json
import os
import tempfile
from .model_revocation import require, tables

def encode(model):
    return json.dumps(model,sort_keys=True,allow_nan=False,separators=(",",":"))

def sha(payload):
    return hashlib.sha256(payload.encode()).hexdigest()

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS binary_artifacts(version TEXT PRIMARY KEY,payload TEXT NOT NULL,sha TEXT NOT NULL,test_sha TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS binary_activation(id INTEGER PRIMARY KEY CHECK(id=1),version TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS binary_activation_history(seq INTEGER PRIMARY KEY AUTOINCREMENT,version TEXT,previous TEXT,operation TEXT NOT NULL)")
    for table in ("binary_artifacts","binary_activation_history"):
        for op in ("UPDATE","DELETE"):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable binary evidence'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS binary_artifacts_replace BEFORE INSERT ON binary_artifacts WHEN EXISTS(SELECT 1 FROM binary_artifacts WHERE version=NEW.version) BEGIN SELECT RAISE(ABORT,'immutable binary artifact'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS binary_history_replace BEFORE INSERT ON binary_activation_history WHEN EXISTS(SELECT 1 FROM binary_activation_history WHERE seq=NEW.seq) BEGIN SELECT RAISE(ABORT,'immutable activation history'); END")

def seal(c,version,model,report):
    initialize(c)
    require(c,"binary",version)
    payload=encode(model)
    c.execute("INSERT INTO binary_artifacts VALUES (?,?,?,?)",(version,payload,sha(payload),sha(encode(report))))

def active(c):
    if "binary_activation" not in tables(c):return None
    row=c.execute("SELECT version FROM binary_activation WHERE id=1").fetchone()
    return row[0] if row else None

def verified(c,version):
    from .gem_model import FEATURE_VERSION
    from .identity_reconciliation import validate_binary
    require(c,"binary",version)
    row=c.execute("SELECT * FROM model_versions WHERE version=?",(version,)).fetchone()
    artifact=c.execute("SELECT * FROM binary_artifacts WHERE version=?",(version,)).fetchone()
    if not row or not artifact:raise ValueError("Unsealed model")
    model=json.loads(artifact["payload"])
    report=json.loads(row["test_json"] or "{}")
    if sha(artifact["payload"])!=artifact["sha"] or sha(encode(report))!=artifact["test_sha"]:raise ValueError("Artifact or test report changed")
    if row["synthetic"] or model.get("synthetic") is not False or model.get("validated") is not True or model.get("feature_version")!=FEATURE_VERSION or model.get("reference_label")!="held-out test predictions" or model.get("version")!=version or model.get("snapshot_id")!=row["snapshot_id"]:raise ValueError("Model authorization invalid")
    if report.get("evaluated") is not True or report.get("synthetic") is not False or report.get("validity",{}).get("passed") is not True or report.get("snapshot")!=row["snapshot_id"]:raise ValueError("Test authorization invalid")
    validate_binary(c,row["snapshot_id"])
    return model

def activate(c,version,previous,operation):
    initialize(c)
    if active(c)!=previous:raise ValueError("Concurrent activation change")
    if version is not None:verified(c,version)
    c.execute("DELETE FROM binary_activation")
    if version is not None:c.execute("INSERT INTO binary_activation VALUES (1,?)",(version,))
    c.execute("INSERT INTO binary_activation_history(version,previous,operation) VALUES (?,?,?)",(version,previous,operation))

def atomic_write(path,model):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".model-")
    try:
        with os.fdopen(fd,"w") as f:
            f.write(encode(model))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        d=os.open(path.parent,os.O_RDONLY)
        try:os.fsync(d)
        finally:os.close(d)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
