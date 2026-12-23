from fastapi import Request, HTTPException
from pydantic import BaseModel
from . import defect_provenance as provenance

class Observation(BaseModel):
    kind: str
    point: list[float]
    image_sha: str
    corroborates: str | None = None

def register(app,store,acct):
    @app.post("/api/admin/defects/{aid}/{side}")
    def observe(aid:str,side:str,body:Observation,request:Request):
        user=acct.from_request(request) if acct else None
        if not user:raise HTTPException(401,"Authentication required")
        if not user["is_admin"]:raise HTTPException(403,"Administrator required")
        if request.headers.get("origin")!=str(request.base_url).rstrip("/"):
            raise HTTPException(403,"Same origin required")
        try:
            with store._conn() as c:
                c.execute("BEGIN IMMEDIATE")
                provenance.initialize(c)
                key=provenance.observe(c,store,aid,side,body.kind,body.point,user["id"],body.image_sha,body.corroborates)
            return {"evidence_id":key}
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
