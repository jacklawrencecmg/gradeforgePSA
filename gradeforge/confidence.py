"""Deterministic, uncalibrated photographic analysis confidence (not PSA odds)."""
from __future__ import annotations

import math
from collections import defaultdict

VERSION = "evidence-confidence-1.4"
WEIGHTS = {
    "image_quality": 25, "photo_completeness": 15, "feature_completion": 20,
    "measurement_reliability": 15, "cross_image_consistency": 15,
    "defect_detection_reliability": 10,
}
LABELS = {
    "image_quality": "Image quality, resolution and clarity",
    "photo_completeness": "Required photo completeness",
    "feature_completion": "Analytical feature completion",
    "measurement_reliability": "Measurement reliability",
    "cross_image_consistency": "Cross-image consistency",
    "defect_detection_reliability": "Defect detection reliability",
}
SIDES = ("front", "back")
REQUIRED_CORNERS = ("corner_tl", "corner_tr", "corner_bl", "corner_br")


def unit(value, default=0.0):
    try:
        n = float(value)
        return min(1., max(0., n)) if math.isfinite(n) else default
    except (TypeError, ValueError):
        return default


def number(value, default=0.0):
    try:
        n = float(value)
        return n if math.isfinite(n) else default
    except (TypeError, ValueError):
        return default


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.


def pct(value):
    return round(unit(value) * 100, 1)


def classify(score):
    return next(label for threshold, label in (
        (95, "Exceptional Confidence"), (90, "Very High Confidence"),
        (80, "High Confidence"), (70, "Moderate Confidence"),
        (60, "Low Confidence"), (0, "Insufficient Confidence")
    ) if score >= threshold)


def _clipping(glare):
    fraction = glare.get("clipped_fraction")
    if isinstance(fraction, (float, int)) and not isinstance(fraction, bool) and 0 <= fraction <= 1:
        return fraction
    return None


def _quality(side):
    if not side.get("ok"):
        return 0.
    q = side.get("quality") or {}
    glare = (side.get("surface") or {}).get("glare") or {}
    clipped = _clipping(glare)
    # Smooth, monotone evidence metrics; no card-condition or projected-grade inputs.
    return mean((
        unit(number(q.get("card_width_px")) / 1200),
        unit(number(q.get("sharpness_var")) / 40),
        unit(1 - number(q.get("perspective_skew"), 1) / .15),
        0. if glare.get("border_overexposed") or clipped is None else unit(1 - clipped / .20),
        mean(bool(v) for v in (q.get("sufficient_for") or {}).values()),
    ))


def _measurement(side):
    c = side.get("centering") or {}
    if not side.get("ok") or not c.get("measurable"):
        return 0.
    return unit(1 - number(c.get("uncertainty_pct"), 5) / 5) * (1. if c.get("reliable") else .5)


def _measured(view, key, default=None):
    item = view.get("checks", {}).get(key, {})
    if item.get("status") != "evaluated":
        return default
    return number(item.get("value"), default)


def _photo_quality(view):
    width, height = view.get("source_resolution") or view.get("resolution") or (0, 0)
    return mean((
        unit(min(width, height) / 1200),
        unit(_measured(view, "laplacian_variance", 0.) / 40),
        unit(1 - _measured(view, "highlight_fraction", 1.) / .2),
        unit(1 - _measured(view, "shadow_fraction", 1.) / .5),
    ))


def _agreement(meta, view, primary, diversity):
    """Only measured correspondences can corroborate the primary photograph."""
    fit = unit(meta.get("cc", meta.get("inlier_ratio")))
    residual = unit(1 - number(meta.get("residual_shift_px"), 5.) / 5.)
    if not view:  # Older saved reports have registration metadata but no pixel ledger.
        return fit * residual
    optical = mean(unit(_measured(view, key)) for key in ("registered_ssim", "registered_gradient_agreement"))
    repeatability = []
    for axis in ("centering_horizontal", "centering_vertical"):
        a, b = _measured(primary, axis), _measured(view, axis)
        if a is not None and b is not None:
            tolerance = sum(_measured(v, "centering_uncertainty", 0.) for v in (primary, view))
            repeatability.append(unit(1 - max(0., abs(a - b) - tolerance) / 5.))
    # Aligned but near-identical lighting supplies no additional relief evidence.
    native_scale = unit(meta.get("scale", 1.))
    return fit * residual * optical * (mean(repeatability) if repeatability else 1.) * diversity * native_scale


def _photo_evidence(sides, views):
    """Resolve identity, eligibility and agreement once for all confidence factors."""
    by_role = {(v["side"], v["role"]): v for v in views}
    evidence = {}
    seen = set()

    def add(name, role, meta, eligible, diversity=1.):
        view = by_role.get((name, role), {})
        digest = view.get("sha256") or meta.get("sha256") or meta.get("source_sha256")
        duplicate = bool(view.get("duplicate_of") or (digest and digest in seen))
        if digest:
            seen.add(digest)
        used = bool(eligible and not duplicate and (not views or (
            view.get("usable") and view.get("status") == "evaluated" and view.get("region_verified"))))
        if duplicate:
            reason = "Duplicate photograph"
        elif used:
            reason = "Usable evidence"
        elif meta.get("reason"):
            reason = meta["reason"]
        elif not sides.get(name, {}).get("ok"):
            reason = "A verified full-card reference is missing for this side."
        elif view.get("requests"):
            reason = view["requests"][0]
        elif view and not view.get("region_verified"):
            reason = "The intended region could not be verified."
        else:
            reason = "Missing or unusable photograph"
        photo = {"side": name, "role": role, "slot": meta.get("slot"), "usable": used, "reason": reason}
        photo["container"] = view.get("container")
        if role != "primary":
            agreement = _agreement(meta, view, by_role.get((name, "primary"), {}), diversity) if used else 0.
            photo["agreement"] = pct(agreement)
        evidence[name, role] = photo
        return used

    for name, side in sides.items():
        det = side.get("detection") or {}
        if not add(name, "primary", {**det, "reason": side.get("reason")}, side.get("ok")):
            # Do not credit a duplicate/missing primary through ROI or feature scores.
            sides[name] = {**side, "ok": False}
    for name, side in sides.items():
        reg = side.get("registration") or {}
        diverse = (reg.get("lighting_stack") or {}).get("diversity_ok")
        for i, light in enumerate(reg.get("lighting") or []):
            # A full close-up can supply a lighting comparison. It remains
            # one original macro, never an additional numbered exposure.
            if str(light.get("role", "")).startswith("macro"):
                continue
            add(name, f"light{i+1}", light, side.get("ok") and light.get("ok"), .5 if diverse is False else 1.)
        recovered = {light["role"] for light in reg.get("lighting", [])
                     if light.get("ok") and light.get("source") in ("registered_interior", "full_card_closeup")
                     and light.get("role") and diverse and (side.get("surface") or {}).get("artwork_relief_assessed")}
        for i, macro in enumerate(reg.get("macros") or []):
            add(name, f"macro{i+1}", macro,
                side.get("ok") and macro.get("registered") and macro.get("slot_valid", True))
            if f"macro{i+1}" in recovered:
                evidence[name, f"macro{i+1}"]["lighting_comparison"] = True
    return evidence


def _required_photo_evidence(evidence):
    rows = []

    def add(label, photo):
        rows.append({"photo": label, "usable": bool(photo.get("usable")),
                     "reason": photo.get("reason", "Missing photograph")})

    for name in SIDES:
        title = name.capitalize()
        add(title + " Full", evidence[name, "primary"])
        macros = [p for (side, role), p in evidence.items() if side == name and role.startswith("macro")]
        for slot in (None, *REQUIRED_CORNERS):
            label = slot.replace("_", " ").upper() if slot else "Close-up"
            match = next((m for m in macros if m["slot"] == slot), {})
            add(title + " " + label, match)
    first = evidence.get(("front", "light1"), {})
    add("Angled Photo 1", {} if first.get("container") == "angled_2" else first)
    return rows


def _feature(c, sides, finding_index):
    side = sides.get(c.get("side"), {})
    quality = _quality(side) if side else mean(_quality(s) for s in sides.values())
    group = c.get("group") or "other"
    available = not c.get("human_required") and c.get("impact") != "open" and c.get("status") not in (
        "not_assessable", "limited", "failed", "not_measurable", None)
    reasons = list(c.get("notes") or [])
    # IDs in legacy records can repeat on the opposite face. Eye appeal
    # spans both faces, but each face-local finding is still counted once.
    faces = SIDES if c.get("side") == "both" else (c.get("side"),)
    findings = [finding_index[face, fid] for fid in dict.fromkeys(c.get("findings", []))
                for face in faces if (face, fid) in finding_index]
    outline_key = {"corners": "radius_mm", "edges": "roughness_rms_mm"}.get(group)
    value = (c.get("detail") or {}).get(outline_key) if outline_key else None
    has_outline = (side.get("ok") and isinstance(value, (int, float))
                   and not isinstance(value, bool) and math.isfinite(value) and value >= 0)
    roi = c.get("roi_state")
    reliability = _measurement(side) if group == "centering" else quality
    if c.get("side") in SIDES and not side.get("ok"):
        available = False
        reasons.append("No distinct usable primary image for this side.")
    if roi == "partial":
        reliability *= .5
        reasons.append("Only partial region coverage.")
    if roi == "no":
        available = False
        reasons.append("Region cannot be inspected.")
    if c.get("human_required"):
        reasons.append("Human inspection is required for this characteristic.")
    if available:
        scope = "evaluated"
    elif c.get("human_required"):
        scope = "human_review"
    elif findings or has_outline or roi == "partial" or c.get("status") in ("limited", "unresolved"):
        scope = "partial"
    else:
        scope = "unable_to_assess"
        reasons.append("Unable to assess reliably using the available photographs.")
    # Unresolved candidates reduce confidence, not the severity of confirmed defects.
    if any(str(f.get("classification", "")).startswith("indeterminate") for f in findings):
        reliability *= .5
        reasons.append("One or more findings cannot be separated from artifacts.")
    if quality < 1:
        reasons.extend((side.get("quality") or {}).get("issues", []))
    return {
        "id": c.get("id"), "name": c.get("label") or c.get("id"), "category": group,
        "side": c.get("side"), "result": c.get("observed"), "execution_status": "evaluated" if available else "unable_to_assess",
        "assessment_scope": scope,
        "confidence": pct(reliability) if available else 0.,
        # A ceiling is not an independently measured condition score.
        "condition_score": None, "grade_ceiling": c.get("grade_cap") if available else None,
        "measurement": c.get("detail") if available or (scope == "partial" and has_outline) else None,
        "imperfections": [{"id": f.get("id"), "side": f["side"], "severity": f.get("severity"),
                           "classification": f.get("classification"), "measurement": f.get("measurements"),
                           "evidence": f.get("evidence")} for f in findings],
        "evidence": {"side": c.get("side"), "primary_sha256": (side.get("detection") or {}).get("source_sha256"),
                     "finding_ids": c.get("findings", [])},
        "deductions": list(dict.fromkeys(reasons)),
    }


ADAPTIVE_REGIONS = (*REQUIRED_CORNERS, "edge_top", "edge_bottom", "edge_left", "edge_right",
                    "centering", "border_surface", "artwork_relief")


def adaptive_gaps(sides, evidence):
    """Alternative support requires measured regions and independent lighting on both faces."""
    gaps = []
    for name, side in sides.items():
        regions = {r["id"]: r for r in (side.get("completeness") or {}).get("rois", [])}
        quality = side.get("quality") or {}
        if (not evidence.get((name, "primary"), {}).get("usable") or
                quality.get("sharpness_var", 0) < 20 or quality.get("perspective_skew", 1) > .08):
            gaps.append(name + " full photo")
        if not any(s == name and (role.startswith("light") or p.get("lighting_comparison")) and p["usable"]
                   for (s, role), p in evidence.items()):
            gaps.append(name + " lighting")
        for key in ADAPTIVE_REGIONS:
            region = regions.get(key, {})
            if region.get("inspectable") != "yes" or region.get("outline_only"):
                gaps.append(name + " " + key.replace("_", " "))
    return gaps


def _screen_review_features(features, views, evidence, sides):
    """Attach measured signs to review questions without changing grade inputs."""
    checks = {
        "finish": ("surface_gloss_variation", "Uneven reflection across lighting angles"),
        "stains": ("surface_stain", "Stain-like marks on the visible border"),
        "manufacturing": ("surface_periodic_banding", "Repeating bands under different lighting"),
        "print_lines": ("surface_relief_line", "Linear marks under different lighting"),
    }
    primaries = {v["side"]: v for v in views if v.get("role") == "primary"
                 and evidence.get((v["side"], "primary"), {}).get("usable")}
    for feature in features:
        if feature["assessment_scope"] != "human_review":
            continue
        if feature["id"] == "eye_appeal":
            # Existing visibility heuristic uses deduplicated findings. Never
            # infer an absence of blemishes from missing detector coverage.
            if all(name in primaries for name in SIDES) and any(
                    f["category"] == "centering" and f["execution_status"] == "evaluated"
                    for f in features):
                feature["photo_screen"] = dict(
                    observation=feature["result"], sources=[primaries[s].get("container") for s in SIDES],
                    method="finding_visibility")
            continue
        side = feature["side"]
        kind = (feature["id"] or "").partition("_")[2]
        if side not in primaries or kind not in checks:
            continue
        key, label = checks[kind]
        view = primaries[side]
        item = view.get("checks", {}).get(key, {})
        count = _measured(view, key)
        if count is None or count < 0 or not float(count).is_integer():
            continue
        roles = item.get("compared_views") or ["primary"]
        if kind != "stains":
            stack = (sides[side].get("registration") or {}).get("lighting_stack") or {}
            if not stack.get("diversity_ok") or len(set(roles)) < 2:
                continue
        if "primary" not in roles or not all(evidence.get((side, r), {}).get("usable") for r in roles):
            continue
        feature["photo_screen"] = dict(
            method=key, candidates=int(count),
            observation=f"{label} — {int(count)} candidates for review." if count else
                        f"{label} — none flagged in the inspected area.",
            sources=[evidence[side, r].get("container") for r in roles])


def calculate_confidence(result):
    sides = {name: result.get(name) or {} for name in SIDES}
    views = (result.get("photo_analysis") or {}).get("photos", [])
    evidence = _photo_evidence(sides, views)
    gem = result.get("gem") or {}
    indexed = {(face, f["id"]): dict(f, side=face)
               for face, side in sides.items() if side.get("ok")
               for f in side.get("findings", [])
               if f.get("id") and f.get("status") != "rejected" and f.get("side", face) == face}
    features = [_feature(c, sides, indexed) for c in gem.get("characteristics", [])]
    _screen_review_features(features, views, evidence, sides)
    completed = [f for f in features if f["execution_status"] == "evaluated"]
    # Photo statistics and card detection alone are not condition assessments.
    # Keep the sides separate so a usable back cannot stand in for a failed front.
    assessed_sides = sorted({f["side"] for f in completed if f["side"] in SIDES and
                             f["category"] in ("centering", "corners", "edges", "surface", "print")})
    required = _required_photo_evidence(evidence)
    smart = result.get("requested_mode") == "smart"
    gaps = adaptive_gaps(sides, evidence) if smart else []
    # Required captures already have explicit coverage penalties. Exclude
    # rejected optional extras from the agreement and quality denominators.
    def relevant(p):
        return (p["usable"] or p["role"] == "primary"
                or (p["side"] == "front" and p["role"] == "light1")
                or (p["role"].startswith("macro") and p["slot"] in (None, *REQUIRED_CORNERS)))

    consistency = mean(mean(p["agreement"] / 100 for p in evidence.values()
                            if p["side"] == side and "agreement" in p and relevant(p)) for side in SIDES)
    # Region inspectability measures the ability to detect defects, independent of actual defect count.
    defect = mean(
        mean(0. if r.get("outline_only") else {"yes": 1., "partial": .5, "no": 0.}.get(r.get("inspectable"), 0.)
             for r in (s.get("completeness") or {}).get("rois", []))
        if s.get("ok") else 0. for s in sides.values()
    )
    factors = {
        "image_quality": mean(_quality(s) for s in sides.values()),
        "photo_completeness": mean(r["usable"] for r in required),
        "feature_completion": len(completed) / max(1, len(features)),
        "measurement_reliability": mean(_measurement(s) for s in sides.values()),
        "cross_image_consistency": consistency,
        "defect_detection_reliability": defect,
    }
    if smart:
        # Each region gets one vote, even when many crops depict the same area.
        # Cap support by the weaker face and its best measured registration.
        support = []
        for name, side in sides.items():
            agreement = max((unit(p.get("agreement", 0) / 100)
                             for (s, role), p in evidence.items()
                             if s == name and (role.startswith("light") or p.get("lighting_comparison")) and p["usable"]), default=0.)
            fraction = 1 - sum(g.startswith(name + " ") for g in gaps) / (len(ADAPTIVE_REGIONS) + 2)
            support.append(min(fraction, _quality(side), agreement))
        factors["photo_completeness"] = min(support)
    if views:
        quality_scores = []
        measured = failed = 0
        for view in views:
            capture = evidence.get((view["side"], view["role"]))
            if capture and not relevant(capture):
                continue
            if not capture or not capture["usable"]:
                quality_scores.append(0.)
                continue
            quality_scores.append(_photo_quality(view))
            for item in view.get("checks", {}).values():
                measured += item["status"] == "evaluated"
                failed += item["status"] == "failed"
        factors["image_quality"] = min(factors["image_quality"], mean(quality_scores))
        # An inapplicable check is not a failure. A detector that failed is
        # never credited as a negative finding.
        factors["feature_completion"] *= measured / max(1, measured + failed)
    breakdown = [{"id": k, "label": LABELS[k], "weight": w, "score": pct(factors[k]),
                  "contribution": round(w * factors[k], 3), "deduction": round(w * (1 - factors[k]), 3)}
                 for k, w in WEIGHTS.items()]
    if smart:
        next(item for item in breakdown if item["id"] == "photo_completeness")["label"] = (
            "Verified regions and lighting agreement")
    score = round(sum(WEIGHTS[k] * factors[k] for k in WEIGHTS), 1)
    groups = defaultdict(list)
    for f in features:
        groups[f["category"]].append(f)
    categories = {k: {"confidence": round(mean(f["confidence"] for f in fs), 1),
                      "evaluated": sum(f["execution_status"] == "evaluated" for f in fs),
                      "total": len(fs), "condition_score": None} for k, fs in groups.items()}
    for group, fs in groups.items():
        measured = [f for f in fs if f["execution_status"] == "evaluated"]
        if any(f["imperfections"] for f in fs):
            description = "Review observed marks"
        elif not measured and any("photo_screen" in f for f in fs):
            description = "Photo screening only"
        elif not measured:
            description = "No reliable measurement"
        elif len(measured) < len(fs):
            description = f"Partial assessment ({len(measured)} of {len(fs)})"
        else:
            description = "Measured"
        # Retain the legacy coverage-weighted index. Reliability describes only
        # actual measurements, so it is undefined when no detector succeeded.
        categories[group].update(
            condition=description,
            measured_reliability=round(mean(f["confidence"] for f in measured), 1) if measured else None,
            human_review=sum(f["assessment_scope"] == "human_review" for f in fs),
            screened=sum("photo_screen" in f for f in fs),
            measured_by_side={side: sum(f.get("side") == side for f in measured) for side in SIDES},
        )
    categories["defect_detection"] = {"confidence": pct(defect), "condition_score": None, "condition": "Detection support only"}
    # Structural reliability is restricted to measured outline evidence, not a claim of physical integrity.
    outlines = [name for name, side in sides.items() if side.get("ok")
                and (side.get("detection") or {}).get("rectangularity") is not None
                and (not views or evidence.get((name, "primary"), {}).get("usable"))]
    categories["structural_integrity"] = {
        "evaluated": len(outlines), "total": len(SIDES), "sides": outlines,
        "confidence": pct(mean(unit((s.get("detection") or {}).get("rectangularity")) * _quality(s)
                               for s in sides.values())),
        "condition_score": None, "condition": "Visible outline only" if outlines else "No verified outline", "note": "Outline geometry only; internal structure requires physical inspection."}
    for side_name,side in sides.items():
        eligible=[v for v in views if v.get("side")==side_name and v.get("role")=="primary"
                  and evidence.get((side_name,"primary"),{}).get("usable")]
        glare=(side.get("surface") or {}).get("glare") or {}
        clipped=_clipping(glare)
        optical=(_photo_quality(eligible[0]) if eligible else None)
        categories[side_name+"_surface"]={
            "confidence":pct(min(_quality(side),optical,1-unit(clipped))) if optical is not None and clipped is not None else None,
            "evaluated":int(optical is not None and clipped is not None),
            "condition":"Photo quality only" if optical is not None and clipped is not None else "Unavailable",
            "note":"Primary photographic support limited by clipping and source quality, not defect probability."}
        categories[side_name+"_geometry"]={
            "confidence":pct(min(_quality(side),unit((side.get("detection") or {}).get("rectangularity")))) if eligible else None,
            "evaluated":int(bool(eligible)),"condition":"Outline visibility" if eligible else "Unavailable","note":"Projected outline consistency, not calibrated segmentation accuracy."}
    recommendations = []
    for name, s in sides.items():
        if not s.get("ok"):
            recommendations.append(f"Retake {name.capitalize()} Full: {s.get('reason') or 'missing or unreadable'}.")
        for req in (s.get("quality") or {}).get("requests", []):
            recommendations.append(f"Retake {name.capitalize()} Full: {req}")
        for req in (s.get("completeness") or {}).get("requests", []):
            recommendations.append(f"{name.capitalize()}: {req}")
    # Surface one action per failed registration. The inventory, required
    # slots and per-photo log describe the same capture.
    for r in (() if smart else required):
        if not r["usable"]:
            recommendations.append(f"{r['photo']}: {r['reason'].rstrip('.')}.")
    for name, s in sides.items():
        for m in (s.get("registration") or {}).get("macros", []):
            if m.get("slot") in REQUIRED_CORNERS or not m.get("slot"):
                continue
            if not m.get("registered") or not m.get("slot_valid", True):
                reason = m.get("reason") or "Could not match the requested region."
                recommendations.append(f"{name.capitalize()} {m['slot'].replace('_', ' ')}: {reason}")
    for view in views:
        label = f"{view.get('side', '').capitalize()} {view.get('slot') or view.get('role')}"
        for request in view.get("requests", []):
            if view.get("role", "").startswith("macro") and request == evidence.get((view["side"], view["role"]), {}).get("reason"):
                continue
            recommendations.append(f"{label}: {request}")
    if not completed:
        recommendations.append("No grading characteristics could be evaluated reliably.")
    coverage_ok = all(r["usable"] for r in required)
    if smart:
        coverage_ok = not gaps
    supported = (coverage_ok and score >= 60 and set(assessed_sides) == set(SIDES)
                 and all(s.get("ok") for s in sides.values())
                 and all(_measurement(s) > 0 and (s.get("quality") or {}).get("sufficient_for", {}).get("centering")
                         for s in sides.values())
                 and all((s.get("centering") or {}).get("measurable") for s in sides.values()))
    projected = supported and (gem.get("most_likely") or {}).get("grade") is not None
    return {
        "version": VERSION + ("-adaptive-1" if smart else ""), "score": score, "classification": classify(score), "calibrated": False,
        "meaning": "Weighted internal evidence reliability; not the probability of receiving a PSA grade.",
        "projection_limitations": gaps if smart else [r["photo"] for r in required if not r["usable"]],
        "projection_supported": supported,
        "grading_status": "projected" if projected else "partial" if assessed_sides else "insufficient_evidence",
        "breakdown": breakdown, "categories": categories, "features": features,
        "assessed_sides": assessed_sides,
        "review_features_screened": sum("photo_screen" in f for f in features),
        "features_evaluated": len(completed), "features_total": len(features),
        "photo_evidence": list(evidence.values()),
        "required_photos": required, "required_photos_usable": sum(r["usable"] for r in required),
        "recommendations": list(dict.fromkeys(recommendations)),
    }
