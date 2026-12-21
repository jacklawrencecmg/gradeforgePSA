"""Run python -m tests.benchmark_smart. Synthetic coverage only."""
import json
from time import perf_counter
import cv2
from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for, preview
from .synth import comprehensive_photos


def compare(photos):
    chosen = {s:photos[s] for s in ("front_full","back_full")}
    start = perf_counter()
    advice = {}
    changed = chosen
    while True:
        advice.update(preview(changed,None)["sides"])
        requests = sorted((r for s in advice.values() for r in s["suggestions"]),key=lambda r:-r["priority"])
        if not requests:
            break
        slot = requests[0]["slot"]
        if slot in chosen or slot not in photos:
            break
        chosen[slot] = photos[slot]
        changed = {k:v for k,v in chosen.items() if k.startswith("back_")==slot.startswith("back_")}
    print(json.dumps(dict(preflight_s=round(perf_counter()-start,3),selection=list(chosen))),flush=True)
    for mode,files in (("smart",chosen),("comprehensive",photos)):
        front,lights,macros = inputs_for(files,"front")
        back,_,reverse = inputs_for(files,"back")
        start = perf_counter()
        result,_ = analyze_card(front,back,lights,[],macros,reverse,submission={"mode":mode})
        print(json.dumps(dict(mode=mode, seconds=round(perf_counter()-start,3),photos=len(files),
              integrity=result["integrity"], evaluated=result["analysis_confidence"]["features_evaluated"],
              grade=(result["gem"].get("most_likely") or {}).get("grade"))),flush=True)


if __name__=="__main__":
    cv2.setNumThreads(1)
    compare(comprehensive_photos())
