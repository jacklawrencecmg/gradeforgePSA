"""Assessment-local, face-relative evidence graph. Never grants grading eligibility."""
from uuid import uuid4

import numpy as np

from .cv.register import local_landmark_error
from .twin_defects import inventory, category_review

VERSION = "twin-1"
FACES = ("front", "back")


def _mapping(row, canvas):
    """Compose only a direct verified original -> view -> primary -> unit mapping."""
    primary = row.get("role") == "primary"
    witness = row.get("landmark_validation") or {}
    if not primary and not witness.get("verified"):
        return None
    try:
        w, h = canvas
        if min(w, h) <= 1:
            return None
        source = row.get("source_to_view")
        if source is None:
            # Only native, unrectified macro views share decoded pixel coordinates.
            if not row.get("footprint") or row.get("source_resolution") or not row["role"].startswith("macro"):
                return None
            source = np.eye(3)
        a = np.asarray(source, dtype=float)
        b = np.asarray(row["view_to_card"], dtype=float)
        if a.shape != (3, 3) or b.shape != (3, 3):
            return None
        matrix = np.diag([1/(w-1), 1/(h-1), 1]) @ b @ a
        if not np.isfinite(matrix).all() or np.linalg.matrix_rank(matrix) != 3:
            return None
        return matrix.tolist()
    except (KeyError, ValueError, TypeError, np.linalg.LinAlgError):
        return None


def original_point(row, canvas, u, v):
    """Map a normalized site back to decoded pixels only inside supported local evidence."""
    if not row.get("verified_evidence") or row.get("duplicate_of") or not (0 <= u <= 1 and 0 <= v <= 1):
        return None
    matrix = _mapping(row, canvas)
    size = row.get("source_resolution") or row.get("resolution")
    if matrix is None or not size:
        return None
    error = None
    if row["role"] != "primary":
        validation = row["landmark_validation"]
        if not validation.get("landmarks"):
            return None
        error = local_landmark_error(validation, [u*(canvas[0]-1), v*(canvas[1]-1), 0, 0])
        if error is None or not np.isfinite(error):
            return None
    x, y, z = np.linalg.solve(matrix, [u, v, 1])
    if not z or not (0 <= x/z < size[0] and 0 <= y/z < size[1]):
        return None
    return dict(pixel=[float(x/z), float(y/z)], local_registration_error_px=error)


def _take(obj, *keys):
    return {k: obj[k] for k in keys if k in obj}


def _face(result, face, observations):
    side = result.get(face) or {}
    detection = side.get("detection") or {}
    rows = [r for r in observations if r["side"] == face]
    base = next((r for r in rows if r["role"] == "primary" and r.get("verified_evidence")
                 and not r.get("duplicate_of") and side.get("ok")), None)
    canvas = detection.get("canvas") if base else None
    graph = []
    stack = (side.get("registration") or {}).get("lighting_stack") or {}
    for row in rows:
        node = _take(row, "container", "role", "sha256", "capture_method", "decoded", "slot",
                     "duplicate_of", "limitation", "verification", "quality_class", "measurement_counts")
        node["decoded_size"] = row.get("source_resolution") or row.get("resolution")
        verified = bool(row.get("verified_evidence") and not row.get("duplicate_of"))
        node["verified"] = verified
        node["to_unit"] = _mapping(row, canvas) if verified and canvas else None
        node["registration"] = _take(row.get("landmark_validation") or {}, "verified", "method",
                                     "p95_error_px", "coverage", "reason")
        node["optics"] = {key: entry["value"] for key, entry in (row.get("checks") or {}).items()
                          if key in ("laplacian_variance", "highlight_fraction", "shadow_fraction",
                                     "region_coverage") and entry.get("status") == "evaluated"
                          and entry.get("value") is not None}
        node["illumination"] = (stack.get("illumination") or {}).get(row["role"])
        graph.append(node)

    features = [f for f in result["analysis_confidence"]["features"] if f.get("side") == face]
    coverage = []
    for roi in (side.get("completeness") or {}).get("rois", []):
        region = roi["id"]
        linked = [f for f in features if f["id"] == face+"_"+region or
                  (region == "artwork_relief" and f["id"] in (face+"_linear_marks", face+"_dents"))]
        measured = [f["id"] for f in linked if f.get("execution_status") == "evaluated"]
        visible = roi.get("inspectable") == "yes"
        if measured:
            state = "assessed" if visible and len(measured) == len(linked) and not roi.get("outline_only") else "limited"
        else:
            state = "visible" if visible else "limited" if roi.get("inspectable") == "partial" else "unavailable"
        coverage.append(dict(region=region, status=state, measured=measured,
                             limitations=roi.get("reasons", []),
                             registered_details=[n["sha256"] for n in graph if n.get("slot") == region
                                                 and n["to_unit"] and n["registration"].get("verified")]))
    return dict(exterior_screen=side.get("exterior_screen"), geometry=dict(canvas=canvas, primary=base["sha256"] if base else None,
                              perimeter_only=bool(base)),
                observations=graph, coverage=coverage,
                centering=_take(side.get("centering") or {}, "measurable", "reason", "lr_split",
                                "tb_split", "uncertainty_pct", "reliable"),
                lighting=_take(stack, "images", "diversity_ok", "max_residual_px"),
                measurements=[_take(f, "id", "category", "execution_status", "assessment_scope",
                                    "grade_ceiling", "evidence") for f in features])


def _project_sites(defects, rows, faces):
    """Link only observed sites. A box center is a navigation aid, not a depth measurement."""
    index = {(r["side"], r["sha256"]): r for r in rows
             if r.get("verified_evidence") and not r.get("duplicate_of") and r.get("sha256")}
    for site in defects:
        site["original_sites"] = {}
        side = site["side"]
        canvas = faces[side]["geometry"]["canvas"]
        if not canvas or min(canvas) <= 1 or not site["box"]:
            continue
        x, y, w, h = site["box"]
        # Boxes use pixel edges relative to the canvas extent. Transforms
        # use centers numbered from zero through size minus one.
        u = ((x+w/2)*canvas[0]-.5)/(canvas[0]-1)
        v = ((y+h/2)*canvas[1]-.5)/(canvas[1]-1)
        for sha in site["sources"]:
            row = index.get((side, sha))
            point = original_point(row, canvas, u, v) if row else None
            if point is not None:
                site["original_sites"][sha] = point


def _decision(result):
    """Do not publish a provisional internal grade that failed the final evidence gate."""
    confidence = result.get("analysis_confidence") or {}
    decision = (result.get("gem") or {}).get("most_likely") or {}
    if confidence.get("grade_available") is not True:
        return dict(grade=None, basis=None, abstention_reason=decision.get("abstention_reason")
                    or confidence.get("grade_unavailable_reason") or "insufficient_evidence")
    return _take(decision, "grade", "basis", "abstention_reason")


def _review_screens(result):
    """Link screening evidence to verified original containers without clearing a review."""
    rows = result.get("photo_analysis", {}).get("photos", [])
    sources = {r.get("container"):r for r in rows if r.get("container") and r.get("verified_evidence")
               and r.get("sha256") and not r.get("duplicate_of")}
    records = []
    for f in result["analysis_confidence"]["features"]:
        if f.get("assessment_scope") != "human_review":
            continue
        screen = f.get("photo_screen") or {}
        slots = screen.get("sources") or []
        selected = [sources[s] for s in slots if s in sources]
        hashes = {row["sha256"] for row in selected}
        usable = bool(screen.get("observation") and slots and len(hashes) == len(slots)
                      and all(row["side"] == f["side"] or f["side"] == "both" for row in selected))
        if screen.get("method") == "finding_visibility":
            usable = usable and {r["side"] for r in selected} == set(FACES)
        elif screen.get("method") != "surface_stain":
            usable = (usable and len(hashes) >= 2 and any(r["role"]=="primary" for r in selected)
                      and all((r.get("landmark_validation") or {}).get("verified")
                              for r in selected if r["role"]!="primary"))
        records.append(dict(id=f["id"], label=f.get("name") or f["id"], side=f["side"],
                            status="screened" if usable else "unavailable",
                            observation=screen["observation"] if usable else None,
                            sources=slots if usable else [], review_required=True))
    return records


def rebuild(result):
    previous = result.get("digital_twin") or {}
    instance = previous.get("instance_id") or uuid4().hex
    info = result.get("identification") or {}
    card = info.get("identity") or {}
    rows = (result.get("photo_analysis") or {}).get("photos", [])
    faces = {face: _face(result, face, rows) for face in FACES}
    decision = result.get("gem") or {}
    defects = inventory(result, instance)
    _project_sites(defects, rows, faces)
    result["digital_twin"] = dict(
        version=VERSION, revision=previous.get("revision", 0)+1,
        instance_id=instance, assessment_id=previous.get("assessment_id"),
        engine=decision.get("engine_version"), standards=result.get("standards_version"),
        coordinates="face-relative, primary canvas, top left origin, x right, y down",
        catalog=_take(info, "status", "revision", "catalog_version", "requires_confirmation"),
        candidate=_take(card, "variant_id", "width_mm", "height_mm", "finish"),
        absolute_scale=None, sides=faces, defects=defects, category_review=category_review(defects),
        verified_originals=len({n["sha256"] for s in faces.values() for n in s["observations"]
                                if n["verified"] and n.get("sha256")}),
        completeness=_take(result.get("integrity") or {}, "outcome", "unresolved_count", "next_photo"),
        review_screens=_review_screens(result), grading=_decision(result))
