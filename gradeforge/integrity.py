"""Reconcile evidence independently of whether the request returned HTTP 200."""
from .confidence import REQUIRED_CORNERS
from .cv.prep import sha256

CORE = ("centering", "corners", "edges", "surface")
REQUIRED = {f"{side}_{slot}" for side in ("front", "back")
            for slot in ("full", "closeup", *REQUIRED_CORNERS)} | {"angled_1"}


def reconcile(inputs, rows, submission=None):
    """Check a one-to-one mapping including content, side and named region."""
    submission = submission or {}
    expected = {}
    for side, (primary, lights, macros) in inputs.items():
        if primary:
            expected[side, "primary"] = (side+"_full", primary)
        for i, data in enumerate(lights or [], 1):
            slot = f"angled_{i}" if side == "front" else f"back_light_{i}"
            if side == "front" and i == 1 and submission.get("second_only"):
                slot = "angled_2"
            expected[side, f"light{i}"] = (slot, data)
        for i, item in enumerate(macros or [], 1):
            _, data, *region = item if isinstance(item, tuple) else (None, item)
            slot = (region and region[0]) or "closeup"
            expected[side, f"macro{i}"] = ("detail" if side == "front" and slot == "surface"
                                          else side+"_"+slot, data)
    methods = submission.get("methods", {})
    for row in rows:
        key = (row["side"], row["role"])
        if key not in expected:
            raise ValueError("Unexpected or repeated photo inspection")
        slot, data = expected.pop(key)
        if row.get("slot") and slot != ("detail" if row["side"] == "front" and row["slot"] == "surface"
                                        else row["side"]+"_"+row["slot"]):
            raise ValueError("Photo region mismatch")
        if row["sha256"] != sha256(data):
            raise ValueError("Photo content mismatch")
        row.update(container=slot, required=(slot in ("front_full", "back_full") if submission.get("mode") == "smart" else slot in REQUIRED), capture_method=methods.get(slot, "unknown"))
    if expected:
        raise ValueError("Missing photo inspection")


def verify(result):
    confidence = result["analysis_confidence"]
    photos = result["photo_analysis"]
    evidence = {}
    ambiguous = set()
    for p in confidence["photo_evidence"]:
        key = (p["side"], p["role"])
        if key in evidence:
            ambiguous.add(key)
        evidence[key] = p
    for row in photos["photos"]:
        source = evidence.get((row["side"], row["role"]), {})
        key = (row["side"], row["role"])
        row["verified_evidence"] = bool(source.get("usable")) and key not in ambiguous and bool(row.get("decoded")) and not bool(row.get("duplicate_of"))
        if not row["verified_evidence"]:
            row["limitation"] = ("Ambiguous evidence match" if key in ambiguous else
                                 "Duplicate photo" if row.get("duplicate_of") else
                                 "Undecodable photo" if not row.get("decoded") else
                                 source.get("reason") or "No verified match")
        row["verification"] = ("duplicate" if row.get("duplicate_of") else
                               "undecodable" if not row.get("decoded") else
                               "primary" if row["verified_evidence"] and row["role"] == "primary" else
                               "registered" if row["verified_evidence"] else
                               "independent" if row["status"] == "evaluated" else "unusable")
    verified = sum(r["verified_evidence"] for r in photos["photos"])
    features = confidence["features"]
    missing = [f"{side}_{group}" for side in ("front", "back") for group in CORE
               if not any(f["side"] == side and f["category"] == group and
                          f["execution_status"] == "evaluated" for f in features)]
    failures = result.get("processing_failures", [])
    technical = photos["counts"]["failed"] or failures
    # The form has no reverse lighting slot. Disclose that limitation
    # without making an unavailable input a prerequisite for every projection.
    invalid_required = any(r.get("required") and not r["verified_evidence"] for r in photos["photos"])
    supported = confidence["projection_supported"] and not (set(missing) - {"back_surface"}) and not invalid_required and not ambiguous
    recoveries = sum(step["status"] == "recovered" for row in photos["photos"]
                     for step in row.get("region_execution", {}).values())
    recoveries += sum(bool(row.get("outline_recovery")) for row in photos["photos"])
    if not supported:
        confidence["projection_supported"] = False
        if confidence["grading_status"] == "projected":
            confidence["grading_status"] = "partial" if confidence["assessed_sides"] else "insufficient_evidence"
    # Evidence readiness is distinct from the grading engine issuing an estimate.
    # Preserve the existing projection_supported contract for adaptive capture.
    estimate = (result.get("gem") or {}).get("most_likely") or {}
    available = bool(supported and confidence["grading_status"] == "projected"
                     and estimate.get("grade") is not None)
    confidence["grade_available"] = available
    confidence["grade_unavailable_reason"] = (None if available else
        "Photographic evidence does not support a projection." if not supported else
        estimate.get("note") or "No supported grade estimate was issued.")
    if not available and confidence["grading_status"] == "projected":
        confidence["grading_status"] = "partial" if confidence["assessed_sides"] else "insufficient_evidence"
    # A calibration-only abstention is not an unfinished photographic inspection.
    blockers = estimate.get("decision_blockers")
    calibration_only = (
        supported and not available and estimate.get("grade") is None
        and estimate.get("abstention_reason") == "validated_model_required"
        and isinstance(blockers, dict)
        and all(blockers.get(k) == [] for k in
                ("missing_evidence", "unresolved_characteristics", "unreviewed_findings"))
        and set(confidence["assessed_sides"]) == {"front", "back"}
        and not missing and not technical and verified == photos["photo_count"]
        # Per-photo unavailable diagnostics remain in the ledger. They are
        # not unresolved card characteristics when other verified views
        # supply the measurement. Failed checks still block via technical.
        and verified > 0
        and all(f["execution_status"] == "evaluated"
                or f["assessment_scope"] in ("human_review", "not_applicable")
                or f["execution_status"] == "not_applicable" for f in features)
    )
    if not confidence["assessed_sides"]:
        outcome = "recoverable_failure" if technical else "insufficient_evidence"
    elif calibration_only:
        outcome = "complete_with_limitations"
    elif not supported or confidence["grading_status"] != "projected":
        outcome = "partial"
    elif (missing or recoveries or technical or verified != photos["photo_count"] or photos["counts"]["unable_to_assess"]
          or any(f["assessment_scope"] not in ("evaluated", "human_review") for f in features)):
        outcome = "complete_with_limitations"
    else:
        outcome = "complete"
    action = None
    for row in sorted(photos["photos"], key=lambda r: r["role"] != "primary"):
        if row.get("required") and not row["verified_evidence"]:
            action = row["container"]
            break
    if not action and outcome == "partial" and "front_surface" in missing:
        front = result.get("front") or {}
        if front.get("ok") and (front.get("surface") or {}).get("glare", {}).get("clipped_fraction", 0) > .04:
            action = "angled_1"
    followup = None
    if result.get("requested_mode") == "smart" and outcome in ("partial", "insufficient_evidence") and (not supported or not available):
        from .smart_capture import advise
        supplied = {row["container"] for row in photos["photos"]}
        profiles = (result.get("inspection_profile") or {}).get("profiles", [])
        options = [item for side in ("front", "back")
                   for item in advise(side, result.get(side) or {}, supplied, profiles)["suggestions"]]
        if options:
            choice = max(options, key=lambda item: item["priority"])
            followup = dict(slot=choice["slot"], message=choice["message"],
                            replace=choice["slot"] in supplied)
            action = choice["slot"] if followup["replace"] else None
    result["integrity"] = dict(version=1, outcome=outcome, missing_core=missing,
                               verified_photos=verified, retake=action, recovered=recoveries,
                               requested=result.get("requested_mode", "unspecified"))
    # Preserve each unresolved feature, even when another feature in its
    # category was measured. Human-only and inapplicable checks are separate.
    unresolved = [dict(side=f.get("side"), category=f.get("category"),
                       feature=f.get("id") or f.get("label") or f.get("name"), label=f.get("name") or f.get("label"),
                       status=f.get("execution_status"), scope=f.get("assessment_scope"),
                       reason=f.get("reason") or f.get("note") or
                       next(iter(f.get("deductions") or []), None) or
                       "No verified measurement for this characteristic.")
                  for f in features if f.get("execution_status") != "evaluated"
                  and f.get("assessment_scope") != "human_review"
                  and f.get("execution_status") != "not_applicable"
                  and f.get("assessment_scope") != "not_applicable"]
    result["integrity"]["completion_evidence"] = dict(
        calibration_only=bool(calibration_only),
        unavailable_photo_checks=photos["counts"]["unable_to_assess"],
        failed_photo_checks=photos["counts"]["failed"],
        technical_failure=bool(technical),
        decision_abstention=estimate.get("abstention_reason"),
        decision_blockers=blockers)
    result["integrity"]["assessment_complete"] = outcome in ("complete", "complete_with_limitations") and not unresolved
    result["integrity"]["unresolved_features"] = unresolved
    result["integrity"]["unresolved_count"] = len(unresolved)
    # Reverse lighting is an optional supplemental view in either mode.
    # Recommend it only for a real unresolved reverse surface measurement.
    if not followup and not action and any(
            f["side"] == "back" and f["category"] == "surface" for f in unresolved):
        supplied = {row["container"] for row in photos["photos"]}
        followup = dict(slot="back_light_1", replace="back_light_1" in supplied,
                        message="Keep the entire back flat and visible. Move the light sideways, not the card, to reveal scratches and dents.")
    if followup:
        result["integrity"]["next_photo"] = followup
    if result.get("requested_mode") == "smart":
        # Raw detector requests predate cross-view recovery. Preserve them for
        # diagnosis but only present a remaining evidence gap as an action.
        confidence.setdefault("inspection_notes", confidence.get("recommendations", []))
        confidence["recommendations"] = [followup["message"]] if followup else []
        if calibration_only:
            confidence["grade_unavailable_reason"] = (
                "The available checks are complete. Photographs alone cannot establish a PSA 10. "
                "No validated outcome model is available. More photos will not resolve this limitation.")
