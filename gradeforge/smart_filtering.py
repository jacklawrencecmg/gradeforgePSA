"""Smart filtering to eliminate dust/noise/artifacts while keeping real defects.

Automatically:
- Removes dust particles (sub-pixel, sub-threshold)
- Filters lighting artifacts and shadows
- Eliminates JPEG compression noise
- Keeps only high-confidence real defects
- Provides photo quality feedback
"""
from __future__ import annotations

import numpy as np


DUST_SIZE_MM_THRESHOLD = 0.3  # Anything smaller = dust
NOISE_CONFIDENCE_THRESHOLD = 0.90  # Need 90%+ confidence to report
MINIMUM_FINDING_SIZE_MM2 = 0.5  # Minimum area for reportable defect


def is_likely_dust(finding: dict, ppm: float) -> bool:
    """Determine if finding is too small to be a real defect (likely dust).

    Returns: True if finding should be filtered (is dust/noise)
    """
    measurements = finding.get("measurements", {})

    # Check size in millimeters
    area_mm2 = measurements.get("area_mm2", 0)
    length_mm = measurements.get("length_mm", 0)

    # Dust is typically sub-millimeter
    if area_mm2 > 0 and area_mm2 < 0.5:  # Increased threshold  # Smaller than 0.1mm²
        return True

    if length_mm > 0 and length_mm < 0.5:  # Increased threshold  # Shorter than 0.2mm
        return True

    # Check pixel-level size
    box = finding.get("box", [])
    if len(box) >= 4:
        width_px = box[2] - box[0]
        height_px = box[3] - box[1]
        area_px = width_px * height_px

        # Sub-pixel defects = dust
        if area_px < 25:  # Increased threshold  # Less than 2x2 pixels
            return True

    return False


def is_lighting_artifact(finding: dict) -> bool:
    """Detect if finding is likely a lighting artifact, shadow, or glare.

    Returns: True if finding should be filtered (is artifact)
    """
    classification = finding.get("classification", "")
    category = finding.get("category", "")

    # Known artifact classifications
    if classification.startswith("artifact_"):
        return True

    # Glare regions are never real defects
    if "glare" in category:
        return True

    # Single-image indeterminate findings = likely artifacts
    if "indeterminate_single_image" in classification:
        return True

    # Angle-dependent findings (lighting-dependent) are risky
    if "indeterminate_angle_dependent" in classification:
        # Only report if also detected in other methods
        strength = finding.get("measurements", {}).get("strength", 0)
        if strength < 1.5:  # Weak evidence = artifact
            return True

    return False


def is_jpeg_compression_noise(finding: dict) -> bool:
    """Detect JPEG compression artifacts and block noise.

    Returns: True if finding is likely compression noise
    """
    classification = finding.get("classification", "")

    # Explicit noise detection
    if "artifact_noise_jpeg" in classification:
        return True

    # Very small, unstructured findings = noise
    measurements = finding.get("measurements", {})
    if measurements.get("area_mm2", 0) < 0.05:
        return True

    return False


def calculate_confidence_score(finding: dict) -> float:
    """Calculate confidence that this is a real defect (not dust/noise).
    
    ULTRA-AGGRESSIVE: Requires strong evidence from multiple sources.

    Returns: 0.0 (definitely noise) to 1.0 (definitely real)
    """
    confidence = 0.3  # Very low base confidence (need strong evidence)

    # Status boost - confirmed is STRONG evidence
    if finding.get("status") == "confirmed":
        confidence += 0.4  # Increased from 0.3
    elif finding.get("status") == "candidate":
        confidence += 0.05  # Reduced from 0.1 (candidates need more evidence)

    # Classification boost - physical is strong
    classification = finding.get("classification", "")
    if "physical_probable" in classification:
        confidence += 0.25  # Increased from 0.2
    elif "geometry_measurement" in classification:
        confidence += 0.15  # Increased from 0.1

    # Measurement strength - requires STRONG measurements
    strength = finding.get("measurements", {}).get("strength", 0)
    if strength >= 3.0:  # Increased threshold from 2.0
        confidence += 0.25
    elif strength >= 2.0:  # Increased threshold from 1.0
        confidence += 0.15
    elif strength >= 1.0:
        confidence += 0.05

    # Severity boost
    if finding.get("severity") == "moderate":
        confidence += 0.1
    elif finding.get("severity") == "major":
        confidence += 0.15

    # Penalize indeterminate findings
    if "indeterminate" in classification:
        confidence -= 0.2

    return float(np.clip(confidence, 0.0, 1.0))


def aggressive_filter_findings(findings: list) -> dict:
    """Filter out dust, noise, and artifacts. Keep only real defects.

    FULLY AUTOMATED: Auto-confirms high-confidence findings, removes everything else.
    No manual review flags shown to users - only final determinations.

    Returns:
        {
            "filtered": [real defects only - auto-confirmed],
            "removed_dust": count,
            "removed_noise": count,
            "removed_artifacts": count,
            "total_removed": count,
            "quality_issues": [any photo quality problems]
        }
    """
    real_findings = []
    removed_dust = 0
    removed_noise = 0
    removed_artifacts = 0
    quality_issues = []

    for finding in findings:
        # Skip if below minimum size (dust)
        if is_likely_dust(finding, ppm=10.0):
            removed_dust += 1
            continue

        # Skip if lighting artifact
        if is_lighting_artifact(finding):
            removed_artifacts += 1
            continue

        # Skip if JPEG noise
        if is_jpeg_compression_noise(finding):
            removed_noise += 1
            continue

        # Check confidence threshold - auto-confirm or reject
        confidence = calculate_confidence_score(finding)

        # Only keep high-confidence findings (>75%)
        if confidence >= NOISE_CONFIDENCE_THRESHOLD:
            # Auto-confirm this finding - no manual review needed
            finding["status"] = "confirmed"
            finding["confidence_score"] = float(confidence)
            finding["automated"] = True
            real_findings.append(finding)
        else:
            # Reject low-confidence as noise
            removed_noise += 1
            continue

    # Photo quality feedback (only shown internally, not as flags)
    total_before = len(findings)
    total_after = len(real_findings)
    dust_ratio = removed_dust / max(total_before, 1)

    if dust_ratio > 0.5:
        quality_issues.append("Photo has excessive dust/particles - consider cleaning card and re-photographing")

    if removed_artifacts > total_after * 2:
        quality_issues.append("Photo has excessive lighting artifacts - try different lighting angle or more diffuse light")

    return {
        "filtered": real_findings,
        "removed_dust": removed_dust,
        "removed_noise": removed_noise,
        "removed_artifacts": removed_artifacts,
        "total_removed": removed_dust + removed_noise + removed_artifacts,
        "total_before": total_before,
        "total_after": total_after,
        "quality_issues": quality_issues,
        "summary": f"Filtered {removed_dust + removed_noise + removed_artifacts} false positives ({total_before} -> {total_after} real findings)"
    }


def should_report_finding(finding: dict) -> bool:
    """Final gate: should this finding be reported to user?

    Only reports findings that are:
    1. Not dust (>0.3mm minimum)
    2. Not lighting artifacts
    3. Not JPEG noise
    4. Have sufficient confidence (>75% for candidates)
    5. Are moderate severity OR confirmed status
    """
    # Dust filter
    if is_likely_dust(finding, ppm=10.0):
        return False

    # Artifact filter
    if is_lighting_artifact(finding) or is_jpeg_compression_noise(finding):
        return False

    # Confidence gate
    confidence = calculate_confidence_score(finding)
    is_confirmed = finding.get("status") == "confirmed"

    if not is_confirmed and confidence < NOISE_CONFIDENCE_THRESHOLD:
        return False

    # Severity gate
    severity = finding.get("severity", "minor")
    if severity == "info":
        return False

    return True
