"""Side-local defect inventory. Reports detector observations, never changes grades.

A registered image of a region does not necessarily support a defect there.
Only explicit, valid detections count as positive observations. Human confirmation
refers to the review record, not authenticated physical ground truth.
"""
from collections import defaultdict
from math import isfinite
from uuid import NAMESPACE_URL, uuid5

from .findings import PHYSICAL
from .gem import reconcile_duplicate_findings
from .twin_measurements import category_review as category_review, explain, image_geometry, scope

VERSION = "defect-inventory-2"


def _box(box, canvas):
    if not (isinstance(box, (list, tuple)) and len(box) == 4
            and isinstance(canvas, (list, tuple)) and len(canvas) == 2):
        return None
    if not all(type(v) in (int, float) and isfinite(v) for v in (*box, *canvas)):
        return None
    x, y, w, h = box
    width, height = canvas
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
        return None
    return [x / width, y / height, w / width, h / height]


def _observations(group, roles):
    present, absent = set(), set()
    for f in group:
        for obs in (f.get("support") or {}).get("per_image", []):
            sha = roles.get(obs.get("role"))
            if not sha or obs.get("valid") is not True:
                continue
            if obs.get("present") is True:
                present.add(sha)
            elif obs.get("present") is False:
                absent.add(sha)
    return sorted(present), sorted(absent)


def _state(f, box, primary, sources, stack):
    cls = f.get("classification", "")
    if f.get("status") == "rejected":
        return "rejected"
    if f.get("status") == "confirmed":
        return "confirmed" if f.get("review") else "unresolved"
    if cls.startswith("artifact_") or f.get("category") == "glare_region":
        return "rejected"
    if not box or not primary or cls == "indeterminate_resolution":
        return "not_assessable"
    if cls in PHYSICAL:
        if (len(sources) >= 2 and stack.get("diversity_ok") is True
                and (f.get("resolvability") or {}).get("at_resolution_limit") is False):
            return "probable"
        return "suspected"
    return "suspected" if cls == "geometry_measurement" else "unresolved"


def inventory(result, instance_id):
    """Rebuild from the current report on review. Keys are stable within an assessment."""
    rows = (result.get("photo_analysis") or {}).get("photos", [])
    impacts = defaultdict(list)
    for item in (result.get("gem") or {}).get("characteristics", []):
        for fid in item.get("findings", []):
            impacts[fid].append({"characteristic": item["id"], "impact": item.get("impact")})
    records = []
    for side in ("front", "back"):
        face = result.get(side) or {}
        canvas = (face.get("detection") or {}).get("canvas") if face.get("ok") else None
        stack = (face.get("registration") or {}).get("lighting_stack") or {}
        roles = {r["role"]: r["sha256"] for r in rows if r.get("side") == side
                 and r.get("verified_evidence") is True and not r.get("duplicate_of")
                 and r.get("sha256") and r.get("role")}
        findings = {f["id"]: f for f in face.get("findings", [])
                    if f.get("id") and f.get("side") == side}
        # Use the grade engine's exact duplicate semantics, never proximity alone.
        # Unlocalizable boxes cannot be used to collapse observations.
        local = [f for f in findings.values() if _box(f.get("box"), canvas)]
        local.sort(key=lambda f: f["id"])
        _, aliases = reconcile_duplicate_findings(local)
        repeats = {fid for ids in aliases.values() for fid in ids}
        sites = defaultdict(list)
        for fid, f in findings.items():
            if fid in repeats:
                continue
            ids = [fid, *aliases.get(fid, [])]
            group = [findings[i] for i in ids]
            box = _box(f.get("box"), canvas)
            sources, absent = _observations(group, roles)
            # Combining correlated detectors cannot upgrade the original class.
            states = {_state(g, box, roles.get("primary"), _observations([g], roles)[0], stack)
                      for g in group}
            state = states.pop() if len(states) == 1 else "unresolved"
            distances = None
            if box:
                x, y, width, height = box
                distances = dict(left=x, top=y, right=max(0., 1-x-width), bottom=max(0., 1-y-height))
            # Preserve empirical intervals separately from physical severity.
            # No scale or independent annotations establish absolute severity.
            reviewed = state == "confirmed" and not any(
                g.get("severity_interval") or g.get("registration_uncertainty_unavailable")
                for g in group)
            sev = f.get("severity")
            reviewed = bool(reviewed and box and roles.get("primary") and sev in ("minor", "moderate")
                            and all((g.get("resolvability") or {}).get("at_resolution_limit") is False
                                    and g.get("classification") != "indeterminate_resolution" for g in group))
            geometry = image_geometry(f, face.get("detection"), box, roles.get("primary"))
            record = dict(
                version=VERSION, id=uuid5(NAMESPACE_URL, f"ggiq/{instance_id}/{side}/{fid}").hex,
                finding_id=fid, aliases=ids[1:], side=side, target=f.get("target"),
                category=f.get("category"), box=box, status=state, review_status=f.get("status"),
                detector_classification=f.get("classification"), detector_severity=sev,
                severity=sev if reviewed else "unresolved",
                box_boundary_clearance_normalized=distances,
                severity_basis="reviewed_finding" if reviewed else "unresolved",
                severity_level=None, physical_dimensions=None, geometry_evidence=geometry,
                registration_uncertainty_unavailable=any(g.get("registration_uncertainty_unavailable") for g in group),
                measurement_scope=scope(geometry),
                severity_intervals=[g["severity_interval"] for g in group if g.get("severity_interval")],
                nominal_registration_intervals=f.get("measurement_intervals") or {},
                detectors=[g.get("detector") for g in group if g.get("detector")],
                sources=sources, not_seen_in=absent, primary_context=roles.get("primary"),
                alternative_explanations=list(dict.fromkeys(
                    reason for g in group for reason in g.get("classification_reasons", []))),
                grade_impacts=[impact for i in ids for impact in impacts[i]],
                conflicts=[])
            records.append(record)
            if box:
                sites[(f.get("category"), f.get("target"), tuple(box))].append(record)
        for site in sites.values():
            accepted = [r for r in site if r["status"] in ("probable", "confirmed", "suspected")]
            rejected = [r for r in site if r["status"] == "rejected"]
            if accepted and rejected:
                for row in accepted + rejected:
                    row["conflicts"] = [other["finding_id"] for other in
                                        (accepted if row["status"] == "rejected" else rejected)]
                    row.update(status="contradicted", severity="unresolved", severity_basis="conflict")
            # A disagreement about severity on an identical site survives
            # semantic deduplication and must not resolve to the higher label.
            reviewed_site = [r for r in site if r["status"] == "confirmed"]
            if len({r["severity"] for r in reviewed_site}) > 1:
                for row in reviewed_site:
                    row["conflicts"] = [other["finding_id"] for other in reviewed_site if other is not row]
                    row.update(status="contradicted", severity="unresolved", severity_basis="conflict")
    for row in records:
        row["severity_rationale"] = explain(row)
    return records
