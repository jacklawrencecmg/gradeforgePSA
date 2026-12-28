import json
import time
import uuid
from .publication_gate import digest
from .model_revocation import revoked

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS prediction_publications(id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL, registry TEXT NOT NULL, version TEXT, generation TEXT, model_sha TEXT, result_sha TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL)")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS prediction_publications_{op.lower()} BEFORE {op} ON prediction_publications BEGIN SELECT RAISE(ABORT,'immutable publication'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS prediction_publications_replace BEFORE INSERT ON prediction_publications WHEN EXISTS(SELECT 1 FROM prediction_publications WHERE id=NEW.id) BEGIN SELECT RAISE(ABORT,'immutable publication'); END")

def record(c,aid,registry,version,epoch,model,result):
    initialize(c)
    key=uuid.uuid4().hex
    c.execute("INSERT INTO prediction_publications VALUES (?,?,?,?,?,?,?,?,?)",(key,aid,registry,version,epoch,digest(model) if model is not None else None,digest(result),json.dumps(result,allow_nan=False),time.time()))
    return key

def historical_status(c,aid,result):
    from .model_revocation import tables
    if "prediction_publications" not in tables(c):return "legacy_unverified"
    row=c.execute("SELECT * FROM prediction_publications WHERE analysis_id=? AND registry='binary' ORDER BY rowid DESC LIMIT 1",(aid,)).fetchone()
    if not row:return "legacy_unverified"
    if row["result_sha"]!=digest(result):return "modified_since_publication"
    if row["version"] and revoked(c,"binary",row["version"]):return "revoked"
    return "historical_model_prediction" if row["version"] else ("rules_only" if row["generation"] else "legacy_unverified")

def public_result(c,aid,result):
    status=historical_status(c,aid,result)
    if status!="rules_only":
        # No denylist can guarantee that nested model outputs are absent.
        return {"prediction_publication_status":status,
                "grade_available":False,"assessment_complete":False,
                "gem":{"grade":None,"abstention_reason":"historical_prediction_withheld"}}
    return dict(result,prediction_publication_status=status)
