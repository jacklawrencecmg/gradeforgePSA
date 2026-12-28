"""Read GitHub artifact manifests and adjacent <id>.zip files without extraction."""
import hashlib
import json
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from tests.benchmark_perimeter import accuracy_gate, detector_failed


def perimeter(rows):
    cases = [r for r in rows if "expected" in r]
    positives = sum(r["expected"] for r in cases)
    fa = sum(bool(r["accepted"]) and not r["expected"] for r in cases)
    fr = sum(r["expected"] and not r["accepted"] for r in cases)
    errors = [abs(x) for r in cases for x in (r["errors_mm"] or [])]
    unique = {(r["case"], r["seed"], r["slot"]) for r in cases}
    exceptions = sum(bool(detector_failed(r) or r.get("runtime_error") or r.get("exception") or r.get("error")) for r in rows)
    stats = dict(attempts=len(cases), unique=len(unique), exceptions=exceptions,
                 positive=positives, false_accept=fa, false_reject=fr, samples=len(errors))
    if errors:
        stats.update(mean=float(np.mean(errors)), p95=float(np.percentile(errors, 95)), max=max(errors))
    stats["passed"] = bool(accuracy_gate(cases)["passed"] and len(cases) == len(unique) == 160 and not exceptions and
                           0 < positives < len(cases) and not fa and fr / positives <= .05
                           and errors and stats["mean"] <= .15 and stats["p95"] <= .25
                           and stats["max"] <= .50)
    return stats


def audit(folder, meta):
    path = folder / f"{meta['id']}.zip"
    if (path.stat().st_size != meta["size_in_bytes"] or
            "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() != meta["digest"]):
        raise ValueError(f"Artifact mismatch {meta['id']}")
    result = dict(id=meta["id"], name=meta["name"], head=meta["workflow_run"]["head_sha"],
                  digest=meta["digest"], files={})
    with zipfile.ZipFile(path) as z:
        if z.testzip() or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError(f"Invalid archive {meta['id']}")
        for name in z.namelist():
            if name.endswith(".xml"):
                tests = list(ET.fromstring(z.read(name)).iter("testcase"))
                item = dict(tests=len(tests))
                for tag in ("failure", "error", "skipped"):
                    item[tag] = [t.attrib["name"] for t in tests if t.find(tag) is not None]
            elif name.endswith(".jsonl"):
                rows, invalid = [], []
                with z.open(name) as stream:
                    for number, line in enumerate(stream, 1):
                        try:
                            rows.append(json.loads(line))
                        except ValueError:
                            invalid.append(number)
                item = dict(records=len(rows), invalid=invalid)
                if name.endswith("perimeter-acceptance.jsonl"):
                    item.update(perimeter(rows))
                    if invalid or len(rows) != 161:
                        item["passed"] = False
                if name.endswith("completion-benchmark.jsonl"):
                    item["cases"] = [{k: r[k] for k in ("photos", "seconds", "grade_available", "outcome")}
                                     for r in rows if "case" in r]
            elif name.endswith((".sha", "checkout-sha.txt")):
                item = z.read(name).decode().strip()
            else:
                continue
            result["files"][name] = item
    return result


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        path = Path(arg)
        manifest = json.loads(path.read_text())
        artifacts = manifest.get("artifacts", [manifest])
        if len(artifacts) != manifest.get("total_count", 1):
            raise ValueError("Incomplete artifact listing")
        for meta in artifacts:
            print(json.dumps(dict(run=path.stem, **audit(path.parent, meta)), allow_nan=False))
