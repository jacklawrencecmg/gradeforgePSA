"""Separate ordinal registry; never replaces the binary production champion."""
import hashlib
import json
import uuid
from . import ordinal_model as om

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
            """)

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
        model=om.fit_candidate(tr,va)
        version="ordinal-"+uuid.uuid4().hex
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
            # Reserve the entire test cohort before computing any metrics.
            # A failed or interrupted evaluation cannot reuse these cards.
            for r in te:
                c.execute("INSERT INTO ordinal_test_cards VALUES (?,?)",(r["card_uid"],version))
            for g in sorted({r["group_key"] for r in te}):
                c.execute("INSERT INTO ordinal_test_groups VALUES (?,?)",(g,version))
            c.execute("UPDATE ordinal_versions SET status='testing' WHERE id=?",(version,))
        result=om.evaluate_candidate(json.loads(row["model"]),tr,va,te)
        report=dict(version=version,snapshot=row["snapshot"],metrics=result["heldout"],
                    validated=False,production_authorized=False)
        with self.store._conn() as c:
            c.execute("UPDATE ordinal_versions SET status='research_evaluated',evaluation=? WHERE id=?",
                      (encode(report),version))
        return report

    def promote(self,version):
        raise ValueError("Ordinal promotion blocked: scientific release gates not implemented")

    def rollback(self):
        # No ordinal model is authorized yet. Never modify the binary champion.
        raise ValueError("No authorized ordinal champion")
