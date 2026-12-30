"""SQLite history and PSA-outcome tracking."""
from __future__ import annotations

import os
from contextlib import ExitStack

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path

import cv2
import numpy as np

from .analyze import reassess
from .intelligence.service import Intelligence
from .cv.detect import decode_image
from .cv.evidence import write_evidence
from .findings import CATEGORIES
from . import gem_model
from .validation import compute_metrics

DATA_DIR = Path(os.environ.get("GRADEFORGE_DATA_DIR") or Path(__file__).resolve().parent.parent / "data")


class Store:
    def __init__(self, data_dir: Path | None = None):
        from .evidence_backend import validate_configuration
        validate_configuration()
        self.dir = Path(data_dir or DATA_DIR)
        for d in ("images", "evidence", "originals", "models"):
            directory = self.dir / d
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            if directory.is_symlink():
                raise ValueError("Private storage must be a local directory")
            directory.chmod(0o700)
        self.db = self.dir / "gradeforge.sqlite3"
        with self._conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS analysis_attempts(
                token TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, started REAL NOT NULL, aid TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS analyses(
                id TEXT PRIMARY KEY, created REAL, label TEXT, result_json TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS outcomes(
                analysis_id TEXT PRIMARY KEY, psa_grade INTEGER, note TEXT, recorded REAL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS outcome_meta(
                analysis_id TEXT PRIMARY KEY, qualifier TEXT, pre_submission_photos INTEGER, submitted_on TEXT,
                service TEXT, cert TEXT, excluded INTEGER, exclude_reason TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS gem_snapshots(
                analysis_id TEXT PRIMARY KEY, feature_version INTEGER, snapshot_json TEXT, frozen INTEGER, ts REAL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS prediction_log(
                id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id TEXT, ts REAL, model_version TEXT, p_psa10 REAL,
                threshold REAL, rules_verdict TEXT, conservative INTEGER, optimistic INTEGER, most_likely INTEGER)""")
            for op in ("UPDATE","DELETE"):
                c.execute(f"CREATE TRIGGER IF NOT EXISTS prediction_log_{op.lower()} BEFORE {op} ON prediction_log BEGIN SELECT RAISE(ABORT,'immutable prediction audit'); END")
            c.execute("CREATE TRIGGER IF NOT EXISTS prediction_log_replace BEFORE INSERT ON prediction_log WHEN EXISTS(SELECT 1 FROM prediction_log WHERE id=NEW.id) BEGIN SELECT RAISE(ABORT,'immutable prediction audit'); END")
            c.execute("""CREATE TABLE IF NOT EXISTS review_log(
                id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id TEXT, side TEXT, finding_id TEXT, action TEXT,
                reviewer TEXT, note TEXT, payload TEXT, ts REAL)""")

        self.db.chmod(0o600)
        self.intelligence = Intelligence(self.db)
        from .learning import migrate
        migrate(self)
        self.registry_only = False

    def _conn(self):
        conn = sqlite3.connect(self.db)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _record_identity(c, aid, result):
        rec = result.get("identification")
        if rec:
            c.execute("INSERT INTO ci_identifications VALUES (?,?,?,?,?,?)",
                      (aid,rec["revision"],rec["catalog_version"],(rec["identity"] or {}).get("variant_id"),
                       time.time(),json.dumps(rec, allow_nan=False)))

    def correct_identity(self, aid, revision, variant_id, fields):
        rec = self.get(aid)
        if not rec or not rec["result"].get("identification"):
            raise LookupError("Identity unavailable for this report")
        result = rec["result"]
        if result["identification"]["revision"] != revision:
            raise RuntimeError("Report changed. Reopen it before editing.")
        before = json.dumps(result)
        result["identification"] = self.intelligence.corrected(result["identification"],variant_id,fields)
        result.pop("market_analysis",None)
        from .publication_gate import capture, verify, publication_transaction
        model,token=capture(self)
        reassess(result, model=model, reliability=self.reliability())
        with publication_transaction(self) as c:
            verify(c,self,token)
            change=c.execute("UPDATE analyses SET result_json=? WHERE id=? AND result_json=?",
                             (json.dumps(result),aid,before))
            if change.rowcount != 1:
                raise RuntimeError("Report changed. Reopen it before editing.")
            self._publish(c,aid,result,token)
            self._record_identity(c,aid,result)
            c.execute("UPDATE gem_snapshots SET snapshot_json=?, ts=? WHERE analysis_id=? AND frozen=0",
                      (json.dumps(gem_model.snapshot(result["gem"], result)),time.time(),aid))
        return {"id":aid,"label":rec["label"],**result}

    def claim_attempt(self, token, fingerprint):
        """SQLite serializes competing workers. Never reopen another owner's result."""
        with self._conn() as c:
            c.execute("DELETE FROM analysis_attempts WHERE started < ?", (time.time()-86400,))
            inserted = c.execute("INSERT OR IGNORE INTO analysis_attempts VALUES (?,?,?,NULL)",
                                 (token, fingerprint, time.time()))
            if inserted.rowcount:
                return None
            row = c.execute("SELECT fingerprint,aid FROM analysis_attempts WHERE token=?", (token,)).fetchone()
            return row["aid"] if row["fingerprint"] == fingerprint and row["aid"] else False

    def completed_attempt(self, token):
        """Look up a published report without claiming, renewing or charging an attempt."""
        with self._conn() as c:
            row = c.execute("SELECT aid FROM analysis_attempts WHERE token=? AND started>=?",
                            (token, time.time() - 86400)).fetchone()
            return row["aid"] if row else None

    def release_attempt(self, token):
        with self._conn() as c:
            c.execute("DELETE FROM analysis_attempts WHERE token=? AND aid IS NULL", (token,))

    def guest_owns(self, aid, digest):
        with self._conn() as c:
            return c.execute("SELECT 1 FROM ci_editors WHERE analysis_id=? AND capability_digest=?",
                             (aid, digest)).fetchone() is not None

    def save(self, label: str, result: dict, arts: dict, editor=None, attempt=None, authorization=None) -> str:
        aid = uuid.uuid4().hex[:12]
        if result.get("digital_twin"):
            result["digital_twin"]["assessment_id"] = aid
        import hashlib
        from .evidence_backend import required
        remote=required()
        derived={}
        original_bytes={}
        expected_originals={}
        # Only roll back files created by this request. Never overwrite an existing artifact.
        with ExitStack() as pending:
            def write(path, data):
                with path.open("xb") as output:
                    pending.callback(path.unlink, missing_ok=True)
                    path.chmod(0o600)
                    output.write(data)

            for side, art in arts.items():
                if not art:
                    continue
                if side not in ("front", "back"):
                    raise ValueError("Invalid side")
                ok, image = cv2.imencode(".png", art["rect"])
                if not ok:
                    raise ValueError("Image encoding failed")
                if remote:derived[f"rect/{side}"]=image.tobytes()
                else:write(self.dir / "images" / f"{aid}_{side}.png", image)
                for folder, entries in (("evidence", art["evidence"]), ("originals", art["originals"])):
                    if remote and folder=="evidence":
                        for name,data in entries.items():
                            if not name or Path(name).name!=name or name in (".",".."):raise ValueError("Invalid artifact name")
                            derived["crop/"+name]=bytes(data)
                        continue
                    if remote and folder=="originals":
                        for name,data in entries.items():
                            if not name or Path(name).name!=name or name in (".",".."):raise ValueError("Invalid artifact name")
                            key=f"{side}_{name}.bin"
                            original_bytes[key]=bytes(data)
                            expected_originals[key]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
                        continue
                    directory = self.dir / folder / aid
                    if not directory.exists():
                        directory.mkdir(mode=0o700)
                        pending.callback(directory.rmdir)
                    for name, data in entries.items():
                        if not name or name in (".","..") or Path(name).name != name:
                            raise ValueError("Invalid artifact name")
                        if folder=="originals":
                            expected_originals[f"{side}_{name}.bin"]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data)}
                        write(directory / (name if folder=="evidence" else f"{side}_{name}.bin"), data)
            from .publication_gate import verify, publication_transaction
            with publication_transaction(self) as c:
                verify(c,self,authorization)
                c.execute("INSERT INTO analyses VALUES (?,?,?,?)", (aid, time.time(), label, json.dumps(result)))
                from .evidence_manifest import seal_images
                seal_images(c,self,aid,expected_originals,original_bytes if remote else None)
                from .derived_evidence import seal
                for name,data in derived.items():seal(c,aid,name,data)
                self._publish(c,aid,result,authorization)
                if attempt:
                    if not c.execute("UPDATE analysis_attempts SET aid=? WHERE token=? AND aid IS NULL",
                                     (aid, attempt)).rowcount:
                        raise ValueError("Analysis request expired")
                from .learning import freeze
                freeze(c,aid,result)
                self._record_identity(c,aid,result)
                if editor:
                    c.execute("INSERT INTO ci_editors VALUES (?,?)", (aid,editor))
                if result.get("gem"):
                    c.execute("INSERT INTO gem_snapshots VALUES (?,?,?,?,?) ON CONFLICT(analysis_id) DO UPDATE SET snapshot_json=excluded.snapshot_json,frozen=1,ts=excluded.ts WHERE gem_snapshots.frozen=0",
                              (aid, gem_model.FEATURE_VERSION, json.dumps(gem_model.snapshot(result["gem"], result)), 0, time.time()))
            pending.pop_all()
        return aid

    def _publish(self,c,aid,result,token):
        from .prediction_publication import record
        if token is None or not c.in_transaction:raise ValueError("Authorized publication transaction required")
        epoch,model=token
        version=model.get("version") if model else None
        key=record(c,aid,"binary",version,epoch,model,result)
        from .evidence_backend import required
        if required():
            from .derived_evidence import bind
            bind(c,key,aid,result,epoch)
        self.log_prediction(aid,result,version,conn=c)

    def get_public(self,aid):
        from .prediction_publication import public_result
        rec=self.get(aid)
        if rec:
            with self._conn() as c:
                rec["result"]=public_result(c,aid,rec["result"])
        return rec

    def log_prediction(self, aid: str, result: dict, model_version: str | None = None, *, conn=None) -> None:
        """Record what the system said at analysis time. Append-only: later reviews never rewrite it."""
        g = result.get("gem") or {}
        pred = ((g.get("reliability") or {}).get("model_prediction")) or {}
        mp = (g.get("most_likely") or {}).get("grade")
        if not result.get("analysis_confidence", {}).get("projection_supported", True):
            mp = None
            pred = {}
        thr = ((g.get("reliability") or {}).get("model") or {}).get("threshold")
        model_version = model_version or ((g.get("reliability") or {}).get("model") or {}).get("version")
        from .publication_gate import digest
        if conn is None or not conn.in_transaction:raise ValueError("Standalone prediction logging prohibited")
        publication=conn.execute("SELECT result_sha,version FROM prediction_publications WHERE analysis_id=? AND registry='binary' ORDER BY rowid DESC LIMIT 1",(aid,)).fetchone()
        if not publication or publication[0]!=digest(result) or publication[1]!=model_version:raise ValueError("Prediction audit requires matching publication")
        from contextlib import nullcontext
        with nullcontext(conn) as c:
            c.execute("""INSERT INTO prediction_log(analysis_id, ts, model_version, p_psa10, threshold, rules_verdict, conservative, optimistic, most_likely)
                         VALUES (?,?,?,?,?,?,?,?,?)""",
                      (aid, time.time(), model_version, pred.get("p_psa10"), thr, (g.get("psa10_eligibility") or {}).get("status"),
                       (g.get("grade_ceiling") or {}).get("conservative"), (g.get("grade_ceiling") or {}).get("optimistic"), mp))

    def _post_outcome(self, aid: str, rec: dict) -> bool:
        if rec.get("outcome") is not None:
            return True
        with self._conn() as c:
            return c.execute("SELECT 1 FROM submissions WHERE primary_analysis_id=? AND grade IS NOT NULL", (aid,)).fetchone() is not None \
                if self._has_table(c, "submissions") else False

    @staticmethod
    def _has_table(c, name: str) -> bool:
        return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None

    def _refresh(self, aid: str, result: dict, *, before, review, files=None):
        """Recompute assessment + Gem analysis. The frozen snapshot (if an outcome exists) is deliberately NOT touched."""
        from .publication_gate import capture, verify, publication_transaction
        model,token=capture(self)
        reassess(result, model=model, reliability=self.reliability())
        created = []
        try:
            with publication_transaction(self) as c:
                verify(c,self,token)
                change=c.execute("UPDATE analyses SET result_json=? WHERE id=? AND result_json=?", (json.dumps(result),aid,before))
                if change.rowcount != 1:
                    raise RuntimeError("Report changed. Reopen it before editing.")
                if files:
                    from .evidence_backend import required
                    if required():
                        from .derived_evidence import seal
                        for name,data in files.items():seal(c,aid,"crop/"+name,data)
                    else:
                        for name,data in files.items():
                            p=self.dir / "evidence" / aid / name
                            with p.open("xb") as out:
                                created.append(p)
                                out.write(data)
                self._log(aid,*review,conn=c)
                self._publish(c,aid,result,token)
                c.execute("UPDATE gem_snapshots SET snapshot_json=?, ts=? WHERE analysis_id=? AND frozen=0",
                          (json.dumps(gem_model.snapshot(result["gem"], result)), time.time(), aid))

        except BaseException:
            for p in created:p.unlink(missing_ok=True)
            raise

    def _write_result(self, aid: str, result: dict):
        raise ValueError("Direct result writes prohibited; use authorized refresh")

    def _log(self, aid, side, fid, action, reviewer, note, payload, *, conn):
        from contextlib import nullcontext
        if not conn.in_transaction:raise ValueError("Review transaction required")
        with nullcontext(conn) as c:
            c.execute("INSERT INTO review_log(analysis_id, side, finding_id, action, reviewer, note, payload, ts) "
                      "VALUES (?,?,?,?,?,?,?,?)", (aid, side, fid, action, reviewer, note, json.dumps(payload), time.time()))

    def audit_log(self, aid: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM review_log WHERE analysis_id=? ORDER BY id", (aid,)).fetchall()
        return [{**dict(r), "payload": json.loads(r["payload"] or "{}")} for r in rows]

    def evidence_bytes(self,aid,name):
        if not aid.isalnum() or not re.fullmatch(r"(front|back)_[A-Za-z0-9_]+\.png",name or ""):return None
        from .evidence_backend import required
        if required():
            from .derived_evidence import read
            with self._conn() as c:return read(c,aid,"crop/"+name)
        p=self.evidence_path(aid,name)
        return p.read_bytes() if p else None

    def image_bytes(self,aid,side):
        if not aid.isalnum() or side not in ("front","back"):return None
        from .evidence_backend import required
        if required():
            from .derived_evidence import read
            with self._conn() as c:return read(c,aid,"rect/"+side)
        p=self.image_path(aid,side)
        return p.read_bytes() if p else None

    def evidence_path(self, aid: str, name: str) -> Path | None:
        if not aid.isalnum() or not re.fullmatch(r"(front|back)_[A-Za-z0-9_]+\.png", name or ""):
            return None
        from .evidence_backend import required
        if required():raise ValueError("Production evidence paths prohibited")
        p = self.dir / "evidence" / aid / name
        return p if p.is_file() else None

    def original_path(self, aid: str, side: str, role: str) -> Path | None:
        if not aid.isalnum() or side not in ("front", "back") or not re.fullmatch(r"(primary|light\d+|macro\d+)", role):
            return None
        from .evidence_manifest import original_object
        with self._conn() as c:
            return original_object(c,self,aid,f"{side}_{role}.bin")

    def original_bytes(self,aid,side,role):
        if not aid.isalnum() or side not in ("front","back") or not re.fullmatch(r"(primary|light\d+|macro\d+)",role):return None
        from .evidence_manifest import original_bytes
        with self._conn() as c:return original_bytes(c,self,aid,f"{side}_{role}.bin")

    # ---------------- review workflow ----------------
    def _find(self, rec: dict, side: str, fid: str):
        s = rec["result"].get(side)
        if not s or not s.get("ok"):
            raise ValueError(f"no analyzed {side} side")
        for f in s["findings"]:
            if f["id"] == fid:
                return f
        raise ValueError(f"unknown finding {fid}")

    def review_finding(self, aid: str, side: str, fid: str, action: str, reviewer: str = "", note: str = "",
                       evidence_keys: list[str] | None = None, severity: str | None = None) -> dict:
        """confirm needs at least one evidence file key from the finding (traceability); reject needs a reason."""
        rec = self.get(aid)
        if rec is None:
            raise KeyError(aid)
        before = json.dumps(rec["result"])
        f = self._find(rec, side, fid)
        reviewer = (reviewer or "").strip()[:80] or "unnamed reviewer"
        if action == "confirm":
            keys = evidence_keys or []
            have = f.get("evidence", {}).get("files", {})
            if not keys or any(k not in have for k in keys):
                raise ValueError("Confirming requires citing at least one of this finding's evidence crops.")
            if severity:
                if severity not in ("minor", "moderate", "info"):
                    raise ValueError("severity must be minor, moderate or info")
                f["severity"] = severity
            f["status"] = "confirmed"
            f["review"] = {"action": "confirm", "reviewer": reviewer, "note": note[:1000], "evidence_keys": keys, "time": time.time()}
        elif action == "reject":
            if not note.strip():
                raise ValueError("Rejecting requires a short reason.")
            f["status"] = "rejected"
            f["review"] = {"action": "reject", "reviewer": reviewer, "note": note[:1000], "evidence_keys": evidence_keys or [], "time": time.time()}
        elif action == "reset":
            f["status"] = "candidate"
            f["review"] = None
        else:
            raise ValueError("action must be confirm, reject or reset")
        self._refresh(aid, rec["result"], before=before, review=(side, fid, action, reviewer, note, {"evidence_keys": evidence_keys, "severity": severity,
                                                           "post_outcome": self._post_outcome(aid, rec)}))
        return rec["result"]

    def add_manual_finding(self, aid: str, side: str, box: list[int], target: str, severity: str, note: str,
                           reviewer: str = "") -> dict:
        """A person marks a region the detectors missed. Evidence crops are cut from the stored original photo."""
        rec = self.get(aid)
        if rec is None:
            raise KeyError(aid)
        before = json.dumps(rec["result"])
        s = rec["result"].get(side)
        if not s or not s.get("ok"):
            raise ValueError(f"no analyzed {side} side")
        if severity not in ("minor", "moderate", "info"):
            raise ValueError("severity must be minor, moderate or info")
        if not note.strip():
            raise ValueError("Describe what you see.")
        w, h = s["detection"]["canvas"]
        x, y, bw, bh = [int(round(v)) for v in box]
        x, y = max(0, x), max(0, y)
        bw, bh = min(bw, w - x), min(bh, h - y)
        if bw < 4 or bh < 4:
            raise ValueError("The box is too small or outside the card.")
        valid_t = {"corner_tl", "corner_tr", "corner_br", "corner_bl", "edge_top", "edge_right", "edge_bottom",
                   "edge_left", "artwork", "ring_border", "other"}
        if target not in valid_t:
            raise ValueError("unknown target")
        rect_bytes = self.image_bytes(aid,side)
        rect = cv2.imdecode(np.frombuffer(rect_bytes,np.uint8),cv2.IMREAD_COLOR) if rect_bytes else None
        op = self.original_bytes(aid, side, "primary")
        orig = decode_image(op) if op else None
        if rect is None or orig is None:
            raise ValueError("Stored photos are not available for this analysis.")
        reviewer = (reviewer or "").strip()[:80] or "unnamed reviewer"
        n = 1 + sum(1 for f in s["findings"] if f["category"] == "manual")
        from .findings import new_finding
        f = new_finding(side, "manual", target, [x, y, bw, bh], {"strength": 0.0}, severity, "manual_observation",
                        ["Entered by a person; the evidence crops show the marked region of the stored photo."],
                        "manual.person", note.strip()[:300])
        f["id"] = f"{side[0]}m{n:02d}"
        M = np.array(s["detection"]["transform_original_to_canvas"], np.float64)
        files = write_evidence([f], side, rect, orig, M, s["detection"]["source_scale"], [], None, [],
                               [{"role": "primary", "sha256": s["detection"]["source_sha256"]}])
        f["status"] = "confirmed"
        f["review"] = {"action": "manual_entry", "reviewer": reviewer, "note": note[:1000],
                       "evidence_keys": ["primary_original", "primary_canvas"], "time": time.time()}
        s["findings"].append(f)
        self._refresh(aid, rec["result"], before=before, files=files, review=(side, f["id"], "manual_entry", reviewer, note, {"box": [x, y, bw, bh], "target": target,
                                                                      "post_outcome": self._post_outcome(aid, rec)}))
        return rec["result"]

    def get(self, aid: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM analyses WHERE id=?", (aid,)).fetchone()
            if not row:
                return None
            out = c.execute("""SELECT o.psa_grade, o.note, m.qualifier, m.pre_submission_photos, m.submitted_on, m.service, m.excluded
                               FROM outcomes o LEFT JOIN outcome_meta m ON m.analysis_id=o.analysis_id WHERE o.analysis_id=?""", (aid,)).fetchone()
        return {"id": row["id"], "created": row["created"], "label": row["label"],
                "result": json.loads(row["result_json"]),
                "outcome": dict(out) if out else None}

    def image_path(self, aid: str, side: str) -> Path | None:
        if side not in ("front", "back") or not aid.isalnum():
            return None
        from .evidence_backend import required
        if required():raise ValueError("Production evidence paths prohibited")
        p = self.dir / "images" / f"{aid}_{side}.png"
        return p if p.exists() else None

    def history(self, limit: int = 200, *, editor=None) -> list[dict]:
        with self._conn() as c:
            scope = "JOIN ci_editors e ON e.analysis_id=a.id AND e.capability_digest=?" if editor else ""
            args = (editor, limit) if editor else (limit,)
            rows = c.execute(f"""SELECT a.id, a.created, a.label, a.result_json, o.psa_grade
                                FROM analyses a LEFT JOIN outcomes o ON o.analysis_id=a.id
                                {scope} ORDER BY a.created DESC LIMIT ?""", args).fetchall()
        out = []
        from .prediction_publication import public_result
        for r in rows:
            with self._conn() as c:
                full = public_result(c,r["id"],json.loads(r["result_json"]))
            a = full.get("assessment") or {}
            out.append({"id": r["id"], "created": r["created"], "label": r["label"],
                        "gem_verdict": (full.get("gem") or {}).get("psa10_eligibility", {}).get("status"),
                        "status": a.get("prediction_status","withheld"), "conservative": a.get("conservative_ceiling"),
                        "optimistic": a.get("optimistic_ceiling"), "psa10": (a.get("psa10_eligibility") or {}).get("status"),
                        "actual_psa_grade": r["psa_grade"]})
        return out

    def set_outcome(self, aid: str, grade: int, note: str = "", *, qualifier: str | None = None,
                    pre_submission_photos: bool = False, submitted_on: str | None = None, service: str | None = None,
                    cert: str | None = None, excluded: bool = False, exclude_reason: str = "") -> bool:
        """Record the real PSA result and FREEZE the features the engine saw at this moment."""
        rec = self.get(aid)
        if rec is None:
            return False
        res = rec["result"]
        snap = gem_model.snapshot(res["gem"], res) if res.get("gem") else None
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")
            if self._has_table(c,"card_images") and c.execute("SELECT 1 FROM card_images WHERE analysis_id=?",(aid,)).fetchone():
                raise ValueError("Use verified dataset outcome workflow for linked scientific evidence")
            c.execute("INSERT OR REPLACE INTO outcomes VALUES (?,?,?,?)", (aid, int(grade), note, time.time()))
            c.execute("INSERT OR REPLACE INTO outcome_meta VALUES (?,?,?,?,?,?,?,?)",
                      (aid, (qualifier or "")[:8], int(bool(pre_submission_photos)), (submitted_on or "")[:20], (service or "")[:40],
                       (cert or "")[:20], int(bool(excluded)), exclude_reason[:200]))
            if snap:
                c.execute("INSERT OR REPLACE INTO gem_snapshots VALUES (?,?,?,?,?)",
                          (aid, gem_model.FEATURE_VERSION, json.dumps(snap), 1, time.time()))
        return True

    def training_rows(self) -> tuple[list[dict], int, dict]:
        """Eligible rows (frozen features, pre-submission photos, not excluded, current feature version)."""
        if self.registry_only:
            return [], 0, {"User reports are excluded. Use the verified registry.": 0}
        rows, total, why = [], 0, {}
        with self._conn() as c:
            data = c.execute("""SELECT o.analysis_id, o.psa_grade, o.recorded, m.pre_submission_photos AS pre, m.excluded, m.exclude_reason,
                                       m.qualifier, s.snapshot_json, s.frozen, s.feature_version
                                FROM outcomes o LEFT JOIN outcome_meta m ON m.analysis_id=o.analysis_id
                                LEFT JOIN gem_snapshots s ON s.analysis_id=o.analysis_id""").fetchall()
        for r in data:
            total += 1
            reason = None
            if r["snapshot_json"] is None or not r["frozen"]:
                reason = "no frozen feature snapshot"
            elif r["feature_version"] != gem_model.FEATURE_VERSION:
                reason = "older feature version"
            elif not r["pre"]:
                reason = "photos not confirmed as taken before submission"
            elif r["excluded"]:
                reason = "excluded by user: " + (r["exclude_reason"] or "no reason given")
            if reason:
                why[reason] = why.get(reason, 0) + 1
                continue
            snap = json.loads(r["snapshot_json"])
            rows.append({"analysis_id": r["analysis_id"], "psa_grade": r["psa_grade"], "qualifier": r["qualifier"] or "",
                         "snapshot": snap, "features": snap["features"]})
        return rows, total, why

    # ---------------- model + reliability ----------------
    def _model_file(self) -> Path:
        return self.dir / "models" / "gem_model.json"

    def load_model(self) -> dict | None:
        from .binary_activation import active, verified
        try:
            with self._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                from .provenance_scan import scan
                scan(c,self)
                version=active(c)
                if not version:return None
                try:
                    row=c.execute("SELECT status FROM model_versions WHERE version=?",(version,)).fetchone()
                    if not row or row[0]!="champion":raise ValueError("Invalid activation")
                    return verified(c,version)
                except (ValueError,TypeError,KeyError):
                    from .model_revocation import revoke
                    revoke(c,"binary",version,"Active artifact or evidence invalidated")
                    return None
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            return None

    def train_model(self) -> dict:
        rows, total, why = self.training_rows()
        if self.registry_only:
            return {"trained":False, "reason":"Use the verified dataset registry."}
        model = gem_model.train_model(rows)
        if model.get("trained"):
            stamp = time.strftime("%Y%m%d%H%M%S")
            (self.dir / "models" / f"gem_model_{stamp}.json").write_text(json.dumps(model))
            self._model_file().write_text(json.dumps(model))
        return {**model, "n_outcomes_total": total, "excluded_reasons": why}

    def reliability(self) -> dict:
        rows, total, why = self.training_rows()
        return gem_model.reliability_report(rows, self.load_model(), total, why)

    def training_csv(self) -> str:
        rows, _, _ = self.training_rows()
        names = gem_model.FEATURE_NAMES
        lines = [",".join(["analysis_id", "psa_grade", "qualifier", "verdict"] + names)]
        for r in rows:
            vals = ["" if r["features"].get(n) is None else repr(float(r["features"][n])) for n in names]
            lines.append(",".join([r["analysis_id"], str(r["psa_grade"]), r["qualifier"], r["snapshot"]["verdict"]] + vals))
        return "\n".join(lines) + "\n"

    def comparison(self) -> dict:
        records = []
        with self._conn() as c:
            rows = c.execute("""SELECT a.result_json, o.psa_grade FROM analyses a
                                JOIN outcomes o ON o.analysis_id=a.id""").fetchall()
        for r in rows:
            a = json.loads(r["result_json"])["assessment"]
            records.append({"actual": r["psa_grade"], "status": a["prediction_status"],
                            "conservative": a.get("conservative_ceiling"), "optimistic": a.get("optimistic_ceiling"),
                            "p10_status": a["psa10_eligibility"]["status"]})
        return compute_metrics(records)
