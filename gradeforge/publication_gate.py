"""Database generation token; publication must hold the SQLite writer lock."""
import hashlib
import json
from contextlib import contextmanager
from .model_revocation import tables, require

class AuthorizationChanged(RuntimeError):pass

def digest(model):
    return hashlib.sha256(json.dumps(model,sort_keys=True,allow_nan=False).encode()).hexdigest()

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS authorization_epoch(id INTEGER PRIMARY KEY CHECK(id=1), epoch INTEGER NOT NULL CHECK(epoch>=0))")
    c.execute("INSERT INTO authorization_epoch SELECT 1,0 WHERE NOT EXISTS(SELECT 1 FROM authorization_epoch WHERE id=1)")
    c.execute("CREATE TRIGGER IF NOT EXISTS authorization_epoch_no_delete BEFORE DELETE ON authorization_epoch BEGIN SELECT RAISE(ABORT,'authorization epoch cannot be deleted'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS authorization_epoch_no_replace BEFORE INSERT ON authorization_epoch WHEN EXISTS(SELECT 1 FROM authorization_epoch WHERE id=NEW.id) BEGIN SELECT RAISE(ABORT,'authorization epoch cannot be replaced'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS authorization_epoch_monotonic BEFORE UPDATE ON authorization_epoch WHEN NEW.id!=OLD.id OR NEW.epoch!=OLD.epoch+1 BEGIN SELECT RAISE(ABORT,'authorization epoch must advance'); END")
    for table in ("model_versions","ordinal_versions","binary_activation","binary_activation_history","binary_artifacts","ordinal_activation","ordinal_activation_history","model_revocations"):
        if table not in tables(c):continue
        for op in ("INSERT","UPDATE","DELETE"):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS epoch_{table}_{op.lower()} AFTER {op} ON {table} BEGIN UPDATE authorization_epoch SET epoch=epoch+1 WHERE id=1; END")

def generation(c):
    initialize(c)
    t=tables(c)
    # Include activation history and binary status timestamps to detect ABA changes.
    queries={"model_versions":"SELECT version,status,promoted_ts,retired_ts FROM model_versions ORDER BY version",
             "ordinal_activation_history":"SELECT * FROM ordinal_activation_history ORDER BY seq",
             "ordinal_activation":"SELECT * FROM ordinal_activation ORDER BY id",
             "model_revocations":"SELECT * FROM model_revocations ORDER BY registry,version"}
    return digest({"epoch":c.execute("SELECT epoch FROM authorization_epoch WHERE id=1").fetchone()[0],"state":{k:[list(r) for r in c.execute(q)] for k,q in queries.items() if k in t}})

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
        raise AuthorizationChanged("Publication token required")
    epoch,model=token
    if generation(c)!=epoch:raise AuthorizationChanged("Model generation changed")
    if model is None:return
    version=model.get("version")
    require(c,"binary",version)
    from .binary_activation import active, verified
    if active(c)!=version:raise AuthorizationChanged("Champion unavailable")
    try:
        if verified(c,version)!=model:raise AuthorizationChanged("Model artifact changed")
    except (ValueError,TypeError,KeyError) as exc:raise AuthorizationChanged("Evidence invalidated") from exc

@contextmanager
def publication_transaction(store):
    """Own the writer transaction; commit revocations before yielding any write access."""
    from .provenance_scan import scan
    with store._conn() as c:
        c.execute("BEGIN IMMEDIATE")
        invalid=scan(c,store)
        if invalid:
            c.commit()
            raise AuthorizationChanged("Scientific provenance invalidated")
        c.execute("SAVEPOINT publication_writes")
        yield c
        invalid=scan(c,store)
        if invalid:
            c.execute("ROLLBACK TO publication_writes")
            c.execute("RELEASE publication_writes")
            from .model_revocation import revoke_cards
            revoke_cards(c,invalid,"Evidence invalidated during publication")
            c.commit()
            raise AuthorizationChanged("Scientific provenance invalidated during publication")
        c.execute("RELEASE publication_writes")
