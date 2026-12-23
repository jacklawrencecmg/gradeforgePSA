"""Human corroboration bound to server-owned rectified image bytes."""
import hashlib
import json
import math
import cv2
import numpy as np

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS defect_observations(id TEXT PRIMARY KEY,payload TEXT NOT NULL)")
    for op in ("UPDATE","DELETE"):
        c.execute(f"CREATE TRIGGER IF NOT EXISTS defect_observations_{op.lower()} BEFORE {op} ON defect_observations BEGIN SELECT RAISE(ABORT,'immutable defect evidence'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS defect_observations_replace BEFORE INSERT ON defect_observations WHEN EXISTS(SELECT 1 FROM defect_observations WHERE id=NEW.id) BEGIN SELECT RAISE(ABORT,'immutable defect evidence'); END")

def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False,separators=(",",":"))

def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()

def observe(c,store,aid,side,kind,point,reviewer,expected_hash,corroborates=None):
    if not reviewer or side not in ("front","back") or kind not in ("scratch","dent","stain","edge_damage","corner_damage"):
        raise ValueError("Invalid observation")
    path=store.image_path(aid,side)
    if path is None:raise ValueError("Missing rectified image")
    data=path.read_bytes()
    sha=hashlib.sha256(data).hexdigest()
    if sha!=expected_hash:raise ValueError("Image changed")
    im=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    if im is None:raise ValueError("Invalid rectified image")
    h,w=im.shape[:2]
    if len(point)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in point) or not (0<=point[0]<w and 0<=point[1]<h):
        raise ValueError("Invalid rectified coordinates")
    payload=dict(analysis=aid,side=side,kind=kind,point=list(point),reviewer=reviewer,image_sha=sha,dimensions=[w,h],coordinate_system="stored_rectified_pixels_v1",corroborates=corroborates)
    if corroborates:
        prior=read(c,corroborates)
        if prior["corroborates"] is not None or prior["reviewer"]==reviewer or any(prior[k]!=payload[k] for k in ("analysis","side","kind","image_sha","dimensions","coordinate_system")) or math.dist(prior["point"],point)>3:
            raise ValueError("Independent matching observation required")
    key=digest(payload)
    c.execute("INSERT INTO defect_observations VALUES (?,?)",(key,encode(payload)))
    return key

def read(c,key):
    row=c.execute("SELECT payload FROM defect_observations WHERE id=?",(key,)).fetchone()
    if not row:raise ValueError("Unknown observation")
    p=json.loads(row[0])
    if digest(p)!=key:raise ValueError("Observation integrity failure")
    return p

def verified(c,aid,side,sha,dimensions):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='defect_observations'").fetchone():return []
    result={}
    for row in c.execute("SELECT id FROM defect_observations"):
        p=read(c,row[0])
        if (p["analysis"],p["side"],p["image_sha"],p["dimensions"],p["coordinate_system"])!=(aid,side,sha,list(dimensions),"stored_rectified_pixels_v1") or not p["corroborates"]:continue
        a=read(c,p["corroborates"])
        if a["corroborates"] is not None or a["reviewer"]==p["reviewer"] or any(a[k]!=p[k] for k in ("analysis","side","kind","image_sha","dimensions","coordinate_system")) or math.dist(a["point"],p["point"])>3:raise ValueError("Invalid corroboration")
        result[p["corroborates"]]=dict(kind=a["kind"],point=a["point"],corroborated=True,evidence_refs=[p["corroborates"],row[0]])
    return list(result.values())
