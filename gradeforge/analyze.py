"""Glue: run both sides through the CV pipeline, then the grading engine."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from .cv.pipeline import analyze_side, duplicate_roles, to_py
from .cv.view_analysis import CHECKS, summarize_views
from .integrity import reconcile, verify
from .plain import plain_summary
from .engine import assess_card
from .intelligence.profiles import apply_profiles
from .intelligence.service import attach_confidence
from .gem import analyze_gem
from .gem_model import extract_features, model_public
from .standards import load_standards
from .progress_tracker import get_progress_tracker
from .confidence import calculate_confidence
from time import perf_counter


def evaluate_gem(result: dict, std=None, model: dict | None = None, reliability: dict | None = None) -> dict:
    """Gem Mint analysis for a pipeline result. `model` is a trained-model dict from the store (or None)."""
    std = std or load_standards(result.get("standards_version"))
    gem = analyze_gem(result, std, reliability=reliability)
    if model and model.get("validated"):
        gem = analyze_gem(result, std, model=model_public(model, extract_features(gem, result)), reliability=reliability)
    elif model:
        gem = analyze_gem(result, std, model=model_public(model), reliability=reliability)
    # Experimental detectors may emit nonfinite values. Missing measurements are
    # JSON null, not fabricated numbers or invalid JSON.
    result["advanced_ai_fusion"] = to_py(result.get("advanced_ai_fusion"))
    return to_py(gem)


def analyze_card(front_bytes: bytes | None, back_bytes: bytes | None,
                 front_lighting: list[bytes] | None = None, back_lighting: list[bytes] | None = None,
                 front_macros: list | None = None, back_macros: list | None = None,
                 standards_version: str | None = None, traits: dict | None = None,
                 model: dict | None = None, reliability: dict | None = None, progress_id: str | None = None, intelligence=None, label="", reuse_scope=None, submission=None):
    """Returns (result_dict, {"front": artifacts|None, "back": artifacts|None}).
    artifacts = {rect, evidence{filename: png bytes}, originals{role: bytes}}."""
    tracker = get_progress_tracker() if progress_id else None
    progress = tracker.get_progress(progress_id) if tracker else None
    if progress is None:
        tracker = None  # Missing/expired progress IDs must not abort grading.
    
    started = perf_counter()
    std = load_standards(standards_version)
    arts = {"front": None, "back": None}
    sides = {"front": None, "back": None}
    
    # Count total photos for progress tracking
    total_photos = sum([
        1 if front_bytes else 0,
        1 if back_bytes else 0,
        len(front_lighting) if front_lighting else 0,
        len(back_lighting) if back_lighting else 0,
        len(front_macros) if front_macros else 0,
        len(back_macros) if back_macros else 0,
    ])
    
    if tracker and total_photos > 0:
        progress.total_photos = total_photos

    # Photo Validation - ALL photos examined
    if tracker:
        tracker.start_stage(progress_id, "Photo Validation")
    # Image Optimization - ALL photos processed
    if tracker:
        tracker.start_stage(progress_id, "Image Optimization")

    cv_started = perf_counter()
    inputs = {"front": (front_bytes, front_lighting, front_macros), "back": (back_bytes, back_lighting, back_macros)}
    duplicates = duplicate_roles(inputs)
    progress_lock = Lock()
    measured_checks = set()
    if tracker:
        progress.total_features = len(CHECKS)

    def on_photo(row):
        if tracker and row["status"] == "evaluated":
            with progress_lock:
                measured_checks.update(k for k, item in row["checks"].items() if item["status"] == "evaluated")
                tracker.update_metrics(progress_id, photos_processed=progress.photos_processed + 1,
                                       features_evaluated=len(measured_checks))

    # Two card-side workers and at most two concurrent OCR reads per request.
    # Tesseract also has a process-wide semaphore. No photo cache crosses users.
    ocr_jobs = {}
    identification = None
    failures = []
    with ThreadPoolExecutor(max_workers=4 if intelligence else 2) as executor:
        def on_primary(side, rect, quality, checks):
            ocr_jobs[side] = executor.submit(intelligence.inspect_primary, rect, quality, checks)

        def on_closeup(key, rect):
            from .intelligence.identify import read_closeup
            ocr_jobs[key] = executor.submit(read_closeup, rect)

        jobs = {side: executor.submit(analyze_side, data, side, lights, macros,
                                      duplicates=duplicates[side], on_photo=on_photo, reuse_scope=reuse_scope,
                                      on_closeup=on_closeup if intelligence and (submission or {}).get("mode")=="smart" else None,
                                      on_primary=on_primary if intelligence else None)
                for side, (data, lights, macros) in inputs.items() if data or lights or macros}
        for side, job in jobs.items():
            sides[side], arts[side] = job.result()

        cv_seconds = perf_counter() - cv_started
        rows = [v for side in sides.values() if side for v in side.get("view_analysis", [])]
        reconcile(inputs, rows, submission)
        failures.extend(dict(side=v["side"], role=v["role"], **err)
                        for v in rows for err in v.get("detector_failures", []))
        if tracker:
            usable = sum(bool(v.get("usable")) for v in rows)
            tracker.complete_stage(progress_id, "Photo Validation", f"{usable} of {total_photos} usable views",
                                   status="completed" if usable == total_photos else "warning" if usable else "unable_to_assess")
            decoded = sum(v.get("decoded", False) for v in rows)
            tracker.complete_stage(progress_id, "Image Optimization", f"{decoded} of {total_photos} decoded",
                                   status="completed" if decoded == total_photos else "warning" if decoded else "unable_to_assess")
        if intelligence:
            if tracker:
                tracker.start_stage(progress_id, "Card identification")
            try:
                identification = intelligence.analyze(ocr_jobs, label)
            except Exception as exc:
                failures.append(dict(component="identification", error=type(exc).__name__))
            if tracker:
                tracker.complete_stage(progress_id, "Card identification", "Identity evidence reviewed",
                                       status="completed" if identification and identification.get("identity") else "unable_to_assess")

    # CV ran in the side workers. Finalize the stage outcomes only once
    # the evidence ledger distinguishes measurements from unavailable views.
    result = {"front": sides["front"], "back": sides["back"],
              "standards_version": standards_version, "card_traits": traits or {}}
    result["processing_failures"] = failures
    result["requested_mode"] = (submission or {}).get("mode", "unspecified")
    if identification:
        result["identification"] = identification
        apply_profiles(result)
    result["assessment"] = assess_card(sides["front"], sides["back"], std)
    result["photo_analysis"] = summarize_views([row for side in sides.values() if side for row in side.get("view_analysis", [])])
    if tracker:
        tracker.start_stage(progress_id, "Projected PSA Grade Calculation")
    grade_started = perf_counter()
    result["gem"] = evaluate_gem(result, std, model, reliability)
    grade_seconds = perf_counter() - grade_started

    # Score distinct usable evidence, independent of grade or upload count.
    if tracker:
        tracker.start_stage(progress_id, "Confidence Score Calculation")
    confidence_started = perf_counter()
    result["analysis_confidence"] = calculate_confidence(result)
    if "requested_mode" in result:
        verify(result)
    attach_confidence(result)
    from .precision import summarize
    result["precision"] = summarize(result)
    confidence_seconds = perf_counter() - confidence_started
    if tracker:
        confidence = result["analysis_confidence"]
        features = confidence["features"]
        progress.grading_status = confidence["grading_status"]
        projection = progress.grading_status == "projected"
        for label, category in (("Centering Analysis", "centering"), ("Corner Analysis", "corners"),
                                ("Edge Analysis", "edges"), ("Surface Analysis", "surface")):
            checks = [f for f in features if f["category"] == category]
            count = sum(f["execution_status"] == "evaluated" for f in checks)
            partial = any(f["assessment_scope"] == "partial" for f in checks)
            status = ("completed" if count and count == len(checks) and not partial else
                      "warning" if count or partial else "unable_to_assess")
            tracker.complete_stage(progress_id, label, f"{count} of {len(checks)} evaluated", status=status)
        views = result["photo_analysis"]["photos"]
        structural = any(v["usable"] and v["checks"]["alteration_indicator"]["status"] == "evaluated"
                         for v in views)
        tracker.complete_stage(progress_id, "Structural Integrity", "Outline only" if structural else "No verified outline",
                               status="warning" if structural else "unable_to_assess")
        defect_checks = [f for f in features if f["category"] != "centering"]
        inspected = sum(f["execution_status"] == "evaluated" for f in defect_checks)
        evidence = inspected or any(f["imperfections"] or f["measurement"] for f in defect_checks)
        tracker.complete_stage(progress_id, "Additional Defect Detection", "Review individual inspection results",
                               status="completed" if inspected and inspected == len(defect_checks)
                               else "warning" if evidence else "unable_to_assess")
        tracker.complete_stage(progress_id, "Projected PSA Grade Calculation",
                               "Estimate available" if projection else "No supported grade",
                               status="completed" if projection else "unable_to_assess")
        tracker.complete_stage(progress_id, "Confidence Score Calculation", "Weighted evidence confidence calculated")
        tracker.update_metrics(progress_id, features_evaluated=result["photo_analysis"]["unique_checks_evaluated"])

    # Generating Comprehensive Report - Final synthesis across all photos
    if tracker:
        tracker.start_stage(progress_id, "Generating Comprehensive Report")
    result["plain"] = plain_summary(result)
    from .digital_twin import rebuild
    rebuild(result)
    processed = result["photo_analysis"]["photos_with_measurements"]
    result["processing"] = {
        "photos_received": total_photos, "photos_processed": processed,
        "input_bytes": sum(len(x) for x in (front_bytes, back_bytes) if x) +
                       sum(len(x) for x in (front_lighting or []) + (back_lighting or [])) +
                       sum(len(x[1] if isinstance(x, tuple) else x) for x in (front_macros or []) + (back_macros or [])),
        "computer_vision_seconds": round(cv_seconds, 3),
        "identification_seconds": round((identification or {}).get("latency_ms",0)/1000,3),
        "external_api_seconds": 0,  # Provider searches run only on explicit request.
        "grading_seconds": round(grade_seconds, 3),
        "confidence_seconds": round(confidence_seconds, 3),
        "total_pipeline_seconds": round(perf_counter() - started, 3),
    }
    if tracker:
        tracker.complete_stage(progress_id, "Generating Comprehensive Report", "Report generated from available evidence",
                               status="completed" if result["integrity"]["outcome"] == "complete" else "warning")
        tracker.update_metrics(progress_id, photos_processed=processed)
        # HTTP caller completes progress only after the report is saved.
    
    return to_py(result), arts


def reassess(result: dict, model: dict | None = None, reliability: dict | None = None) -> dict:
    """Recompute the assessment and Gem Mint analysis after a review changed finding states."""
    std = load_standards(result.get("standards_version"))
    if result.get("identification"):
        apply_profiles(result)
    result["assessment"] = assess_card(result.get("front"), result.get("back"), std)
    result["gem"] = evaluate_gem(result, std, model, reliability)
    result["analysis_confidence"] = calculate_confidence(result)
    if "requested_mode" in result:
        verify(result)
    attach_confidence(result)
    result["plain"] = plain_summary(result)
    from .digital_twin import rebuild
    rebuild(result)
    # Update in place: callers persist the original result object after review.
    clean = to_py(result)
    result.clear()
    result.update(clean)
    return result
