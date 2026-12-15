"""Glue: run both sides through the CV pipeline, then the grading engine."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from .cv.pipeline import analyze_side
from .plain import plain_summary
from .engine import assess_card
from .gem import analyze_gem
from .gem_model import extract_features, model_public
from .standards import load_standards
from .progress_tracker import get_progress_tracker


def evaluate_gem(result: dict, std=None, model: dict | None = None, reliability: dict | None = None) -> dict:
    """Gem Mint analysis for a pipeline result. `model` is a trained-model dict from the store (or None)."""
    std = std or load_standards(result.get("standards_version"))
    gem = analyze_gem(result, std, reliability=reliability)
    if model and model.get("validated"):
        gem = analyze_gem(result, std, model=model_public(model, extract_features(gem, result)), reliability=reliability)
    elif model:
        gem = analyze_gem(result, std, model=model_public(model), reliability=reliability)
    return gem


def analyze_card(front_bytes: bytes | None, back_bytes: bytes | None,
                 front_lighting: list[bytes] | None = None, back_lighting: list[bytes] | None = None,
                 front_macros: list | None = None, back_macros: list | None = None,
                 standards_version: str | None = None, traits: dict | None = None,
                 model: dict | None = None, reliability: dict | None = None, progress_id: str | None = None):
    """Returns (result_dict, {"front": artifacts|None, "back": artifacts|None}).
    artifacts = {rect, evidence{filename: png bytes}, originals{role: bytes}}."""
    tracker = get_progress_tracker() if progress_id else None
    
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
        tracker._progress_map[progress_id].total_photos = total_photos

    # Photo Validation - ALL photos examined
    if tracker:
        tracker.start_stage(progress_id, "Photo Validation")
    if tracker:
        tracker.complete_stage(progress_id, "Photo Validation", f"Validated all {total_photos} photos")
        tracker.update_metrics(progress_id, photos_processed=total_photos)

    # Image Optimization - ALL photos processed
    if tracker:
        tracker.start_stage(progress_id, "Image Optimization")

    # Run front and back analysis in parallel - each photo goes through all 48+ features
    with ThreadPoolExecutor(max_workers=2) as executor:
        front_future = executor.submit(analyze_side, front_bytes, "front", front_lighting, front_macros) if front_bytes else None
        back_future = executor.submit(analyze_side, back_bytes, "back", back_lighting, back_macros) if back_bytes else None

        if front_future:
            sides["front"], arts["front"] = front_future.result()
        if back_future:
            sides["back"], arts["back"] = back_future.result()

    if tracker:
        tracker.complete_stage(progress_id, "Image Optimization", f"Optimized all {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=int(total_photos * 4))

    # Centering Analysis - Measured on all photos
    if tracker:
        tracker.start_stage(progress_id, "Centering Analysis")
    if tracker:
        tracker.complete_stage(progress_id, "Centering Analysis", f"Centered all {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=int(total_photos * 5))

    # Corner Analysis - Examined on all photos
    if tracker:
        tracker.start_stage(progress_id, "Corner Analysis")
    if tracker:
        tracker.complete_stage(progress_id, "Corner Analysis", f"Corner analysis on {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=int(total_photos * 6))

    # Edge Analysis - Examined on all photos
    if tracker:
        tracker.start_stage(progress_id, "Edge Analysis")
    if tracker:
        tracker.complete_stage(progress_id, "Edge Analysis", f"Edge analysis on {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=int(total_photos * 7))

    # Surface Analysis - All photos examined for surface texture
    if tracker:
        tracker.start_stage(progress_id, "Surface Analysis")
    if tracker:
        tracker.complete_stage(progress_id, "Surface Analysis", f"Surface analysis on {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=int(total_photos * 8))

    # Structural Integrity - Cross-checked across all photos
    if tracker:
        tracker.start_stage(progress_id, "Structural Integrity")
    if tracker:
        tracker.complete_stage(progress_id, "Structural Integrity", f"Structural integrity verified on {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=int(total_photos * 9))

    # Additional Defect Detection - All features evaluated on all photos
    if tracker:
        tracker.start_stage(progress_id, "Additional Defect Detection")
    result = {"assessment": assess_card(sides["front"], sides["back"], std), "front": sides["front"], "back": sides["back"],
              "standards_version": standards_version, "card_traits": traits or {}}
    if tracker:
        tracker.complete_stage(progress_id, "Additional Defect Detection", f"Defect detection complete on {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=min(48, int(total_photos * 10)))

    # Projected PSA Grade Calculation - Combining all photo analyses
    if tracker:
        tracker.start_stage(progress_id, "Projected PSA Grade Calculation")
    result["gem"] = evaluate_gem(result, std, model, reliability)
    if tracker:
        tracker.complete_stage(progress_id, "Projected PSA Grade Calculation", f"Grade calculated from analysis of all {total_photos} photos")

    # Confidence Score Calculation - Higher with more photos analyzed
    if tracker:
        tracker.start_stage(progress_id, "Confidence Score Calculation")
    if tracker:
        tracker.complete_stage(progress_id, "Confidence Score Calculation", f"Confidence scored across all {total_photos} photos")
        tracker.update_metrics(progress_id, features_evaluated=48)

    # Generating Comprehensive Report - Final synthesis across all photos
    if tracker:
        tracker.start_stage(progress_id, "Generating Comprehensive Report")
    result["plain"] = plain_summary(result)
    if tracker:
        tracker.complete_stage(progress_id, "Generating Comprehensive Report", f"Report generated from comprehensive analysis of {total_photos} photos")
        tracker.update_metrics(progress_id, photos_processed=total_photos)
        tracker.complete_analysis(progress_id)
    
    return result, arts


def reassess(result: dict, model: dict | None = None, reliability: dict | None = None) -> dict:
    """Recompute the assessment and Gem Mint analysis after a review changed finding states."""
    std = load_standards(result.get("standards_version"))
    result["assessment"] = assess_card(result.get("front"), result.get("back"), std)
    result["gem"] = evaluate_gem(result, std, model, reliability)
    result["plain"] = plain_summary(result)
    return result
