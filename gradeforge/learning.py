"""Opt-in numeric PSA outcome review, separate from private reports and training."""
from collections import Counter
from datetime import date
import hashlib
import json
import secrets
import statistics
import time
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, StrictBool

from . import __version__
from .precision import VERSION, registry
from .cv.view_analysis import CHECKS
from .evaluation import grade_accuracy

LEVELS=("user_reported","documentation_supported","certification_verified","card_match_verified","manually_reviewed")


def migrate(store):
    with store._conn() as db:
        db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS precision_predictions(
          aid TEXT PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE, ts REAL NOT NULL,
          snapshot TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS precision_feedback(
          aid TEXT PRIMARY KEY REFERENCES precision_predictions(aid) ON DELETE CASCADE,
          revision TEXT NOT NULL UNIQUE, grade REAL NOT NULL CHECK(grade>=1 AND grade<=10),
          cert_digest TEXT, graded_on TEXT, consent INTEGER NOT NULL CHECK(consent IN (0,1)),
          stage INTEGER NOT NULL CHECK(stage BETWEEN 0 AND 4), recorded REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS precision_queue ON precision_feedback(consent,stage,recorded);
        CREATE TABLE IF NOT EXISTS precision_events(
          revision TEXT, action TEXT NOT NULL, actor TEXT NOT NULL, ts REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS precision_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        COMMIT;
        """)
        db.execute("INSERT OR IGNORE INTO precision_meta VALUES ('salt',?)",(secrets.token_hex(32),))


def freeze(db,aid,result):
    if not result.get("precision"):
        return
    identity=result.get("identification") or {}
    card=identity.get("identity") or {}
    gem=result.get("gem") or {}
    confidence=result["analysis_confidence"]
    # No copies of images, OCR text, account details or user-entered labels.
    snapshot=dict(engine=__version__,version=VERSION,catalog=identity.get("catalog_version"),
        identity=card.get("variant_id"),profiles=result.get("inspection_profile",{}).get("profiles",[]),
        standards=result.get("standards_version"),model=result["assessment"].get("model_version"),
        predicted=(gem.get("most_likely") or {}).get("grade") if confidence.get("projection_supported", True) else None,
        ceiling=gem.get("grade_ceiling"),
        seconds=result.get("processing",{}).get("total_pipeline_seconds"),
        measurements=result["precision"].get("measured"),
        evidence=confidence.get("score"),ambiguous=identity.get("requires_confirmation",True),
        photos=sorted({row["sha256"] for row in result["photo_analysis"]["photos"]}))
    db.execute("INSERT INTO precision_predictions VALUES (?,?,?)",(aid,time.time(),json.dumps(snapshot)))


class Feedback(BaseModel):
    grade: float = Field(ge=1,le=10,allow_inf_nan=False,strict=True)
    certificate: str = Field(default="",pattern=r"^(?:[0-9]{5,16})?$")
    graded_on: date | None = None
    consent: StrictBool
    revision: str | None = Field(default=None,max_length=32)


class Review(BaseModel):
    revision: str = Field(pattern="^[a-f0-9]{32}$")
    stage: Literal["documentation_supported","certification_verified","card_match_verified","manually_reviewed"]
    evidence_checked: StrictBool


def feedback(store,aid,body=None,withdraw=False):
    with store._conn() as db:
        db.execute("BEGIN IMMEDIATE" if body or withdraw else "BEGIN")
        row=db.execute("SELECT * FROM precision_feedback WHERE aid=?",(aid,)).fetchone()
        if withdraw:
            if row:
                db.execute("DELETE FROM precision_feedback WHERE aid=?",(aid,))
                db.execute("INSERT INTO precision_events VALUES (?,'withdrawn','owner',?)",(row["revision"],time.time()))
            return {"recorded":False}
        if body:
            if (row["revision"] if row else None)!=body.revision:
                raise HTTPException(409,"Reload the current outcome before editing.")
            snap=db.execute("SELECT ts FROM precision_predictions WHERE aid=?",(aid,)).fetchone()
            if not snap:
                raise HTTPException(409,"This report has no locked prediction.")
            if body.grade*2%1 or body.grade==9.5:
                raise HTTPException(422,"Enter a supported numerical PSA grade.")
            if body.graded_on and not date.fromtimestamp(snap["ts"])<=body.graded_on<=date.today():
                raise HTTPException(422,"Check the grading date against the original analysis date.")
            salt=db.execute("SELECT value FROM precision_meta WHERE key='salt'").fetchone()[0]
            digest=hashlib.sha256((salt+body.certificate).encode()).hexdigest() if body.certificate else None
            revision=secrets.token_hex(16)
            db.execute("INSERT OR REPLACE INTO precision_feedback VALUES (?,?,?,?,?,?,0,?)",
                (aid,revision,body.grade,digest,body.graded_on,int(body.consent),time.time()))
            db.execute("INSERT INTO precision_events VALUES (?,'user_reported','owner',?)",(revision,time.time()))
            row=db.execute("SELECT * FROM precision_feedback WHERE aid=?",(aid,)).fetchone()
        if not row:
            return {"recorded":False}
        return dict(recorded=True,grade=row["grade"],graded_on=row["graded_on"],consent=bool(row["consent"]),
                    revision=row["revision"],verification=LEVELS[row["stage"]],training=False)


def candidates(db):
    # Quarantine every side of a collision, including repeated physical submissions.
    records=[]
    counts=Counter()
    for row in db.execute("""SELECT f.*,p.snapshot FROM precision_feedback f JOIN precision_predictions p
                           ON f.aid=p.aid WHERE consent=1 ORDER BY recorded"""):
        frozen=json.loads(row["snapshot"])
        keys=set(frozen["photos"])
        if row["cert_digest"]:
            keys.add(row["cert_digest"])
        counts.update(keys)
        records.append((row,frozen,keys))
    for row,frozen,keys in records:
        if frozen["photos"] and all(counts[k]==1 for k in keys):
            yield row,frozen


def dashboard(store):
    with store._conn() as db:
        db.execute("BEGIN")
        total=db.execute("SELECT COUNT(*) FROM precision_feedback WHERE consent=1").fetchone()[0]
        rows=list(candidates(db))
        recent=[json.loads(r[0]) for r in db.execute("SELECT snapshot FROM precision_predictions ORDER BY rowid DESC LIMIT 100")]
        submitted=db.execute("SELECT COUNT(*) FROM precision_predictions").fetchone()[0]
    known=Counter(tuple(f["profiles"]) for _,f in rows)
    queue=[]
    actual,predicted=[],[]
    for row,f in rows:
        if row["stage"]==4:
            if isinstance(f["predicted"],(float,int)):
                actual.append(row["grade"])
                predicted.append(f["predicted"])
            continue
        queue.append(dict(revision=row["revision"],stage=LEVELS[row["stage"]],
                           profile_frequency=known[tuple(f["profiles"])],ambiguous=f["ambiguous"],
                           evidence_band=int((f["evidence"] or 0)//20)*20))
    queue.sort(key=lambda x:(x["profile_frequency"],not x["ambiguous"],x["evidence_band"]))
    def median(key):
        values=[r[key] for r in recent if r.get(key) is not None]
        return round(statistics.median(values),2) if len(values)>=20 else None
    return dict(engine=__version__,schema=VERSION,catalog=store.intelligence.catalog.version,
                model=(store.load_model() or {}).get("version"),median_seconds=median("seconds"),
                median_evidence=median("evidence"),median_diagnostics=median("measurements"),locked=submitted,consented=total,quarantined=total-len(rows),
                stages=Counter(LEVELS[r["stage"]] for r,_ in rows),review_queue=queue[:50],
                paired=len(actual),descriptive_accuracy=grade_accuracy(actual,predicted) if len(actual)>=20 else None,
                note="Opt-in outcomes only. Descriptive, not independent test accuracy. No automatic training.")


def mount(app,store,accounts):
    @app.get("/api/precision/v2/registry")
    def definitions():
        return dict(version=VERSION,photo_checks=CHECKS,diagnostics=list(registry()))

    @app.get("/api/history/{aid}/psa-feedback")
    def read(aid:str):
        return feedback(store,aid)

    @app.post("/api/history/{aid}/psa-feedback")
    def report(aid:str,body:Feedback):
        return feedback(store,aid,body)

    @app.post("/api/history/{aid}/psa-feedback/withdraw")
    def remove(aid:str):
        return feedback(store,aid,withdraw=True)

    def admin(request):
        user=accounts.from_request(request) if accounts else None
        if not user or not user["is_admin"]:
            raise HTTPException(403,"Administrator access required.")
        return str(user["id"])

    @app.get("/api/admin/precision")
    def stats(request:Request):
        admin(request)
        return dashboard(store)

    @app.post("/api/admin/precision/review")
    def review(request:Request,body:Review):
        actor=admin(request)
        stage=LEVELS.index(body.stage)
        with store._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            current=next((r for r,_ in candidates(db) if r["revision"]==body.revision),None)
            if not current or not body.evidence_checked or current["stage"]+1!=stage:
                raise HTTPException(409,"Review requires explicit evidence and the next verification step.")
            if stage>=2 and not current["cert_digest"]:
                raise HTTPException(409,"Certificate evidence required.")
            db.execute("UPDATE precision_feedback SET stage=? WHERE revision=?",(stage,body.revision))
            db.execute("INSERT INTO precision_events VALUES (?,?,?,?)",(body.revision,body.stage,actor,time.time()))
        return {"stage":body.stage,"training":False}
