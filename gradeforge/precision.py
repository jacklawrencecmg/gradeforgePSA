"""Versioned review evidence. Optical matches never vote in grade or probability."""
from collections import Counter
from datetime import datetime, timezone

import cv2
import numpy as np

from . import __version__
from .cv.precision import EXTRA, GEOMETRY, VERSION
from .cv.view_analysis import CHECKS
from .confidence import _photo_quality


def registry():
    for key,(unit,lo,hi,method) in EXTRA.items():
        geometry = key in GEOMETRY
        yield dict(id=key, name=key.replace("_"," ").title(), version=VERSION,
                   category="geometry" if geometry else "optical texture",
                   required="detected full card and measurable borders for border metrics" if geometry
                   else "verified card region with unclipped neighbourhoods",
                   source="gradeforge.cv.precision."+("geometry" if geometry else "texture"),
                   method=method, unit=unit, bounds=[lo,hi], profiles="all, descriptive only",
                   confidence="uncalibrated", missing="abstain", grade_effect=None,
                   validation="synthetic controls only", tests="tests/test_precision.py")


def quality(row):
    if row.get("status")!="evaluated":
        return "Unusable", None
    score=_photo_quality(row)
    # Evidence triage only. Missing registration isn't an image quality defect.
    return ("Excellent" if score>=.85 else "Acceptable" if score>=.65 else "Marginal"), round(score,3)


def project(box, size, transform):
    x,y,w,h=box
    pts=np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h]],float)*size
    mapped=cv2.perspectiveTransform(pts[None],transform)[0]
    if not np.isfinite(mapped).all():
        return None
    low,high=mapped.min(0),mapped.max(0)
    if np.any(high<=low):
        return None
    return np.r_[low,high-low]


def overlap(a,b):
    common=max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))*max(
        0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))
    return common/(a[2]*a[3]+b[2]*b[3]-common)


def reconcile_physical_observations(observations):
    """Advisory association only. Unknown error bounds never authorize merging."""
    groups, ambiguous, excluded = [], [], []
    for obs in observations:
        try:
            box = np.asarray(obs["box_px"], float)
            error = float(obs["registration_error_px"])
            matrix = np.asarray(obs["transform"], float)
            if (obs.get("registration_verified") is not True or not obs.get("sha256")
                    or matrix.shape != (3,3) or not np.isfinite(matrix).all()
                    or np.linalg.matrix_rank(matrix) != 3 or box.shape != (4,)
                    or not np.isfinite(box).all() or min(box[2:]) <= 0
                    or not np.isfinite(error) or error < 0):
                raise ValueError("unverified geometry")
        except (KeyError, ValueError, TypeError, np.linalg.LinAlgError):
            excluded.append(obs)
            continue
        plausible = []
        for group in groups:
            anchor = group["anchor"]
            if obs["side"] != anchor["side"] or obs["shape"] != anchor["shape"]:
                continue
            if any(o["sha256"] == obs["sha256"] for o in group["observations"]):
                continue
            a = np.asarray(anchor["box_px"], float)
            bound = error + float(anchor["registration_error_px"])
            # Require strong overlap even after accounting for positional error.
            if bound > .25 * min(*box[2:], *a[2:]):
                continue
            scores = [overlap(a, box + np.array([dx,dy,0,0]))
                      for dx in (-bound,0,bound) for dy in (-bound,0,bound)]
            if max(scores) >= .5:
                plausible.append((group,min(scores)))
        if len(plausible) == 1 and plausible[0][1] >= .5:
            plausible[0][0]["observations"].append(obs)
        else:
            if plausible:
                ambiguous.append({"observation":obs,"possible_sites":[g["id"] for g,_ in plausible]})
            groups.append({"id":len(groups)+1,"anchor":obs,"observations":[obs]})
    return {"groups":groups,"ambiguous":ambiguous,"excluded":excluded,"grade_effect":None}


def reconcile_registered_condition(side, rows, registrations):
    """Project independently detected full-view candidates using accepted registration."""
    registered = {r["role"]:r for r in registrations if r.get("ok") is True}
    observations = []
    for row in rows:
        if row.get("side") != side or not row.get("usable") or row.get("duplicate_of"):
            continue
        role = row["role"]
        reg = registered.get(role, {})
        if role != "primary" and reg.get("sha256") != row.get("sha256"):
            continue
        error = 0.0 if role == "primary" else reg.get("residual_shift_px")
        if error is None:
            continue
        try:
            matrix = np.asarray(row["view_to_card"], float)
            if matrix.shape != (3,3) or not np.isfinite(matrix).all() or np.linalg.matrix_rank(matrix)!=3:
                continue
            for index, candidate in enumerate(row.get("independent_condition",{}).get("candidates",[])):
                if not candidate.get("classification","").startswith("physical"):
                    continue
                box = project(candidate["box"], (1., 1.), matrix)
                if box is None:
                    continue
                if role != "primary":
                    from .cv.register import local_landmark_error
                    local_error = local_landmark_error(row.get("landmark_validation", {}), box)
                    if local_error is None:
                        continue
                    error = max(float(reg["residual_shift_px"]), local_error)
                category = candidate["category"]
                shape = "linear" if category in ("surface_linear_mark","surface_relief_line") else category
                observations.append(dict(side=side,role=role,sha256=row["sha256"],
                    observation_id=role+":"+str(index),box_px=list(box),shape=shape,
                    registration_verified=True,registration_error_px=error,
                    transform=matrix.tolist(),classification=candidate["classification"]))
        except (KeyError,ValueError,TypeError,cv2.error,np.linalg.LinAlgError):
            continue
    return reconcile_physical_observations(observations)


def fuse(side, rows):
    """Conservative greedy matching to an immutable anchor, never across sides."""
    groups=[]
    seen=set()
    # Anchor to the strongest verified view. Unregistered observations remain
    # local, and a chain of overlapping boxes cannot move the anchor.
    ordered = sorted(rows, key=lambda r: (-(r.get("quality_index") or 0), r["role"] != "primary"))
    for row in ordered:
        if (not row.get("usable") or row.get("region_verified") is False or row.get("duplicate_of") or row["sha256"] in seen
                or row.get("side")!=side or "view_to_card" not in row):
            continue
        seen.add(row["sha256"])
        try:
            matrix=np.asarray(row["view_to_card"],float)
            source=np.linalg.inv(np.asarray(row.get("source_to_view",np.eye(3)),float))
            if matrix.shape != (3,3) or not np.isfinite(matrix).all() or not np.isfinite(source).all():
                continue
        except (ValueError, TypeError, np.linalg.LinAlgError):
            continue
        for candidate in row.get("local_inspection",{}).get("candidates",[]):
            box=candidate["box_normalized"]
            canonical=project(box,row["resolution"],matrix)
            original=project(box,row["resolution"],source)
            if canonical is None or original is None:
                continue
            shape="linear" if candidate["linear_shape"] else "spot"
            kind=candidate["kind"]+" "+shape
            matches=[(overlap(canonical,g["box_px"]),i) for i,g in enumerate(groups)
                     if g["signal"]==kind and row["role"] not in g["views"]]
            # Ambiguous correspondence cannot confirm either nearby signal.
            plausible = [(iou, i) for iou, i in matches if iou >= .4]
            if len(plausible) > 1:
                continue
            iou, index = plausible[0] if plausible else (0, None)
            if index is None:
                group=dict(id=f"{side}-{len(groups)+1}",side=side,signal=kind,
                           box_px=canonical.round(3).tolist(),views={},
                           severity="uncertain",grade_effect=None)
                groups.append(group)
            else:
                group=groups[index]
            group["views"][row["role"]]=dict(source_box_px=original.round(2).tolist(),
                box_normalized=box,response=candidate["response"],quality=row["quality_index"],
                anchor_iou=round(iou,3) if iou>=.4 else None)
    repeated=[g for g in groups if len(g["views"])>1]
    for g in repeated:
        g["best_view"]=max(g["views"],key=lambda role:g["views"][role]["quality"] or 0)
    return sorted(repeated,key=lambda g:-len(g["views"]))


def alternative_regions(rows):
    """Index verified alternative observations, without promoting optical signals to defects."""
    regions = {}
    seen = set()
    for row in rows:
        if not row.get("usable") or row.get("duplicate_of") or row.get("region_verified") is False:
            continue
        if not row.get("sha256") or row["sha256"] in seen or not row.get("view_to_card"):
            continue
        seen.add(row["sha256"])
        for key, check in row.get("checks", {}).items():
            if check.get("status") != "evaluated" or check.get("value") is None:
                continue
            group = regions.setdefault(row["side"] + ":" + key, [])
            group.append(dict(role=row["role"], slot=row.get("slot"), sha256=row["sha256"],
                              quality=row.get("quality_index"), value=check["value"]))
    return {key: sorted(items, key=lambda x: -(x["quality"] or 0)) for key, items in regions.items()}



def summarize(result):
    rows=result["photo_analysis"]["photos"]
    measured=set()
    counts=Counter()
    for row in rows:
        row["quality_class"],row["quality_index"]=quality(row)
        checks=row.setdefault("diagnostics",{})
        for key in EXTRA:
            if key not in checks:
                checks[key]={"status":"not_applicable" if key in GEOMETRY and row.get("slot")
                             else "insufficient_evidence"}
            status=checks[key]["status"]
            counts[status]+=1
            if status=="measured":
                measured.add(key)
    repeated=[]
    failures=[]
    for side in ("front","back"):
        try:
            repeated.extend(fuse(side,rows))
        except (KeyError,ValueError,TypeError,cv2.error,np.linalg.LinAlgError,ArithmeticError):
            failures.append(side)
    catalog=(result.get("identification") or {}).get("catalog_version")
    return dict(schema=VERSION,fusion_version="quality-anchor-2",engine=__version__,created=datetime.now(timezone.utc).isoformat(),
                catalog=catalog,standards=result.get("standards_version"),
                rules=result["assessment"].get("model_version"),profile_version=VERSION,
                checks=len(CHECKS),additional_checks=len(EXTRA),measured=len(measured),
                diagnostic_counts=dict(counts),matched_signals=repeated,failed_sides=failures,
                alternative_region_evidence=alternative_regions(rows),
                coordinate_space="rectified card pixels and EXIF-oriented source pixels, x y width height",
                distribution=None,calibration=None,
                limitation="Repeated contrast can be print, reflections or wear. No grade deduction or PSA probability is inferred.")
