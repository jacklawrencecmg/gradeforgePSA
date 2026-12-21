"""Offline paired evaluation. Only de-identified, authorized holdout rows are accepted."""
import argparse
import json
from pathlib import Path

import numpy as np

MATERIALS = ("paper", "chrome", "refractor", "prizm", "holographic", "textured",
             "vintage", "borderless", "specialty")
MODES = ("smart", "comprehensive")
TIMINGS = ("photos", "clicks", "capture_seconds", "processing_seconds")
METRICS = ("coverage", "completion", "additional", "exact", "within_one", "over", "under",
           "false_tens", "recall", "precision")
GATES = {"coverage": -.02, "exact": -.02, "within_one": -.02, "recall": -.02, "false_tens": .01}


def grade(value):
    if value is not None and (type(value) not in (float, int) or not 1 <= value <= 10 or
                              value * 2 != int(value * 2) or value == 9.5):
        raise ValueError("Invalid numeric grade")
    return value


def measurements(row, mode):
    run = row[mode]
    complete = run["outcome"] in ("complete", "complete_with_limitations")
    prediction = grade(run.get("grade"))
    if complete != (prediction is not None):
        raise ValueError("Inconsistent completion and grade")
    actual = grade(row.get("actual")) if row.get("card_match_verified") is True else None
    known = actual is not None
    numeric = prediction is not None
    error = prediction-actual if known and numeric else None
    if type(run.get("additional_requested")) is not bool:
        raise ValueError("Missing request flag")
    for field in TIMINGS:
        v = run[field]
        if type(v) not in (float, int) or not np.isfinite(v) or v < 0:
            raise ValueError("Invalid measurement")
    truth = row.get("significant_defects")
    tp = detected = positives = 0
    if row.get("blind_review") is True:
        found = run["detected"]
        for ids in (truth,found):
            if not isinstance(ids,list) or any(type(i) is not str or not i for i in ids) or len(set(ids)) != len(ids):
                raise ValueError("Invalid localized defect identifiers")
        tp = len(set(truth).intersection(found))
        detected, positives = len(found), len(truth)
    return [(numeric,1), (complete,1), (run["additional_requested"],1),
            (error == 0,known), (error is not None and abs(error)<=1,known),
            (error is not None and error>0,known), (error is not None and error<0,known),
            (known and prediction==10 and actual!=10,known and prediction==10),
            (tp,positives), (tp,detected)]


def rates(counts):
    return np.divide(counts[...,0],counts[...,1],out=np.full(counts.shape[:-1],np.nan),
                     where=counts[...,1]>0)


def summarize(rows):
    values = np.array([[measurements(row, mode) for mode in MODES] for row in rows],dtype=float)
    total = values.sum(axis=0)
    report = {"cards":len(rows)}
    pairs = [(r["smart"]["grade"],r["comprehensive"]["grade"]) for r in rows
             if all(r[m].get("grade") is not None for m in MODES)]
    report["agreement"] = {"same":sum(a==b for a,b in pairs), "both_numeric":len(pairs)}
    for i,mode in enumerate(MODES):
        results = {k:{"count":int(n),"denominator":int(d),"rate":float(n/d) if d else None}
                   for k,(n,d) in zip(METRICS,total[i])}
        results["medians"] = {k:float(np.median([r[mode][k] for r in rows])) for k in TIMINGS}
        results["missed_defects"] = results["recall"]["denominator"] - results["recall"]["count"]
        report[mode] = results
    # Resample physical cards, carrying both workflows and all defects together.
    rng = np.random.default_rng(712)
    differences = []
    for _ in range(2000):
        sample = rates(values[rng.integers(len(rows),size=len(rows))].sum(axis=0))
        differences.append(sample[0]-sample[1])
    gates = {}
    for key,margin in GATES.items():
        col = METRICS.index(key)
        delta = np.asarray(differences)[:,col]
        usable = np.isfinite(delta).all() and np.ptp(delta)>0
        upper = key=="false_tens"
        bound = float(np.quantile(delta,.95 if upper else .05)) if usable else None
        gates[key] = {"bound":bound,"margin":margin,"direction":"upper" if upper else "lower",
                      "passes":bound is not None and (bound<margin if upper else bound>margin)}
    report["paired_bounds"] = gates
    return report


def evaluate(rows):
    groups = {name:[] for name in MATERIALS}
    seen = set()
    for row in rows:
        if row.get("authorized") is not True or row.get("partition")!="holdout" or row.get("synthetic") is not False:
            raise ValueError("Only authorized physical holdout pairs are supported")
        key = row["physical_id"]
        if not isinstance(key,str) or not key.strip() or key in seen:
            raise ValueError("Missing or duplicate physical card")
        seen.add(key)
        if row["material"] not in groups:
            raise ValueError("Unknown material")
        groups[row["material"]].append(row)
    reports = {k:summarize(v) for k,v in groups.items() if v}
    return {"materials":reports,"missing":[k for k in groups if not groups[k]],
            "automatic_promotion":False,"calibration":"No calibrated grade probabilities supplied"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path)
    args=parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.pairs.read_text())),allow_nan=False,indent=2))
