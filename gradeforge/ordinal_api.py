"""Admin-only ordinal lifecycle API; no raw feature or model artifact exposure."""
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, StrictBool
from .ordinal_registry import OrdinalRegistry
from .ordinal_model import MIN_CLASS, MIN_TRAIN, MIN_EVAL

class Confirmation(BaseModel):
    confirm: StrictBool = False

def register(app, ds, acct):
    reg=OrdinalRegistry(ds)
    def admin(request: Request):
        user=acct.from_request(request) if acct else None
        if not user:
            raise HTTPException(401,"Administrator authentication required")
        if not user["is_admin"]:
            raise HTTPException(403,"Administrator access required")
        if request.method=="POST":
            origin=request.headers.get("origin")
            if not origin or origin.split("://",1)[-1]!=request.headers.get("host"):
                raise HTTPException(403,"Same-origin request required")
    def call(fn,*args):
        try:
            return fn(*args)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
    prefix="/api/admin/ordinal"
    guard=[Depends(admin)]
    @app.get(prefix+"/summary",dependencies=guard)
    def summary():
        rows=ds.rows()
        partitions={}
        for part,minimum in (("train",MIN_TRAIN),("val",MIN_EVAL),("test",MIN_EVAL)):
            counts={str(g):sum(r["partition"]==part and r["psa_grade"]==g for r in rows) for g in range(1,11)}
            partitions[part]=dict(counts=counts,total=sum(counts.values()),minimum=minimum,
                ready=sum(counts.values())>=minimum and min(counts.values())>=MIN_CLASS)
        with reg.store._conn() as c:
            versions=[dict(r) for r in c.execute("SELECT id,snapshot,status,evaluation FROM ordinal_versions ORDER BY rowid DESC")]
            snapshots=[r[0] for r in c.execute("SELECT id FROM ordinal_snapshots ORDER BY rowid DESC")]
        import json
        for v in versions:
            v["evaluation"]=json.loads(v["evaluation"]) if v["evaluation"] else None
        return dict(partitions=partitions,versions=versions,snapshots=snapshots,
                    production_authorized=reg.load_champion() is not None)
    @app.post(prefix+"/snapshots",dependencies=guard)
    def snapshot():
        return dict(snapshot=call(reg.snapshot))
    @app.post(prefix+"/snapshots/{sid}/train",dependencies=guard)
    def train(sid:str):
        return dict(version=call(reg.train,sid))
    @app.post(prefix+"/models/{version}/test",dependencies=guard)
    def test(version:str,body:Confirmation):
        return call(reg.evaluate,version,body.confirm)
    @app.post(prefix+"/models/{version}/promote",dependencies=guard)
    def promote(version:str,body:Confirmation):
        if not body.confirm: raise HTTPException(422,"Explicit confirmation required")
        return dict(version=call(reg.promote,version))
    @app.post(prefix+"/rollback",dependencies=guard)
    def rollback(body:Confirmation):
        if not body.confirm: raise HTTPException(422,"Explicit confirmation required")
        return dict(version=call(reg.rollback))
