"""Synthetic optical controls, not physical-card or PSA validation."""
import json
from time import perf_counter
import cv2
from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for
from .synth import textured_side, photograph, encode, lit, draw_scratch


def control(kind, seed):
    card, mask = textured_side(seed)
    back, bm = textured_side(seed+100)
    if kind == "print":
        draw_scratch(card,(350,600),(650,600),thickness=5)
    files = {"back_full":encode(photograph(back,bm,scale=1.,seed=seed+100))}
    for i, direction in enumerate((0,-1,1)):
        kwargs = {"ramp":(.14*direction,0)}
        if kind=="scratch":
            kwargs["scratch"]=((350,600),(650,600),65*direction,5)
        if kind=="dent":
            kwargs["dent"]=(500,600,24,85,direction)
        if kind=="reflective":
            kwargs["gloss"]=(500,600,180,100,65*direction)
        image=lit(card,**kwargs)
        if kind=="dust" and i==1:
            cv2.circle(image,(500,600),8,(230,230,230),-1)
        if kind=="registration" and i==1:
            image=cv2.warpAffine(image, __import__("numpy").float32([[1,0,15],[0,1,0]]),(image.shape[1],image.shape[0]))
        photo=photograph(image,mask,scale=1.,angle=2+direction,seed=seed+i,
                         glare_blob=(800,950,100,60) if kind=="glare" and i==1 else None)
        files[("front_full","angled_1","angled_2")[i]]=encode(photo)
    return files


def measure(kind,seed):
    files=control(kind,seed)
    f,l,m=inputs_for(files,"front")
    b,bl,bm=inputs_for(files,"back")
    start=perf_counter()
    result,_=analyze_card(f,b,l,bl,m,bm,submission={"mode":"smart"})
    front=result.get("front") or {}
    findings=front.get("findings",[])
    expected=kind in ("scratch","dent")
    candidates=[x for x in findings if x.get("automatic_resolution",{}).get("state")=="corroborated_candidate"]
    # Scene-level screening only: does not establish correct localization or defect type.
    detected=bool(candidates)
    return dict(control=kind,seed=seed,expected_damage=expected,corroborated=detected,
                false_positive=detected and not expected,false_negative=expected and not detected,
                front_ok=bool(front.get("ok")),seconds=round(perf_counter()-start,3),
                findings=[dict(id=x.get("id"),category=x.get("category"),box=x.get("box"),
                               classification=x.get("classification"),resolution=x.get("automatic_resolution"),
                               relief_diagnostics=x.get("support",{}).get("relief_diagnostics"))
                          for x in findings])


SCENARIOS = tuple((kind, seed) for seed in (3,17) for kind in
                  ("scratch","dent","clean","print","glare","dust","registration","reflective"))

def run_controls(measure_fn=measure, emit=None):
    rows=[]
    for kind,seed in SCENARIOS:
        expected=kind in ("scratch","dent")
        try:
            row=measure_fn(kind,seed)
            if (row["control"],row["seed"])!=(kind,seed) or row["expected_damage"] is not expected:
                raise ValueError("Scenario identity or label mismatch")
            detected=row["corroborated"]
            if type(detected) is not bool or type(row["front_ok"]) is not bool:
                raise ValueError("Invalid scenario outcome")
            if row["false_positive"] is not (detected and not expected) or row["false_negative"] is not (expected and not detected):
                raise ValueError("Inconsistent scenario outcome")
            row=dict(row,runtime_exception=False)
        except Exception as exc:
            row=dict(control=kind,seed=seed,expected_damage=expected,corroborated=None,
                     false_positive=False,false_negative=False,front_ok=False,
                     runtime_exception=True,error_type=type(exc).__name__,error=str(exc))
        rows.append(row)
        if emit is not None:emit(row)
    positives=sum(r["expected_damage"] for r in rows)
    negatives=len(rows)-positives
    fp=sum(r["false_positive"] for r in rows)
    fn=sum(r["false_negative"] for r in rows)
    exceptions=sum(r["runtime_exception"] for r in rows)
    failed=sum(not r["front_ok"] for r in rows)
    complete=tuple((r["control"],r["seed"]) for r in rows)==SCENARIOS
    gates=dict(all_scenarios_attempted=complete and len(rows)==16,
               zero_false_positives=fp==0,zero_false_negatives=fn==0,
               zero_runtime_exceptions=exceptions==0,all_fronts_successful=failed==0)
    summary=dict(summary=True,synthetic_only=True,scene_level=True,positives=positives,negatives=negatives,
                 scenarios_attempted=len(rows),scenarios_expected=16,runtime_exceptions=exceptions,
                 false_positives=fp,false_negatives=fn,false_positive_rate=fp/negatives,
                 false_negative_rate=fn/positives,failed_fronts=failed,physical_validation=False,
                 gates=gates,passed=all(gates.values()))
    if emit is not None:emit(summary)
    return rows,summary

def main():
    cv2.setNumThreads(1)
    _,summary=run_controls(emit=lambda row:print(json.dumps(row,allow_nan=False),flush=True))
    return 0 if summary["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
