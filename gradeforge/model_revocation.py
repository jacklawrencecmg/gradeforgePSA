"""Permanent model-version revocations. Call mutations inside a write transaction."""
import json
import time

def tables(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS model_revocations(registry TEXT NOT NULL,version TEXT NOT NULL,reason TEXT NOT NULL,created REAL NOT NULL,PRIMARY KEY(registry,version))")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS model_revocations_{op.lower()} BEFORE {op} ON model_revocations BEGIN SELECT RAISE(ABORT,'permanent model revocation'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS model_revocations_replace BEFORE INSERT ON model_revocations WHEN EXISTS(SELECT 1 FROM model_revocations WHERE registry=NEW.registry AND version=NEW.version) BEGIN SELECT RAISE(ABORT,'permanent model revocation'); END")

def revoked(c,registry,version):
    return "model_revocations" in tables(c) and bool(c.execute("SELECT 1 FROM model_revocations WHERE registry=? AND version=?",(registry,version)).fetchone())

def require(c,registry,version):
    if revoked(c,registry,version):raise ValueError("Model permanently revoked; new version and validation required")

def revoke(c,registry,version,reason):
    if registry not in ("binary","ordinal") or not version or not reason:raise ValueError("Invalid revocation")
    initialize(c)
    if not revoked(c,registry,version):
        c.execute("INSERT INTO model_revocations VALUES (?,?,?,?)",(registry,version,reason,time.time()))
    if registry=="binary" and "model_versions" in tables(c):
        c.execute("UPDATE model_versions SET status='revoked' WHERE version=?",(version,))
    if registry=="binary" and "binary_activation" in tables(c):
        c.execute("DELETE FROM binary_activation WHERE version=?",(version,))
    if registry=="ordinal" and "ordinal_activation" in tables(c):
        c.execute("DELETE FROM ordinal_activation WHERE version=?",(version,))

def revoke_cards(c,uids,reason):
    """Invalidate every known version referencing these cards, not just active champions."""
    uids=set(uids); t=tables(c)
    if "model_versions" in t:
        for v in list(c.execute("SELECT version,snapshot_id FROM model_versions")):
            s=c.execute("SELECT manifest_json FROM dataset_snapshots WHERE id=?",(v[1],)).fetchone()
            if not s or any(r["card_uid"] in uids for r in json.loads(s[0])):
                revoke(c,"binary",v[0],reason)
    if "ordinal_versions" in t:
        for v in list(c.execute("SELECT id,snapshot FROM ordinal_versions")):
            s=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(v[1],)).fetchone()
            if not s or any(r["card_uid"] in uids for r in json.loads(s[0])):
                revoke(c,"ordinal",v[0],reason)
    if {"prospective_predictions","prospective_protocols"}<=t:
        for row in c.execute("SELECT payload FROM prospective_predictions"):
            p=json.loads(row[0])
            if p["card_uid"] in uids:
                protocol=c.execute("SELECT payload FROM prospective_protocols WHERE id=?",(p["protocol"],)).fetchone()
                if not protocol:raise ValueError("Missing prospective protocol")
                revoke(c,"ordinal",json.loads(protocol[0])["version"],reason)
