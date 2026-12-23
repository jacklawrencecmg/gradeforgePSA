"""Database generation token; publication must hold the SQLite writer lock."""
import hashlib
import json
from .model_revocation import tables, require

class AuthorizationChanged(RuntimeError):pass

def digest(model):
    return hashlib.sha256(json.dumps(model,sort_keys=True,allow_nan=False).encode()).hexdigest()

def generation(c):
    t=tables(c)
    # Include activation history and binary status timestamps to detect ABA changes.
    queries={"model_versions":"SELECT version,status,promoted_ts,retired_ts FROM model_versions ORDER BY version",
             "ordinal_activation_history":"SELECT * FROM ordinal_activation_history ORDER BY seq",
             "ordinal_activation":"SELECT * FROM ordinal_activation ORDER BY id",
             "model_revocations":"SELECT * FROM model_revocations ORDER BY registry,version"}
    return digest({k:[list(r) for r in c.execute(q)] for k,q in queries.items() if k in t})

def capture(store):
    with store._conn() as c:
        before=generation(c)
    model=store.load_model()
    with store._conn() as c:
        after=generation(c)
    if before!=after:raise AuthorizationChanged("Model generation changed")
    return model,(after,model)

def verify(c,store,token):
    if token is None:
        if store.registry_only:raise AuthorizationChanged("Publication token required")
        return
    epoch,model=token
    if generation(c)!=epoch:raise AuthorizationChanged("Model generation changed")
    if model is None:return
    version=model.get("version")
    require(c,"binary",version)
    if store.registry_only:
        from .identity_reconciliation import validate_binary
        row=c.execute("SELECT snapshot_id,status FROM model_versions WHERE version=?",(version,)).fetchone()
        if not row or row["status"]!="champion":raise AuthorizationChanged("Champion unavailable")
        try:validate_binary(c,row["snapshot_id"])
        except (ValueError,TypeError,KeyError) as exc:raise AuthorizationChanged("Evidence invalidated") from exc
        path=store.dir/"models"/"champion.json"
        if json.loads(path.read_text())!=model:raise AuthorizationChanged("Model artifact changed")
