"""Run python -m tests.benchmark_smart. Synthetic coverage only."""
import json
from time import perf_counter
import cv2
from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for, preview
from .synth import comprehensive_photos, reverse_exposure


def compare(photos):
    scope = object()
    standard = photos
    photos = dict(photos, back_light_1=reverse_exposure())
    chosen = {s:photos[s] for s in ("front_full","back_full")}
    start = perf_counter()
    advice = {}
    changed = chosen
    while True:
        advice.update(preview(changed,None,reuse_scope=scope)["sides"])
        requests = sorted((r for s in advice.values() for r in s["suggestions"]),key=lambda r:-r["priority"])
        if not requests:
            break
        slot = requests[0]["slot"]
        if slot in chosen or slot not in photos:
            break
        chosen[slot] = photos[slot]
        changed = {k:v for k,v in chosen.items() if k.startswith("back_")==slot.startswith("back_")}
    print(json.dumps(dict(preflight_s=round(perf_counter()-start,3),selection=list(chosen))),flush=True)
    for mode,files in (("smart",chosen),("comprehensive",standard),("comprehensive",photos)):
        front,lights,macros = inputs_for(files,"front")
        back,back_lights,reverse = inputs_for(files,"back")
        start = perf_counter()
        result,_ = analyze_card(front,back,lights,back_lights,macros,reverse,submission={"mode":mode},
                                reuse_scope=scope if mode=="smart" else None)
        confidence = result["analysis_confidence"]
        estimate = result["gem"]["most_likely"]
        available = confidence.get("grade_available", confidence["grading_status"] == "projected" and estimate["grade"] is not None)
        assert available == (confidence["grading_status"] == "projected" and estimate["grade"] is not None)
        print(json.dumps(dict(grade_available=available, grading_status=confidence["grading_status"],
              grade_note=estimate["note"], grade_evidence_sufficient=result["gem"]["evidence_sufficient"], mode=mode, seconds=round(perf_counter()-start,3),photos=len(files),
              reused=sum(step.get("reused", False) for view in result["photo_analysis"]["photos"]
                         for step in view.get("region_execution", {}).values()),
              integrity=result["integrity"], evaluated=result["analysis_confidence"]["features_evaluated"],
              supported=result["analysis_confidence"]["projection_supported"], grade=(result["gem"].get("most_likely") or {}).get("grade"))),flush=True)


if __name__=="__main__":
    cv2.setNumThreads(1)
    compare(comprehensive_photos())
