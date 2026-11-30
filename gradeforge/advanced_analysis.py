"""Advanced statistical and AI-driven analysis for maximum grading accuracy.

Uses Bayesian inference, multi-evidence verification, robust statistics.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def bayesian_confidence_score(f: dict) -> float:
    """Bayesian confidence using Beta-Binomial conjugate prior.

    Combines prior (classification type) with evidence (measurement strength).
    Returns: 0.0 (artifact) to 1.0 (real defect)
    """
    classification = f.get("classification", "")
    severity = f.get("severity", "")
    measurements = f.get("measurements", {})

    priors = {
        "physical_probable_albedo": {"success": 15, "trials": 16},
        "physical_probable_relief": {"success": 14, "trials": 16},
        "geometry_measurement": {"success": 10, "trials": 16},
        "indeterminate_angle_dependent": {"success": 4, "trials": 16},
        "indeterminate_single_image": {"success": 3, "trials": 16},
        "indeterminate_resolution": {"success": 2, "trials": 16},
        "artifact_glare": {"success": 1, "trials": 16},
        "artifact_registration": {"success": 1, "trials": 16},
        "artifact_noise_jpeg": {"success": 1, "trials": 16},
    }

    prior = priors.get(classification, {"success": 8, "trials": 16})

    strength = measurements.get("strength", 0)
    if strength >= 2.0:
        evidence_success, evidence_trials = 3, 4
    elif strength >= 1.0:
        evidence_success, evidence_trials = 2, 4
    else:
        evidence_success, evidence_trials = 1, 4

    alpha_post = prior["success"] + evidence_success
    beta_post = (prior["trials"] - prior["success"]) + (evidence_trials - evidence_success)
    posterior_mean = alpha_post / (alpha_post + beta_post)

    if severity == "moderate":
        posterior_mean *= 0.95

    return float(np.clip(posterior_mean, 0.0, 1.0))


def measurement_uncertainty_score(f: dict) -> float:
    """Quantify measurement uncertainty (0=uncertain, 1=reliable)"""
    measurements = f.get("measurements", {})
    resolvability = f.get("resolvability", {})

    if resolvability.get("at_resolution_limit"):
        base_reliability = 0.4
    elif resolvability.get("below_resolution"):
        return 0.2
    else:
        base_reliability = 0.85

    consistency_boost = 0.0
    if "measurements" in measurements:
        consistency_boost = 0.1
    if "std_dev" in measurements or "confidence_interval" in measurements:
        consistency_boost = 0.15

    reliability = base_reliability + consistency_boost
    if measurements.get("outlier_flag"):
        reliability *= 0.6

    return float(np.clip(reliability, 0.0, 1.0))


def multi_evidence_verification(findings: list[dict], category: str) -> dict:
    """Check corroboration: real defects show consistent evidence"""
    matching = [f for f in findings if f.get("category") == category]

    if not matching:
        return {"count": 0, "evidence_consistency": 0.0, "verdict": "none"}

    if len(matching) == 1:
        confidence = bayesian_confidence_score(matching[0])
        verdict = "strong" if confidence >= 0.75 else "moderate" if confidence >= 0.5 else "weak"
        return {"count": 1, "evidence_consistency": confidence, "verdict": verdict}

    confidences = [bayesian_confidence_score(f) for f in matching]
    mean_conf = float(np.mean(confidences))
    std_conf = float(np.std(confidences))

    consistency = 1.0 - (std_conf / (mean_conf + 1e-6))
    consistency = float(np.clip(consistency, 0.0, 1.0))

    if mean_conf >= 0.75 and consistency >= 0.6:
        verdict = "strong"
    elif mean_conf >= 0.5 and consistency >= 0.4:
        verdict = "moderate"
    else:
        verdict = "weak"

    return {"count": len(matching), "evidence_consistency": consistency, "verdict": verdict}


def statistical_outlier_detection(findings: list[dict]) -> dict:
    """Identify statistical outliers using robust methods"""
    outlier_scores = {}

    if len(findings) < 3:
        return {f.get("id"): 0.0 for f in findings}

    severities = {"moderate": 0, "minor": 1, "info": 2}
    sev_values = np.array([severities.get(f.get("severity"), 1) for f in findings])
    confidences = np.array([bayesian_confidence_score(f) for f in findings])

    z_sev = np.abs(stats.zscore(sev_values))
    z_conf = np.abs(stats.zscore(confidences))

    for i, f in enumerate(findings):
        fid = f.get("id", f"finding_{i}")
        z_combined = max(z_sev[i], z_conf[i])

        if z_combined > 3.0:
            outlier_score = 0.9
        elif z_combined > 2.0:
            outlier_score = 0.6
        elif z_combined > 1.5:
            outlier_score = 0.3
        else:
            outlier_score = 0.0

        outlier_scores[fid] = float(outlier_score)

    return outlier_scores


def advanced_finding_quality_score(f: dict, all_findings: list[dict]) -> float:
    """Composite quality using Bayesian + robustness + multi-evidence (40/30/20/10 weights)"""
    bayesian = bayesian_confidence_score(f)
    reliability = measurement_uncertainty_score(f)

    category = f.get("category", "")
    multi_ev = multi_evidence_verification(all_findings, category)
    evidence_score = multi_ev["evidence_consistency"]

    outlier_scores = statistical_outlier_detection(all_findings)
    outlier_penalty = outlier_scores.get(f.get("id"), 0.0)
    outlier_score = 1.0 - outlier_penalty

    quality = (0.40 * bayesian + 0.30 * reliability + 0.20 * evidence_score + 0.10 * outlier_score)
    return float(np.clip(quality, 0.0, 1.0))
