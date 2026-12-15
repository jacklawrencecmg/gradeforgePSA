"""Deterministic, uncalibrated photographic analysis confidence (not PSA odds)."""
from __future__ import annotations

import math
from collections import defaultdict

VERSION = "evidence-confidence-1.0"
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


def _quality(side):
    if not side.get("ok"):
        return 0.
    q = side.get("quality") or {}
    glare = (side.get("surface") or {}).get("glare") or {}
    # Smooth, monotone evidence metrics; no card-condition or projected-grade inputs.
    return mean((
        unit(number(q.get("card_width_px")) / 1200),
        unit(number(q.get("sharpness_var")) / 40),
        unit(1 - number(q.get("perspective_skew"), 1) / .15),
        0. if glare.get("border_overexposed") else unit(1 - number(glare.get("clipped_fraction"), 1) / .20),
        mean(bool(v) for v in (q.get("sufficient_for") or {}).values()),
    ))


def _measurement(side):
    c = side.get("centering") or {}
    if not side.get("ok") or not c.get("measurable"):
        return 0.
    return unit(1 - number(c.get("uncertainty_pct"), 5) / 5) * (1. if c.get("reliable") else .5)


def _consistency(side):
    reg = side.get("registration") or {}
    lights = reg.get("lighting") or []
    macros = reg.get("macros") or []
    # Failed registrations and inconsistent lighting count against the score.
    aligned = [
        unit(r.get("cc")) * unit(1 - number(r.get("residual_shift_px"), 5) / 5)
        if r.get("ok") else 0. for r in lights
    ]
    aligned += [float(bool(m.get("registered") and m.get("slot_valid", True))) for m in macros]
    return mean(aligned) if side.get("ok") else 0.


def _required_photo_evidence(sides):
    rows = []
    seen = set()
    def add(label, evidence):
        digest = evidence.get("sha256") or evidence.get("source_sha256")
        used = bool(evidence.get("usable"))
        duplicate = bool(digest and digest in seen)
        if digest:
            seen.add(digest)
        rows.append({"photo": label, "usable": used and not duplicate,
                     "reason": "Duplicate photograph" if duplicate else evidence.get("reason") or
                     ("Usable evidence" if used else "Missing or unusable photograph")})
    for name, s in sides.items():
        title = name.capitalize()
        det = s.get("detection") or {}
        add(title + " Full", {**det, "usable": s.get("ok"), "reason": s.get("reason")})
        macros = (s.get("registration") or {}).get("macros") or []
        closeup = next((m for m in macros if not m.get("slot")), {})
        add(title + " Close-up", {**closeup, "usable": closeup.get("registered")})
        for slot in REQUIRED_CORNERS:
            m = next((x for x in macros if x.get("slot") == slot), {})
            add(title + " " + slot.replace("_", " ").upper(),
                {**m, "usable": m.get("registered") and m.get("slot_valid", True)})
    angled = next(iter((sides["front"].get("registration") or {}).get("lighting") or []), {})
    add("Angled Photo 1", {**angled, "usable": angled.get("ok")})
    return rows


def _feature(c, sides, finding_index):
    side = sides.get(c.get("side"), {})
    quality = _quality(side) if side else mean(_quality(s) for s in sides.values())
    group = c.get("group") or "other"
    available = not c.get("human_required") and c.get("impact") != "open" and c.get("status") not in (
        "not_assessable", "limited", "failed", "not_measurable", None)
    reasons = list(c.get("notes") or [])
    findings = [finding_index[f] for f in c.get("findings", []) if f in finding_index]
    roi = c.get("roi_state")
    reliability = _measurement(side) if group == "centering" else quality
    if roi == "partial":
        reliability *= .5
        reasons.append("Only partial region coverage.")
    if roi == "no":
        available = False
        reasons.append("Region cannot be inspected.")
    if c.get("human_required"):
        reasons.append("Human inspection is required for this characteristic.")
    if not available:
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
        "confidence": pct(reliability) if available else 0.,
        # A ceiling is not an independently measured condition score.
        "condition_score": None, "grade_ceiling": c.get("grade_cap") if available else None,
        "measurement": c.get("detail") if available else None,
        "imperfections": [{"id": f.get("id"), "severity": f.get("severity"),
                           "classification": f.get("classification"), "measurement": f.get("measurements"),
                           "evidence": f.get("evidence")} for f in findings],
        "evidence": {"side": c.get("side"), "primary_sha256": (side.get("detection") or {}).get("source_sha256"),
                     "finding_ids": c.get("findings", [])},
        "deductions": list(dict.fromkeys(reasons)),
    }


def calculate_confidence(result):
    sides = {name: result.get(name) or {} for name in SIDES}
    gem = result.get("gem") or {}
    findings = [f for s in sides.values() for f in s.get("findings", []) if f.get("status") != "rejected"]
    indexed = {f.get("id"): f for f in findings if f.get("id")}
    features = [_feature(c, sides, indexed) for c in gem.get("characteristics", [])]
    completed = [f for f in features if f["execution_status"] == "evaluated"]
    required = _required_photo_evidence(sides)
    # Region inspectability measures the ability to detect defects, independent of actual defect count.
    defect = mean(
        mean({"yes": 1., "partial": .5, "no": 0.}.get(r.get("inspectable"), 0.)
             for r in (s.get("completeness") or {}).get("rois", []))
        if s.get("ok") else 0. for s in sides.values()
    )
    factors = {
        "image_quality": mean(_quality(s) for s in sides.values()),
        "photo_completeness": mean(r["usable"] for r in required),
        "feature_completion": len(completed) / max(1, len(features)),
        "measurement_reliability": mean(_measurement(s) for s in sides.values()),
        "cross_image_consistency": mean(_consistency(s) for s in sides.values()),
        "defect_detection_reliability": defect,
    }
    # Every submitted view affects reliability; unregistered and duplicate views
    # cannot increase confidence just because they were uploaded.
    views = (result.get("photo_analysis") or {}).get("photos", [])
    if views:
        seen = set()
        quality_scores = []
        for view in views:
            checks = view.get("checks", {})
            def measured(key, default=0.0):
                return number(checks.get(key, {}).get("value"), default)
            duplicate = view.get("sha256") in seen
            seen.add(view.get("sha256"))
            if duplicate or not view.get("usable"):
                quality_scores.append(0.)
                continue
            width, height = view.get("source_resolution") or view.get("resolution") or (0, 0)
            quality_scores.append(mean((
                unit(min(width, height) / 1200),
                unit(measured("laplacian_variance") / 40),
                unit(1 - measured("highlight_fraction", 1.) / .2),
                unit(1 - measured("shadow_fraction", 1.) / .5),
            )))
        factors["image_quality"] = min(factors["image_quality"], mean(quality_scores))
    breakdown = [{"id": k, "label": LABELS[k], "weight": w, "score": pct(factors[k]),
                  "contribution": round(w * factors[k], 3), "deduction": round(w * (1 - factors[k]), 3)}
                 for k, w in WEIGHTS.items()]
    score = round(sum(WEIGHTS[k] * factors[k] for k in WEIGHTS), 1)
    groups = defaultdict(list)
    for f in features:
        groups[f["category"]].append(f)
    categories = {k: {"confidence": round(mean(f["confidence"] for f in fs), 1),
                      "evaluated": sum(f["execution_status"] == "evaluated" for f in fs),
                      "total": len(fs), "condition_score": None} for k, fs in groups.items()}
    categories["defect_detection"] = {"confidence": pct(defect), "condition_score": None}
    # Structural reliability is restricted to measured outline evidence, not a claim of physical integrity.
    categories["structural_integrity"] = {
        "confidence": pct(mean(unit((s.get("detection") or {}).get("rectangularity")) * _quality(s)
                               for s in sides.values())),
        "condition_score": None, "note": "Outline geometry only; internal structure requires physical inspection."}
    recommendations = []
    for name, s in sides.items():
        if not s.get("ok"):
            recommendations.append(f"Retake {name.capitalize()} Full: {s.get('reason') or 'missing or unreadable'}.")
        for req in (s.get("quality") or {}).get("requests", []):
            recommendations.append(f"Retake {name.capitalize()} Full: {req}")
        for req in (s.get("completeness") or {}).get("requests", []):
            recommendations.append(f"{name.capitalize()}: {req}")
    for r in required:
        if not r["usable"]:
            recommendations.append(f"Retake or supply {r['photo']}: {r['reason']}.")
    for name, s in sides.items():
        for m in (s.get("registration") or {}).get("macros", []):
            if not m.get("registered") or not m.get("slot_valid", True):
                recommendations.append(f"Retake {name.capitalize()} {m.get('slot') or 'Close-up'}: {m.get('reason') or 'could not match the requested region'}.")
    for view in views:
        label = f"{view.get('side', '').capitalize()} {view.get('slot') or view.get('role')}"
        for request in view.get("requests", []):
            recommendations.append(f"{label}: {request}")
    if not completed:
        recommendations.append("No grading characteristics could be evaluated reliably.")
    return {
        "version": VERSION, "score": score, "classification": classify(score), "calibrated": False,
        "meaning": "Weighted internal evidence reliability; not the probability of receiving a PSA grade.",
        "projection_supported": score >= 60 and all(s.get("ok") for s in sides.values())
                                and all((s.get("centering") or {}).get("measurable") for s in sides.values()),
        "breakdown": breakdown, "categories": categories, "features": features,
        "features_evaluated": len(completed), "features_total": len(features),
        "required_photos": required, "required_photos_usable": sum(r["usable"] for r in required),
        "recommendations": list(dict.fromkeys(recommendations)),
    }
