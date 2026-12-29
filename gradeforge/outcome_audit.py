"""Offline audit of locked predictions and authorized professional outcomes."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from .standards import valid_recorded_grade
from .evaluation import grade_accuracy, _prop
from .ordinal import agreement, calibration


def audit(rows):
    seen=set()
    photos=set()
    reference_hashes=set()
    partitions={}
    groups=defaultdict(list)
    for row in rows:
        key=row["physical_card"]
        hashes=row["photos"]
        if not isinstance(key,str) or not key.strip() or not isinstance(hashes,list) or not hashes or not all(hashes):
            raise ValueError("Missing card or photo provenance")
        key=key.strip()
        def canonical(values):
            if not isinstance(values,list) or any(not isinstance(h,str) or not h.strip() for h in values):
                raise ValueError("Invalid exposure provenance")
            return [h.strip().lower() if len(h.strip())==64 else h.strip() for h in values]
        hashes=canonical(hashes)
        if len(set(hashes))!=len(hashes):
            raise ValueError("Duplicate original in submission")
        reference_hashes.update(canonical(row.get("reference_photos", [])))
        if reference_hashes.intersection(photos) or reference_hashes.intersection(hashes):
            raise ValueError("Reference photograph used as an observation")
        if row.get("synthetic") or row.get("training_only"):
            raise ValueError("Development evidence cannot enter the physical outcome audit")
        family=row.get("related_instance_group")
        if family is not None:
            if not isinstance(family,str) or not family.strip():
                raise ValueError("Missing related instance group")
            if partitions.setdefault(family.strip(),row["partition"])!=row["partition"]:
                raise ValueError("Related instances cross partitions")
        if key in seen or photos.intersection(hashes):
            raise ValueError("Card or photograph reused across records")
        seen.add(key)
        photos.update(hashes)
        if row["partition"] in ("train","calibration"):
            continue
        if (row["partition"]!="test" or row["professionally_verified"] is not True
                or row["frozen_before_submission"] is not True):
            raise ValueError("Unverified outcome or unlocked prediction")
        grader=row["grader"]
        if grader not in ("PSA","BGS","CGC","SGC"):
            raise ValueError("Unknown grader")
        for field in ("actual","predicted"):
            score=row[field]
            if score is None and field=="predicted":
                continue
            if not valid_recorded_grade(grader if field == "actual" else "", score):
                raise ValueError("Unsupported grade")
        groups[grader,"overall","all"].append(row)
        for name in ("manufacturer","product","parallel","material","quality","model_version"):
            if row.get(name):
                groups[grader,name,str(row[name])].append(row)
        for name in ("finish","era","card_type"):
            groups[grader,name,str(row.get(name) or "unknown")].append(row)
        confidence=row["evidence_score"]
        if type(confidence) not in (float,int) or not math.isfinite(confidence) or not 0<=confidence<=100:
            raise ValueError("Invalid confidence score")
        band=min(4,int(confidence//20))*20
        groups[grader,"evidence_band",str(band)].append(row)
    report=[]
    for (grader,dimension,label),items in sorted(groups.items()):
        predictions=[r for r in items if r["predicted"] is not None]
        result=dict(grader=grader,dimension=dimension,label=label,submitted=len(items),measured=len(predictions))
        if len(predictions)>=20:
            result["availability"]=_prop(len(predictions),len(items))
            result["abstentions"]=len(items)-len(predictions)
            result["by_actual_grade"]={}
            for grade in sorted({r["actual"] for r in items}):
                subset=[r for r in items if r["actual"]==grade]
                measured=[r["predicted"] for r in subset if r["predicted"] is not None]
                stats=dict(submitted=len(subset),measured=len(measured))
                if len(measured)>=20:
                    stats["exact"]=_prop(sum(p==grade for p in measured),len(measured))
                result["by_actual_grade"][str(grade)]=stats
            actual=[r["actual"] for r in predictions]
            predicted=[r["predicted"] for r in predictions]
            result["accuracy"]=grade_accuracy([r["actual"] for r in items],[r["predicted"] for r in items])
            result["agreement"]=agreement(actual,predicted)
            if grader=="PSA" and all(r.get("probabilities") is not None for r in predictions):
                result["calibration"]=calibration(actual,[r["probabilities"] for r in predictions])
            result["false_tens"]=sum(a<10 and p==10 for a,p in zip(actual,predicted))
            result["missed_tens"]=sum(a==10 and p<10 for a,p in zip(actual,predicted))
        else:
            result["suppressed"]="Fewer than 20 measured outcomes"
        report.append(result)
    if not report:
        raise ValueError("No held-out professional outcomes")
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    print(json.dumps(audit(json.loads(parser.parse_args().file.read_text())),indent=2))
