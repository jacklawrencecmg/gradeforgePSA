"""Separate ordinal registry; never replaces the binary production champion."""
import hashlib
import json
import uuid
import sqlite3
from .ordinal_release import authorize, assess, POLICY_VERSION
from . import ordinal_model as om
from . import ordinal_leakage as leakage

def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":"))

def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()

class OrdinalRegistry:
    def __init__(self, dataset):
        self.ds=dataset
        self.store=dataset.store
        with self.store._conn() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS ordinal_snapshots(id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS ordinal_versions(id TEXT PRIMARY KEY, snapshot TEXT NOT NULL,
                model TEXT NOT NULL, status TEXT NOT NULL, evaluation TEXT);
            CREATE TABLE IF NOT EXISTS ordinal_test_cards(card_uid TEXT PRIMARY KEY, version TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS ordinal_test_groups(group_key TEXT PRIMARY KEY, version TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS ordinal_seals(version TEXT PRIMARY KEY, model_sha TEXT NOT NULL,
                evaluation_sha TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS ordinal_activation(id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS ordinal_activation_history(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                version TEXT NOT NULL, previous TEXT, operation TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS ordinal_seals_no_update BEFORE UPDATE ON ordinal_seals
                BEGIN SELECT RAISE(ABORT,'immutable seal'); END;
            CREATE TRIGGER IF NOT EXISTS ordinal_seals_no_delete BEFORE DELETE ON ordinal_seals
                BEGIN SELECT RAISE(ABORT,'immutable seal'); END;
            """)
            c.execute("BEGIN IMMEDIATE")
            leakage.initialize(c)
            leakage.backfill(c)

    def snapshot(self):
        rows=[]
        for r in self.ds.rows():
            card=self.ds.get_card(r["card_uid"])
            if (r.get("eligible") is not True or r.get("synthetic") is not False
                    or not card or card.get("eligible_for_training") is not True
                    or card.get("origin")!="real_physical_card"
                    or (card.get("submission") or {}).get("verification_status")!="verified"):
                raise ValueError("Unverified registry evidence")
            if card["partition"]!=r["partition"] or card["submission"]["grade"]!=r["psa_grade"]:
                raise ValueError("Registry changed during snapshot")
            rows.append({**r,"group_key":card["group_key"]})
        rows.sort(key=lambda r:r["card_uid"])
        sid=digest(rows)
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            leakage.check(c,[r for r in rows if r["partition"] in ("train","val")],"development")
            leakage.check(c,[r for r in rows if r["partition"]=="test"],"validation")
            c.execute("INSERT OR IGNORE INTO ordinal_snapshots VALUES (?,?)",(sid,encode(rows)))
        return sid

    def _partitions(self,sid):
        with self.store._conn() as c:
            row=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(sid,)).fetchone()
        if not row:
            raise ValueError("Unknown ordinal snapshot")
        rows=json.loads(row["payload"])
        if digest(rows)!=sid or any(r["partition"] not in ("train","val","test") for r in rows):
            raise ValueError("Invalid snapshot integrity")
        return tuple([r for r in rows if r["partition"]==p] for p in ("train","val","test"))

    def train(self,sid):
        tr,va,_=self._partitions(sid)
        version="ordinal-"+uuid.uuid4().hex
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            leakage.reserve(c,tr+va,"development",version)
        model=om.fit_candidate(tr,va)
        with self.store._conn() as c:
            c.execute("INSERT INTO ordinal_versions VALUES (?,?,?,?,NULL)",
                      (version,sid,encode(model),"candidate"))
        return version

    def evaluate(self,version,confirm=False):
        if confirm is not True:
            raise ValueError("Explicit independent test confirmation required")
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM ordinal_versions WHERE id=?",(version,)).fetchone()
            if not row:
                raise ValueError("Unknown ordinal version")
            if row["evaluation"]:
                return json.loads(row["evaluation"])
            if row["status"]!="candidate":
                raise ValueError("Candidate required")
            tr,va,te=self._partitions(row["snapshot"])
            om._check((tr,va,te))
            leakage.reserve(c,tr+va,"development",version)
            leakage.reserve(c,te,"validation",version)
            # Reserve the entire test cohort before computing any metrics.
            # A failed or interrupted evaluation cannot reuse these cards.
            for r in te:
                c.execute("INSERT INTO ordinal_test_cards VALUES (?,?)",(r["card_uid"],version))
            for g in sorted({r["group_key"] for r in te}):
                c.execute("INSERT INTO ordinal_test_groups VALUES (?,?)",(g,version))
            c.execute("UPDATE ordinal_versions SET status='testing' WHERE id=?",(version,))
        result=om.evaluate_candidate(json.loads(row["model"]),tr,va,te)
        report=dict(version=version,snapshot=row["snapshot"],metrics=result["heldout"],
                    validated=False,production_authorized=False,policy_version=POLICY_VERSION,
                    independent_registry_evidence=True,prospective_validation=False)
        report["release_gates"]=assess(report,prospective=False)
        with self.store._conn() as c:
            c.execute("UPDATE ordinal_versions SET status='research_evaluated',evaluation=? WHERE id=?",
                      (encode(report),version))
            c.execute("INSERT INTO ordinal_seals VALUES (?,?,?)", (version,digest(json.loads(row["model"])),digest(report)))
        return report

    def _authorized(self,c,version):
        from .model_revocation import require
        require(c,"ordinal",version)
        row=c.execute("SELECT * FROM ordinal_versions WHERE id=?",(version,)).fetchone()
        seal=c.execute("SELECT * FROM ordinal_seals WHERE version=?",(version,)).fetchone()
        if not row or not seal or row["status"]!="research_evaluated":
            raise ValueError("Ordinal promotion blocked: sealed evaluation required")
        model=json.loads(row["model"])
        report=json.loads(row["evaluation"])
        if digest(model)!=seal["model_sha"] or digest(report)!=seal["evaluation_sha"]:
            raise ValueError("Ordinal artifact integrity failure")
        snap=c.execute("SELECT payload FROM ordinal_snapshots WHERE id=?",(row["snapshot"],)).fetchone()
        if not snap or digest(json.loads(snap["payload"]))!=row["snapshot"]:
            raise ValueError("Ordinal snapshot integrity failure")
        if report.get("version")!=version or report.get("snapshot")!=row["snapshot"]:
            raise ValueError("Ordinal evaluation identity mismatch")
        from .identity_reconciliation import validate_rows
        validate_rows(c,json.loads(snap["payload"]))
        prospective=self._prospective_evidence(c,version,row["snapshot"],seal["model_sha"])
        if authorize(model,report,prospective) is not True:
            raise ValueError("Ordinal release denied")
        return model

    def _prospective_evidence(self,c,version,snapshot,model_sha):
        from .ordinal_prospective import ProspectiveRegistry
        # Reuse the activation transaction; do not open another writer.
        reader=object.__new__(ProspectiveRegistry)
        tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"prospective_protocols","prospective_predictions","prospective_outcomes","prospective_reports"}<=tables:
            raise ValueError("Prospective evidence required")
        protocols=[]
        for r in c.execute("SELECT id FROM prospective_protocols"):
            protocol=reader._get(c,"prospective_protocols",r[0])
            if protocol["version"]==version:
                protocols.append((r[0],protocol))
        if len(protocols)!=1:
            raise ValueError("Exactly one prospective protocol required")
        key,protocol=protocols[0]
        if digest(protocol)!=key or protocol["snapshot"]!=snapshot or protocol["model_sha"]!=model_sha or protocol["policy"]!=POLICY_VERSION:
            raise ValueError("Prospective protocol identity mismatch")
        sealed=reader._get(c,"prospective_reports",key)
        if (sealed.get("version"),sealed.get("snapshot"),sealed.get("model_sha"),sealed.get("policy_version"),sealed.get("protocol"))!=(version,snapshot,model_sha,POLICY_VERSION,key):
            raise ValueError("Prospective report identity mismatch")
        from .identity_reconciliation import validate_rows
        predictions=[reader._get(c,"prospective_predictions",r[0]) for r in c.execute("SELECT id FROM prospective_predictions")]
        validate_rows(c,[p for p in predictions if p["protocol"]==key])
        if reader._report(c,key)!=sealed:
            raise ValueError("Prospective evidence changed")
        return sealed

    def _activate(self,c,version,operation):
        self._authorized(c,version)
        current=c.execute("SELECT version FROM ordinal_activation WHERE id=1").fetchone()
        previous=current["version"] if current else None
        if previous==version:
            return version
        c.execute("INSERT INTO ordinal_activation VALUES (1,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version",(version,))
        c.execute("INSERT INTO ordinal_activation_history(version,previous,operation) VALUES (?,?,?)",
                  (version,previous,operation))
        return version

    def promote(self,version):
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            return self._activate(c,version,"promote")

    def rollback(self):
        with self.store._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            current=c.execute("SELECT version FROM ordinal_activation WHERE id=1").fetchone()
            if not current:
                raise ValueError("No authorized ordinal champion")
            history=c.execute("SELECT previous FROM ordinal_activation_history WHERE version=? ORDER BY seq DESC LIMIT 1",
                              (current["version"],)).fetchone()
            if not history or not history["previous"]:
                raise ValueError("No previous ordinal champion")
            return self._activate(c,history["previous"],"rollback")

    def load_champion(self):
        try:
            with self.store._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                from .provenance_scan import scan
                scan(c,self.store)
                row=c.execute("SELECT version FROM ordinal_activation WHERE id=1").fetchone()
                if not row:return None
                try:return self._authorized(c,row["version"])
                except (ValueError,TypeError,KeyError,AttributeError,RuntimeError):
                    from .model_revocation import revoke
                    revoke(c,"ordinal",row["version"],"Champion evidence authorization failed")
                    return None
        except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,sqlite3.Error):
            return None
