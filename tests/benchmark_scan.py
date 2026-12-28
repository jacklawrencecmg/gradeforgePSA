"""Offline scan evaluation. Pass a local licensed JSONL manifest and an initialized catalog."""
import argparse
import json
from collections import defaultdict
from concurrent.futures import Future
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np

from gradeforge.cv.pipeline import analyze_side
from gradeforge.intelligence.catalog import Catalog
from gradeforge.intelligence.service import Intelligence
from gradeforge.smart_capture import scan_choices


def metrics(rows):
    known = [r for r in rows if r["expected"]]
    unknown = [r for r in rows if not r["expected"]]
    asserted = [r for r in rows if r["automatic"]]
    def rate(group, criterion):
        return sum(bool(criterion(r)) for r in group)/len(group) if group else None
    return dict(attempts=len(rows), known=len(known), unknown=len(unknown), automatic=len(asserted),
                errors=sum(r["error"] for r in rows),
                top_one=rate(known, lambda r:r["card"] in r["cards"][:1]),
                top_three=rate(known, lambda r:r["card"] in r["cards"][:3]),
                exact_printing=rate(known, lambda r:r["expected"] == r["automatic"]),
                false_identification=rate(asserted, lambda r:r["expected"] != r["automatic"]),
                unknown_abstention=rate(unknown, lambda r:not r["error"] and not r["automatic"]),
                latency_ms_p50_p95=np.percentile([r["ms"] for r in rows],[50,95]).tolist())


def evaluate(manifest, database):
    # This is a read-only benchmark against an already migrated catalog.
    service = Intelligence.__new__(Intelligence)
    service.catalog = Catalog(database)
    groups = defaultdict(list)
    seen = set()
    for line in manifest.read_text().splitlines():
        case = json.loads(line)
        if case["rights"] not in ("licensed", "consented", "synthetic") or case["physical_id"] in seen:
            raise ValueError("Each card requires authorization and one distinct physical ID")
        seen.add(case["physical_id"])
        expected = case["variant_id"]
        card = service.catalog.get(expected) if expected else {}
        if expected and (not card or card["catalog_version"] != service.catalog.version):
            raise ValueError("Unknown benchmark truth for this catalog version")
        jobs = {}
        for side in ("front", "back"):
            if side=="back" and not case.get(side):
                continue
            path = (manifest.parent / case[side]).resolve()
            if not path.is_relative_to(manifest.parent.resolve()):
                raise ValueError("Outside dataset")
            raw = path.read_bytes()
            if sha256(raw).hexdigest() != case[side+"_sha256"]:
                raise ValueError("Photo hash mismatch")
            row = dict(expected=expected,card=card.get("card_id"),cards=[],automatic=None,error=False)
            start = perf_counter()
            try:
                def primary(role, rect, quality, checks):
                    jobs[role] = Future()
                    jobs[role].set_result(service.inspect_primary(rect, quality, checks))
                view, _ = analyze_side(raw,side,on_primary=primary,preview_only=True)
                if not view.get("ok") or side not in jobs:
                    row["error"] = True
                else:
                    # identify consumes transient descriptors; copy for the next side.
                    copies = {}
                    for role, job in jobs.items():
                        text, info = job.result()
                        copies[role] = Future()
                        copies[role].set_result((text,dict(info)))
                    match = service.analyze(copies,"")
                    advice = scan_choices(match,service)
                    row["cards"] = advice["card_ids"]
                    if advice["identified"]:
                        row["automatic"] = match["identity"]["variant_id"]
            except Exception as error:
                row["error"] = True
                print(json.dumps({"error":type(error).__name__, "case":len(seen)}))
            row["ms"] = (perf_counter()-start)*1000
            groups[("front" if side=="front" else "incremental_reverse",case["rights"]+"/"+case["group"])].append(row)
    if not groups:
        raise ValueError("Empty benchmark")
    for (stage,group),rows in groups.items():
        print(json.dumps(dict(stage=stage,group=group,**metrics(rows))))
    return any(row["error"] for rows in groups.values() for row in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("database",type=Path)
    args = parser.parse_args()
    raise SystemExit(int(evaluate(args.manifest,args.database)))
