"""History routes inherit the application's existing access checks and Fly affinity."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..standards import valid_recorded_grade
from .market import listings, GRADERS
from .service import PROVIDERS
from .sales import summary
from .search import ChecklistSearch

COOKIE = "ggiq_report_editor"


def editor(request: Request, response: Response):
    token=request.cookies.get(COOKIE,"")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
        token=secrets.token_urlsafe(32)
        response.set_cookie(COOKIE,token,httponly=True,samesite="lax",max_age=365*86400,
                            secure=request.url.scheme=="https" or request.headers.get("x-forwarded-proto")=="https")
    return hashlib.sha256(token.encode()).hexdigest()


class Correction(BaseModel):
    revision: int = Field(ge=1)
    variant_id: str | None = Field(default=None,max_length=120)
    fields: dict = Field(default_factory=dict,max_length=40)


class Search(BaseModel):
    text: str = Field(max_length=450,min_length=1)


class CatalogQuery(BaseModel):
    text: str = Field(default="", max_length=120)
    variant: str = Field(default="", max_length=80)
    offset: int = Field(default=0, ge=0, le=1000000)


def by_label(service, q, company="raw", grade=None):
    rec=service.lookup(q)
    # A manual search must contain unambiguous card-level identifiers.
    if not rec["identity"] or set(rec["unresolved"])-{"photo identifiers","release-level parallel"}:
        return listings(None)
    return listings(rec["identity"],company,grade)


def mount(app, store, accounts):
    service=store.intelligence

    checklist = ChecklistSearch(service.catalog)

    @app.post("/api/card/catalog/search")
    def browse(body: CatalogQuery):
        return checklist.search(body.text, body.variant, body.offset)

    @app.get("/api/card/catalog")
    def catalog():
        return {"version":service.catalog.version,"counts":service.catalog.counts,"providers":PROVIDERS}

    @app.post("/api/card/search")
    def search(body: Search):
        return service.lookup(body.text)

    @app.post("/api/history/{aid}/identity")
    def correct(aid: str, body: Correction, request: Request):
        if not accounts:
            with store._conn() as c:
                row=c.execute("SELECT capability_digest FROM ci_editors WHERE analysis_id=?",(aid,)).fetchone()
            token=request.cookies.get(COOKIE,"")
            if not row or not hmac.compare_digest(row[0],hashlib.sha256(token.encode()).hexdigest()):
                raise HTTPException(403,"Use the browser that created this analysis to edit its identity.")
        try:
            return store.correct_identity(aid,body.revision,body.variant_id,body.fields)
        except LookupError as exc:
            raise HTTPException(404,"Unknown analysis or missing identification") from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(409,"The report changed. Open the latest version and try again.") from exc

    @app.get("/api/history/{aid}/market")
    def market(aid: str, company: str="raw", grade: float | None=None, revision: int | None=None):
        if company != "raw" and (company not in GRADERS or not valid_recorded_grade(company, grade)):
            raise HTTPException(422,"Choose a grading company and a valid grade")
        rec=store.get(aid)
        if not rec:
            raise HTTPException(404,"Unknown analysis")
        item=rec["result"].get("identification")
        if not item or item["requires_confirmation"]:
            return listings(None)
        if revision is not None and revision!=item["revision"]:
            raise HTTPException(409,"Reopen this report after the identity change.")
        out=listings(item["identity"],company,grade)
        out["completed_sales"] = summary(store.dir/"licensed_sales.sqlite3",item["identity"],company,grade)
        out["revision"]=item["revision"]
        with store._conn() as c:
            latest=c.execute("SELECT max(revision) FROM ci_identifications WHERE analysis_id=?",(aid,)).fetchone()[0]
            if latest!=item["revision"]:
                raise HTTPException(409,"Reopen this report after the identity change.")
            if out["status"]=="evaluated":
                # Only aggregate execution evidence is retained. No stored marketplace listing content.
                c.execute("INSERT INTO ci_market_observations VALUES (NULL,?,?,?,?,?,?,?,?)",
                          (aid,latest,"ebay_browse",time.time(),out["kind"],out["accepted"],out["rejected"],out["latency_ms"]))
        return out

    @app.get("/api/card/asking-prices")
    def asking_prices(q: str):
        return by_label(service,q[:450])

    @app.get("/api/valuation/{aid}")
    def valuation(aid: str):
        # Historical clients use this route. Keep all sale fields explicitly unavailable.
        return {**market(aid),"low_estimate":None,"high_estimate":None,"mid_estimate":None,"recent_sales_count":None}

    @app.post("/api/valuation")
    def lookup(card_name: str, set_name: str="", card_number: str="", grade: int | None=None, finish: str="standard"):
        q=" ".join([card_name,set_name,"#"+card_number.lstrip("#") if card_number else "",finish])
        return {**by_label(service,q[:450],"PSA" if grade else "raw",grade),
                "low_estimate":None,"high_estimate":None,"mid_estimate":None,"recent_sales_count":None}
