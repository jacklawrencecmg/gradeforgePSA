"""Synthetic photographic acceptance benchmark; not real-card validation."""
import json
import time
import traceback
import cv2
import numpy as np
from gradeforge.cv.pipeline import _inspect_macro
from gradeforge.cv.register import artwork_features, orb_features
from .synth import textured_side, encode, CW, CH

SITES={"corner_tl":(100,100),"corner_tr":(CW-101,100),
       "corner_bl":(100,CH-101),"corner_br":(CW-101,CH-101),
       "edge_top":(CW/2,100),"edge_bottom":(CW/2,CH-101),
       "edge_left":(100,CH/2),"edge_right":(CW-101,CH/2)}
# zoom, perspective, lighting gain, background, clip, expected acceptance
CASES={"baseline":(1.5,0,1.,160,False,True),
       "zoom_low":(1.1,0,1.,160,False,True),
       "zoom_high":(2.2,0,1.,160,False,True),
       "perspective":(1.5,.12,1.,160,False,True),
       "dim":(1.5,0,.65,160,False,True),
       "bright":(1.5,0,1.25,160,False,True),
       "low_contrast":(1.5,0,1.,45,False,True),
       "clipped":(1.5,0,1.,160,True,False),
       "wrong_slot":(1.5,0,1.,160,False,False),
       "wrong_card":(1.5,0,1.,160,False,False)}

def scene(card,mask,slot,case):
    zoom,tilt,gain,bg,clip,_=CASES[case]
    actual=list(SITES)[(list(SITES).index(slot)+4)%8] if case=="wrong_slot" else slot
    x,y=SITES[actual]
    if clip:
        x=240 if x<200 else CW-240 if x>CW-200 else x
        y=240 if y<200 else CH-240 if y>CH-200 else y
    half=220.
    src=np.float32([[x-half,y-half],[x+half,y-half],[x+half,y+half],[x-half,y+half]])
    n=round(440*zoom)
    dst=np.float32([[0,0],[n-1,0],[(n-1)*(1-tilt),n-1],[(n-1)*tilt,n-1]])
    H=cv2.getPerspectiveTransform(src,dst)
    pixels=cv2.warpPerspective(np.clip(card.astype(float)*gain,0,255).astype(np.uint8),H,(n,n))
    alpha=cv2.warpPerspective(mask,H,(n,n)).astype(float)[...,None]/255
    image=np.clip(pixels*alpha+bg*(1-alpha),0,255).astype(np.uint8)
    image=cv2.GaussianBlur(image,(3,3),.55)
    return image,H,actual

def measure(card,mask,features,slot,case,seed):
    source,sm=textured_side(seed+1000) if case=="wrong_card" else (card,mask)
    image,H,actual=scene(source,sm,slot,case)
    start=time.perf_counter()
    row,meta,_=_inspect_macro(("benchmark",encode(image),slot),0,"front",card,mask,
                              lambda method:features[method],False)
    accepted=bool(row.get("usable") and meta.get("registered") and meta.get("slot_valid"))
    expected=CASES[case][-1]
    errors=None
    if accepted and case!="wrong_card":
        n=image.shape[0]
        pts=np.float32([[x,y] for x in np.linspace(.1*n,.9*n,5)
                              for y in np.linspace(.1*n,.9*n,5)])
        truth=cv2.perspectiveTransform(pts[None],np.linalg.inv(H))[0]
        inside=(truth[:,0]>=0)&(truth[:,0]<CW)&(truth[:,1]>=0)&(truth[:,1]<CH)
        pts,truth=pts[inside],truth[inside]
        if len(pts):
            mapped=cv2.perspectiveTransform(pts[None],np.asarray(meta["to_canvas"],float))[0]
            errors=(np.linalg.norm(mapped-truth,axis=1)*63.5/CW).tolist()
    return dict(seed=seed,slot=slot,actual_slot=actual,case=case,expected=expected,
                accepted=accepted,false_accept=accepted and not expected,
                false_reject=expected and not accepted,errors_mm=errors,
                detector_error=bool(meta.get("error")),
                reason=meta.get("reason"),method=meta.get("method"),
                perimeter_validation=meta.get("perimeter_validation"),
                registration_attempts=meta.get("registration_attempts",[]),
                landmark_validation=meta.get("landmark_validation"),
                registered=meta.get("registered"),slot_valid=meta.get("slot_valid"),
                view_requests=row.get("requests"),
                seconds=time.perf_counter()-start)

def valid_coordinate_errors(values):
    return (isinstance(values, (list, tuple)) and bool(values)
            and all(type(e) in (int, float) and np.isfinite(e) and e >= 0 for e in values))


def detector_failed(row):
    # Older artifacts recorded caught exceptions only in the reason field.
    return bool(row.get("detector_error") or
                (row.get("reason") or "").startswith("Close-up registration failed:"))


def summarize(rows):
    attempted=len(rows)
    expected_positive=sum(r["expected"] for r in rows)
    exceptions=sum(bool(r.get("runtime_error")) or detector_failed(r) for r in rows)
    rows=[r for r in rows if not r.get("runtime_error")]
    pos=sum(r["expected"] for r in rows)
    neg=len(rows)-pos
    fa=sum(r["false_accept"] for r in rows)
    fr=sum(r["false_reject"] for r in rows)
    evidence=[r.get("errors_mm") for r in rows if r["expected"] and r["accepted"]]
    invalid_coordinate_rows=sum(not valid_coordinate_errors(e) for e in evidence)
    errors=[float(e) for values in evidence if valid_coordinate_errors(values) for e in values]
    return dict(cases=attempted,completed=len(rows),runtime_exceptions=exceptions,
                expected_positive=expected_positive,expected_negative=attempted-expected_positive,
                metrics_complete=exceptions==0 and invalid_coordinate_rows==0,
                invalid_coordinate_rows=invalid_coordinate_rows,positive=pos,negative=neg,false_accepts=fa,false_rejects=fr,
                false_accept_rate=fa/neg if neg else None,false_reject_rate=fr/pos if pos else None,
                coordinate_samples=len(errors),mean_error_mm=float(np.mean(errors)) if errors else None,
                p95_error_mm=float(np.percentile(errors,95)) if errors else None,
                max_error_mm=max(errors) if errors else None)

LIMITS={"false_accept_rate":0., "false_reject_rate":.05,
        "mean_error_mm":.15,"p95_error_mm":.25,"max_error_mm":.50}


def accuracy_gate(rows):
    """Fail closed on incomplete coverage or missing/nonfinite measurements."""
    failures=[]
    expected_keys={(seed,slot,case) for seed in (3,17) for slot in SITES for case in CASES}
    keys=[(r["seed"],r["slot"],r["case"]) for r in rows]
    if len(keys)!=len(expected_keys) or set(keys)!=expected_keys:
        failures.append("Incomplete or duplicate scenario coverage")
    for r in rows:
        key=(r["seed"],r["slot"],r["case"])
        if key not in expected_keys:
            continue
        if r.get("runtime_error"):
            failures.append(f"Runtime exception: {key}: {r['runtime_error']['type']}")
            continue
        if detector_failed(r):
            failures.append(f"Registration exception: {key}")
        expected=CASES[r["case"]][-1]
        accepted=r["accepted"]
        if (r["expected"] is not expected or type(accepted) is not bool
                or r["false_accept"] is not (accepted and not expected)
                or r["false_reject"] is not (expected and not accepted)):
            failures.append(f"Inconsistent classification: {key}")
        if expected and accepted:
            errors=r.get("errors_mm")
            if not valid_coordinate_errors(errors):
                failures.append(f"Missing or invalid coordinate evidence: {key}")
    summary=summarize(rows)
    for metric,limit in LIMITS.items():
        value=summary[metric]
        if value is None or not np.isfinite(value) or value>limit:
            failures.append(f"{metric}: {value} exceeds or cannot verify limit {limit}")
    return dict(passed=not failures,limits=LIMITS,failures=failures)


def run_scenarios():
    """Attempt every scenario; retry setup on the next scenario if setup fails."""
    cache={}
    for seed in (3,17):
        for slot in SITES:
            for case in CASES:
                start=time.perf_counter()
                try:
                    if seed not in cache:
                        card,mask=textured_side(seed)
                        features=dict(sift=artwork_features(card),orb=orb_features(card))
                        cache[seed]=(card,mask,features)
                    row=measure(*cache[seed],slot,case,seed)
                    # Serialization is part of the scenario contract.
                    json.dumps(row,default=lambda x:x.tolist())
                except Exception as exc:
                    row=dict(seed=seed,slot=slot,case=case,expected=CASES[case][-1],
                             accepted=None,false_accept=None,false_reject=None,errors_mm=None,
                             runtime_error=dict(type=type(exc).__name__,message=str(exc),
                                                traceback=traceback.format_exc()),
                             seconds=time.perf_counter()-start)
                yield row


def main():
    cv2.setNumThreads(1)
    rows=[]
    for row in run_scenarios():
        rows.append(row)
        print(json.dumps(row,default=lambda x:x.tolist()),flush=True)
    gate=accuracy_gate(rows)
    print(json.dumps(dict(summary=summarize(rows),accuracy_gate=gate,synthetic_only=True,
                          by_slot={s:summarize([r for r in rows if r["slot"]==s]) for s in SITES},
                          by_case={c:summarize([r for r in rows if r["case"]==c]) for c in CASES})),flush=True)
    if not gate["passed"]:
        raise SystemExit(1)

if __name__=="__main__":
    main()
