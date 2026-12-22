"""Synthetic localization and measurement benchmark; no physical validation claim."""
import json
import math
from time import perf_counter
import cv2
from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for
from gradeforge.gem import reconcile_duplicate_findings, _finding_status, _flaw_sites
from .synth import textured_side, photograph, encode, lit, CW, CH


def iou(a,b):
    x,y,w,h=a
    X,Y,W,H=b
    intersection=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))
    union=w*h+W*H-intersection
    return intersection/union if union>0 else 0.


def match_sites(truth, observed, threshold=.3):
    # One-to-one greedy matching; no detection can satisfy two truth sites.
    pairs=sorted(((iou(t["box"],o["box"]),i,j) for i,t in enumerate(truth)
                  for j,o in enumerate(observed)),reverse=True)
    used_t,used_o,matches=set(),set(),[]
    for overlap,i,j in pairs:
        if overlap<threshold or i in used_t or j in used_o:
            continue
        used_t.add(i); used_o.add(j)
        t,o=truth[i],observed[j]
        length=o.get("length_mm")
        matches.append(dict(truth=i,observation=j,iou=overlap,
                            length_error_mm=abs(length-t["length_mm"]) if isinstance(length,(int,float)) and math.isfinite(length) else None,
                            severity_agrees=o.get("severity")==t["severity"]))
    return dict(matches=matches,missed=len(truth)-len(used_t),unmatched=len(observed)-len(used_o))


def scene(seed, lengths):
    card,mask=textured_side(seed)
    back,bm=textured_side(seed+100)
    truth=[]
    for i,length in enumerate(lengths):
        x,y=300,400+i*350
        mm=length*63.5/CW
        truth.append(dict(box=[x-3,y-3,length+6,7],length_mm=mm,
                          severity="moderate" if mm>=5 else "minor"))
    files={"back_full":encode(photograph(back,bm,scale=1.,seed=seed+100))}
    for i,direction in enumerate((0,-1,1)):
        image=lit(card,ramp=(.14*direction,0))
        for j,length in enumerate(lengths):
            y=400+j*350
            image=lit(image,scratch=((300,y),(300+length,y),65*direction,5))
        files[("front_full","angled_1","angled_2")[i]]=encode(photograph(image,mask,scale=1.,angle=2+direction,seed=seed+i))
    return files,truth


def measure(seed,lengths):
    files,truth=scene(seed,lengths)
    f,l,m=inputs_for(files,"front")
    b,bl,bm=inputs_for(files,"back")
    start=perf_counter()
    result,_=analyze_card(f,b,l,bl,m,bm,submission={"mode":"smart"})
    front=result.get("front") or {}
    w,h=front.get("detection",{}).get("canvas",[CW,CH])
    observed=[]
    for finding in front.get("findings",[]):
        if finding.get("category") not in ("surface_relief_line","surface_linear_mark") or finding.get("status")=="rejected":
            continue
        x,y,bw,bh=finding["box"]
        observed.append(dict(id=finding["id"],box=[x*CW/w,y*CH/h,bw*CW/w,bh*CH/h],
                             length_mm=finding.get("measurements",{}).get("length_mm"),
                             severity=finding.get("severity"),classification=finding.get("classification")))
    return dict(seed=seed,truth=truth,observed=observed,front_ok=bool(front.get("ok")),
                seconds=round(perf_counter()-start,3),**match_sites(truth,observed))


def duplicate_control():
    from gradeforge.findings import new_finding
    a=new_finding("front","surface_relief_line","artwork",[100,100,100,5],
                  {"length_mm":6.35},"moderate","physical_probable_relief",[],"synthetic","control")
    a.update(id="f001",status="confirmed")
    b=dict(a,id="f002")
    c=dict(a,id="f003",box=[100,300,100,5])
    unique,aliases=reconcile_duplicate_findings([a,b,c])
    return dict(input_count=3,representative_count=len(unique),aliases=aliases,
                same_cap=_finding_status([a,b])[:3]==_finding_status([a])[:3],
                distinct_preserved=any(f["id"]=="f003" for f in unique),
                same_characteristic_site_count=_flaw_sites([dict(side="front",group="surface",
                    findings=["f001","f003"],finding_states={"f001":"confirmed","f003":"confirmed"})],False,[a,c]))


def main():
    cv2.setNumThreads(1)
    rows=[]
    for seed in (3,17):
        for lengths in ((50,),(150,),(50,150),()):
            row=measure(seed,lengths)
            rows.append(row)
            print(json.dumps(row),flush=True)
    matches=[m for row in rows for m in row["matches"]]
    errors=[m["length_error_mm"] for m in matches if m["length_error_mm"] is not None]
    print(json.dumps(dict(summary=True,synthetic_only=True,iou_threshold=.3,
                          truth_sites=sum(len(r["truth"]) for r in rows),matched=len(matches),
                          missed=sum(r["missed"] for r in rows),unmatched=sum(r["unmatched"] for r in rows),
                          mean_iou=sum(m["iou"] for m in matches)/len(matches) if matches else None,
                          mean_absolute_length_error_mm=sum(errors)/len(errors) if errors else None,
                          length_measurements=len(errors),severity_agreements=sum(m["severity_agrees"] for m in matches),
                          duplicate_control=duplicate_control())),flush=True)


if __name__=="__main__":
    main()
