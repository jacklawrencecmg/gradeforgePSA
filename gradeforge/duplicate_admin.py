import hashlib
import json
import sqlite3
import cv2
import numpy as np
from fastapi import Request, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from . import duplicate_review as review, defect_provenance as provenance

class Decision(BaseModel):
    decision: str
    reason: str

def register(app,store,acct):
    def admin(request:Request):
        user=acct.from_request(request) if acct else None
        if not user:raise HTTPException(401,"Authentication required")
        if not user["is_admin"]:raise HTTPException(403,"Administrator required")
        if request.method=="POST" and request.headers.get("origin")!=str(request.base_url).rstrip("/"):
            raise HTTPException(403,"Same origin required")
        return user
    def case(c,key):
        review.initialize(c)
        row=c.execute("SELECT * FROM duplicate_cases WHERE id=?",(key,)).fetchone()
        if not row:raise HTTPException(404,"Unknown case")
        d=dict(row)
        expected=hashlib.sha256(json.dumps([d["card_a"],d["card_b"],d["actor"],d["evidence"]]).encode()).hexdigest()
        if expected!=key:raise HTTPException(409,"Case integrity failure")
        d["evidence"]=json.loads(d["evidence"])
        return d
    def sources(d):
        e=d["evidence"]
        return e.get("reference_analysis",e.get("other_analysis")),e.get("moving_analysis",e.get("analysis_id")),e.get("side")
    def image(aid,side,expected=None):
        path=store.image_path(aid,side) if isinstance(aid,str) else None
        if path is None:raise HTTPException(404,"Image unavailable")
        data=path.read_bytes()
        sha=hashlib.sha256(data).hexdigest()
        if expected and expected!=sha:raise HTTPException(409,"Source image changed")
        return data,sha
    prefix="/api/admin/duplicates"
    @app.get(prefix)
    def queue(offset:int=0,user=Depends(admin)):
        with store._conn() as c:
            review.initialize(c)
            rows=c.execute("""SELECT d.id,d.card_a,d.card_b,r.decision FROM duplicate_cases d LEFT JOIN duplicate_reviews r ON r.case_id=d.id ORDER BY (r.decision IS NOT NULL),d.rowid DESC LIMIT 100 OFFSET ?""",(max(0,offset),)).fetchall()
            return {"cases":[dict(r) for r in rows]}
    @app.get(prefix+"/{key}")
    def detail(key:str,user=Depends(admin)):
        with store._conn() as c:
            d=case(c,key)
            r=c.execute("SELECT * FROM duplicate_reviews WHERE case_id=?",(key,)).fetchone()
            d["review"]=dict(r) if r else None
            d["quarantine"]={uid:review.quarantined(c,uid) for uid in (d["card_a"],d["card_b"])}
            provenance.initialize(c)
            a,b,side=sources(d)
            d["images"]=[]
            for aid in (a,b):
                try:data,sha=image(aid,side,d["evidence"].get("source_hashes",{}).get(aid))
                except HTTPException:continue
                observations=[]
                for row in c.execute("SELECT id FROM defect_observations"):
                    p=provenance.read(c,row[0])
                    if (p["analysis"],p["side"],p["image_sha"])==(aid,side,sha):
                        observations.append(dict(p,id=row[0]))
                d["images"].append(dict(analysis=aid,side=side,sha=sha,observations=observations))
            d["reviewer"]=user["id"]
            return d
    @app.get(prefix+"/{key}/image/{role}")
    def photo(key:str,role:str,user=Depends(admin)):
        with store._conn() as c:d=case(c,key)
        a,b,side=sources(d); e=d["evidence"]; hashes=e.get("source_hashes",{})
        if role not in ("reference","moving","registered"):raise HTTPException(404,"Unknown image role")
        aid=a if role=="reference" else b
        data,_=image(aid,side,hashes.get(aid))
        if role=="registered":
            if e.get("registered") is not True or not hashes.get(a) or not hashes.get(b):raise HTTPException(409,"Verified registration unavailable")
            ref,_=image(a,side,hashes[a])
            x=cv2.imdecode(np.frombuffer(ref,np.uint8),1);y=cv2.imdecode(np.frombuffer(data,np.uint8),1)
            H=np.asarray(e["registration"]["transform"],dtype=float)
            if x is None or y is None or H.shape!=(3,3) or not np.isfinite(H).all():raise HTTPException(409,"Invalid registration evidence")
            ok,out=cv2.imencode(".png",cv2.warpPerspective(y,H,(x.shape[1],x.shape[0])))
            if not ok:raise HTTPException(409,"Image encoding failed")
            data=out.tobytes()
        return Response(data,media_type="image/png",headers={"Cache-Control":"no-store"})
    @app.post(prefix+"/{key}/review")
    def decide(key:str,body:Decision,user=Depends(admin)):
        try:
            with store._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                d=case(c,key)
                if body.decision=="distinct":
                    a,b,side=sources(d)
                    for aid in (a,b):image(aid,side,d["evidence"].get("source_hashes",{}).get(aid))
                review.review(c,key,user["id"],body.decision,body.reason)
            return {"recorded":True}
        except (ValueError,sqlite3.IntegrityError) as exc:raise HTTPException(422,str(exc)) from exc

    @app.post(prefix+"/{key}/reconcile")
    def reconcile_case(key:str,body:Decision,user=Depends(admin)):
        from .identity_reconciliation import reconcile
        try:
            with store._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                d=case(c,key)
                if body.decision not in (d["card_a"],d["card_b"]):raise ValueError("Select canonical card")
                other=d["card_b"] if body.decision==d["card_a"] else d["card_a"]
                uid=reconcile(c,body.decision,other,user["id"],body.reason)
            return {"canonical":uid,"alias":other,"quarantine_retained":True}
        except (ValueError,sqlite3.IntegrityError) as exc:raise HTTPException(422,str(exc)) from exc
