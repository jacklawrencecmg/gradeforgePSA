"""Research duplicate evidence; artwork agreement never proves physical identity."""
import hashlib
import json
import time
import cv2
import numpy as np
from .cv.register import artwork_features, register_artwork, independent_landmark_validation

def compare_images(reference,moving):
    result={"registered":False,"physical_identity":"undetermined"}
    match=register_artwork(reference,moving,artwork_features(reference),angled=True)
    if not match or not match.get("ok"): return result
    H=match["to_template"]
    witness=independent_landmark_validation(reference,moving,H)
    if not witness.get("verified"): return result
    h,w=reference.shape[:2]
    aligned=cv2.warpPerspective(moving,H,(w,h))
    mask=cv2.warpPerspective(np.ones(moving.shape[:2],np.uint8),H,(w,h),flags=cv2.INTER_NEAREST)
    if mask.mean()<.95:return result
    def dhash(image):
        a=cv2.resize(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),(9,8),interpolation=cv2.INTER_AREA)
        return a[:,:-1]>a[:,1:]
    return dict(result,registered=True,transform=H.tolist(),
                fingerprint_distance=int(np.count_nonzero(dhash(reference)!=dhash(aligned))),
                landmark_count=len(witness.get("landmarks",[])),
                landmark_p95_px=witness.get("p95_error_px"),
                artwork_inliers=match.get("inliers"),coverage=float(mask.mean()))

def defect_correspondence(reference,moving,registration):
    """Compare independently corroborated defect sites, in registered pixel coordinates.
    Inputs must be server-verified findings, not user assertions."""
    if not registration.get("registered"):return []
    H=np.asarray(registration["transform"],dtype=float)
    matches=[]
    for i,a in enumerate(reference):
        if a.get("corroborated") is not True:continue
        for j,b in enumerate(moving):
            if b.get("corroborated") is not True or a.get("kind")!=b.get("kind"):continue
            if not a.get("kind"):continue
            p=np.asarray(a["point"],dtype=float);q=np.asarray(b["point"],dtype=float)
            if p.shape!=(2,) or q.shape!=(2,) or not np.isfinite([p,q]).all():continue
            projected=cv2.perspectiveTransform(q.astype(np.float32).reshape(1,1,2),H)[0,0]
            distance=float(np.linalg.norm(p-projected))
            if distance<=3:matches.append(dict(reference=i,moving=j,distance_px=distance,kind=a["kind"]))
    return [m for m in matches if sum(x["reference"]==m["reference"] for x in matches)==1 and sum(x["moving"]==m["moving"] for x in matches)==1]

def initialize(c):
    c.execute("CREATE TABLE IF NOT EXISTS duplicate_cases(id TEXT PRIMARY KEY,card_a TEXT NOT NULL,card_b TEXT NOT NULL,actor TEXT NOT NULL,evidence TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS duplicate_reviews(case_id TEXT PRIMARY KEY,reviewer TEXT NOT NULL,decision TEXT NOT NULL,reason TEXT NOT NULL,created REAL NOT NULL)")
    for table in ("duplicate_cases","duplicate_reviews"):
        for op in ("UPDATE","DELETE"):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable duplicate evidence'); END")
        key="id" if table=="duplicate_cases" else "case_id"
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_replace BEFORE INSERT ON {table} WHEN EXISTS(SELECT 1 FROM {table} WHERE {key}=NEW.{key}) BEGIN SELECT RAISE(ABORT,'immutable duplicate evidence'); END")

def open_case(c,a,b,actor,evidence):
    if not a or not b or a==b or not actor.strip():raise ValueError("Distinct cards and reporting actor required")
    a,b=sorted((a,b))
    payload=json.dumps(evidence,sort_keys=True,allow_nan=False)
    key=hashlib.sha256(json.dumps([a,b,actor,payload]).encode()).hexdigest()
    if not c.execute("SELECT 1 FROM duplicate_cases WHERE id=?",(key,)).fetchone():
        c.execute("INSERT INTO duplicate_cases VALUES (?,?,?,?,?)",(key,a,b,actor,payload))
        from .model_revocation import revoke_cards
        revoke_cards(c,(a,b),"duplicate quarantine: "+key)
    return key

def review(c,key,reviewer,decision,reason):
    row=c.execute("SELECT actor FROM duplicate_cases WHERE id=?",(key,)).fetchone()
    if not row or not reviewer.strip() or reviewer.strip().casefold()==row[0].strip().casefold() or not reason.strip():
        raise ValueError("Independent reviewer and documented evidence required")
    if decision not in ("distinct","duplicate","unresolved"):raise ValueError("Invalid review decision")
    c.execute("INSERT INTO duplicate_reviews VALUES (?,?,?,?,?)",(key,reviewer,decision,reason,time.time()))

def quarantined(c,uid):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='duplicate_cases'").fetchone():return False
    return bool(c.execute("""SELECT 1 FROM duplicate_cases d LEFT JOIN duplicate_reviews r ON r.case_id=d.id
        WHERE (d.card_a=? OR d.card_b=?) AND (r.decision IS NULL OR r.decision<>'distinct') LIMIT 1""",(uid,uid)).fetchone())
