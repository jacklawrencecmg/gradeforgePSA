"""Single-submission completion benchmark. Synthetic controls, not PSA accuracy validation."""
import json
from statistics import median
from time import perf_counter
import cv2
from gradeforge.analyze import analyze_card
from gradeforge.smart_capture import inputs_for
from .synth import comprehensive_photos, reverse_exposure


def measure(name, files, mode):
    front, lights, macros = inputs_for(files, "front")
    back, back_lights, reverse = inputs_for(files, "back")
    start = perf_counter()
    result, _ = analyze_card(front, back, lights, back_lights, macros, reverse,
                             submission={"mode": mode})
    elapsed = perf_counter() - start
    gem = result["gem"]
    confidence = result["analysis_confidence"]
    integrity = result["integrity"]
    decision = gem["most_likely"]
    findings = [f for side in ("front", "back") for f in (result.get(side) or {}).get("findings", [])]
    recovery = [dict(role=v["role"], side=v.get("side"), **event)
                for v in result["photo_analysis"]["photos"]
                for event in v.get("autonomous_recovery", [])]
    available = confidence.get("grade_available") is True
    assert not available or decision["grade"] is not None
    twin = result["digital_twin"]
    observations = [node for face in twin["sides"].values() for node in face["observations"]]
    assert len(observations) == len(files)
    assert {node["container"] for node in observations} == set(files)
    assert twin["verified_originals"] == len({row["sha256"] for row in result["photo_analysis"]["photos"]
                                             if row["verified_evidence"]})
    assert twin["grading"]["grade"] == decision["grade"]
    assert not any(node["to_unit"] for node in observations if not node["verified"])
    followup = integrity.get("next_photo")
    return dict(case=name, mode=mode, photos=len(files), seconds=round(elapsed,3),
                twin_version=twin["version"], verified_originals=twin["verified_originals"],
                mapped_observations=sum(row["to_unit"] is not None for row in observations),
                region_states={name: {r["region"]:r["status"] for r in face["coverage"]}
                               for name, face in twin["sides"].items()},
                grade_available=available, grade=decision["grade"] if available else None,
                grade_ceiling=gem["grade_ceiling"], outcome=integrity.get("outcome"),
                unresolved_defects=sum(f.get("status")=="candidate" and f.get("severity")!="info" for f in findings),
                corroborated_candidates=sum(f.get("automatic_resolution",{}).get("state")=="corroborated_candidate" for f in findings),
                decision_blockers=decision.get("decision_blockers",{}),
                unresolved_features=integrity.get("unresolved_features",[]),
                followup_requested=bool(followup or integrity.get("retake")),
                next_photo=followup, retake=integrity.get("retake"),
                # A request for an existing slot is not necessarily unnecessary:
                # the original photo may be unusable. Report overlap, not false positives.
                followup_slot_already_submitted=isinstance(followup,dict) and followup.get("slot") in files,
                recovery=recovery, recovered_regions=sum(e.get("status") in ("recovered","partial") for e in recovery),
                evaluated=confidence.get("features_evaluated"), supported=confidence.get("projection_supported"))


def main():
    cv2.setNumThreads(1)
    standard=comprehensive_photos()
    extended=dict(standard,back_light_1=reverse_exposure())
    cases=[("foundation",{k:standard[k] for k in ("front_full","back_full")},"smart"),
           ("standard",standard,"comprehensive"),("extended",extended,"comprehensive")]
    rows=[]
    for name,files,mode in cases:
        row=measure(name,files,mode)
        rows.append(row)
        print(json.dumps(row),flush=True)
    print(json.dumps(dict(summary=True,cases=len(rows),grade_available=sum(r["grade_available"] for r in rows),
                          followups=sum(r["followup_requested"] for r in rows),
                          median_seconds=median(r["seconds"] for r in rows),
                          synthetic_only=True, unnecessary_retakes_validated=False)),flush=True)


if __name__=="__main__":
    main()
