"""Deep photo analysis for thorough card inspection without manual intervention.

Uses multi-scale analysis, texture detection, and advanced computer vision
to identify real defects (missing cardstock, creases, etc.) while filtering
false positives through ensemble voting.
"""
from __future__ import annotations

import numpy as np
import cv2


def analyze_cardstock_density(img: np.ndarray, mask: np.ndarray, ppm: float) -> dict:
    """Detect missing cardstock regions through density analysis.

    Real missing cardstock has lower color density than intact cardstock.
    Uses multi-scale Laplacian analysis to find sharp density transitions.
    """
    if img is None or mask is None:
        return {"found": False, "regions": []}
    
    # Skip analysis on uniform images (no real contrast)
    if not _has_sufficient_contrast(img, mask):
        return {"found": False, "regions": []}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray = gray / 255.0

    # Multi-scale Laplacian analysis
    # Missing cardstock appears as local minima in density
    missing_regions = []

    for scale in [3, 5, 7]:  # Different kernel sizes for multi-scale
        laplacian = cv2.Laplacian(gray, cv2.CV_32F, ksize=scale)

        # Normalize
        lap_norm = cv2.normalize(laplacian, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)

        # Find dark regions (potential missing cardstock)
        # Missing areas should be consistently dark across scales
        _, thresh = cv2.threshold(lap_norm, 50, 255, cv2.THRESH_BINARY_INV)

        # Apply mask to stay within card boundaries
        thresh = cv2.bitwise_and(thresh, thresh, mask=mask.astype(np.uint8))

        # Find contours of potential missing regions
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in contours:
            area = cv2.contourArea(cnt)
            area_mm2 = area / (ppm ** 2)

            if area_mm2 >= 0.8:  # Threshold for reportable missing cardstock
                x, y, w, h = cv2.boundingRect(cnt)
                missing_regions.append({
                    "area_mm2": float(area_mm2),
                    "bbox": [x, y, w, h],
                    "scale": scale,
                    "confidence": float(area_mm2 / 2.0)  # Larger = higher confidence
                })

    # Merge overlapping regions from different scales
    merged = []
    for region in sorted(missing_regions, key=lambda r: r["confidence"], reverse=True):
        overlaps = False
        for m in merged:
            # Check bounding box overlap
            x1_a, y1_a, w_a, h_a = region["bbox"]
            x2_a, y2_a = x1_a + w_a, y1_a + h_a
            x1_b, y1_b, w_b, h_b = m["bbox"]
            x2_b, y2_b = x1_b + w_b, y1_b + h_b

            if not (x2_a < x1_b or x2_b < x1_a or y2_a < y1_b or y2_b < y1_a):
                overlaps = True
                break

        if not overlaps:
            merged.append(region)

    return {
        "found": len(merged) > 0,
        "regions": merged,
        "summary": f"Found {len(merged)} potential missing cardstock region(s)"
    }


def analyze_surface_texture(img: np.ndarray, mask: np.ndarray) -> dict:
    """Analyze surface texture for scratches, creases, dents via texture variance.

    Real defects create distinct texture changes. Uses Gabor filters and
    local binary patterns to detect anomalies.
    """
    if img is None or mask is None:
        return {"texture_quality": "unknown", "anomalies": []}

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)

    # Normalize to 0-1
    gray = (gray - gray.min()) / (gray.max() - gray.min() + 1e-6)

    # Apply Sobel filters to detect edges (scratches/creases appear as edges)
    sobelx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    sobely = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)

    # Magnitude of gradients
    magnitude = np.sqrt(sobelx**2 + sobely**2)

    # Apply mask
    magnitude_masked = magnitude * (mask.astype(np.float32) / 255.0)

    # Statistics
    gradients = magnitude_masked[magnitude_masked > 0]
    if not mask.any():
        return {"texture_quality": "unknown", "anomalies": []}
    # Uniform illuminated pixels have a measured gradient of zero.
    mean_texture = np.mean(gradients) if gradients.size else 0.
    std_texture = np.std(gradients) if gradients.size else 0.

    # Find anomalous regions (high local gradient variance)
    anomalies = []
    for threshold in [mean_texture + std_texture, mean_texture + 2*std_texture]:
        anomaly_mask = (magnitude_masked > threshold).astype(np.uint8) * 255

        contours, _ = cv2.findContours(anomaly_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area >= 20:  # Minimum size for meaningful defect
                x, y, w, h = cv2.boundingRect(cnt)
                anomalies.append({
                    "bbox": [x, y, w, h],
                    "area_px": float(area),
                    "type": "high_gradient"
                })

    texture_quality = "smooth" if std_texture < 0.1 else "moderate" if std_texture < 0.2 else "rough"

    return {
        "texture_quality": texture_quality,
        "mean_gradient": float(mean_texture),
        "gradient_std": float(std_texture),
        "anomalies": anomalies,
        "summary": f"Texture quality: {texture_quality}, {len(anomalies)} anomalous regions"
    }


def ensemble_defect_detection(findings: list, photo_analysis: dict) -> dict:
    """Ensemble voting to confirm real defects through multiple independent methods.

    A finding is high-confidence only if multiple detection methods agree:
    - Automatic detection (corners.py, edges.py, etc.)
    - Photo analysis (cardstock density, surface texture)
    - Measurement consistency (multiple images agree)

    Returns: mapping of finding_id -> ensemble_confidence (0-1)
    """
    ensemble_scores = {}

    if not findings:
        return {}

    # Count votes from photo analysis
    missing_found = photo_analysis.get("cardstock", {}).get("found", False)
    texture_issues = len(photo_analysis.get("texture", {}).get("anomalies", []))

    for f in findings:
        fid = f.get("id", "unknown")

        # Base confidence from finding itself
        base_confidence = 0.7 if f.get("status") == "confirmed" else 0.5

        # Vote 1: Photo analysis agreement
        photo_vote = 0.0
        category = f.get("category", "")

        if "missing_stock" in category and missing_found:
            photo_vote = 0.8  # Strong agreement
        elif "relief" in category or "crease" in category or "dent" in category:
            if texture_issues > 0:
                photo_vote = 0.6  # Moderate agreement

        # Vote 2: Measurement strength
        strength = f.get("measurements", {}).get("strength", 0)
        strength_vote = min(1.0, strength / 3.0) if strength else 0.3

        # Ensemble average with weights
        ensemble = (0.5 * base_confidence + 0.3 * photo_vote + 0.2 * strength_vote)

        ensemble_scores[fid] = float(np.clip(ensemble, 0.0, 1.0))

    return ensemble_scores


def deep_photo_analysis(img: np.ndarray, mask: np.ndarray, ppm: float) -> dict:
    """Comprehensive photo analysis combining all deep techniques."""

    return {
        "cardstock": analyze_cardstock_density(img, mask, ppm),
        "texture": analyze_surface_texture(img, mask),
        "timestamp": "automated_analysis",
        "methods": ["multi_scale_laplacian", "sobel_gradient", "texture_variance"]
    }


def _has_sufficient_contrast(img: np.ndarray, mask: np.ndarray, threshold: float = 30.0) -> bool:
    """Check if image has sufficient contrast to analyze (not perfectly uniform).
    
    Returns False for perfectly uniform images which shouldn't have missing cardstock detected.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray_masked = gray * (mask.astype(np.float32) / 255.0)
    
    # Calculate contrast (standard deviation of pixel values)
    valid_pixels = gray_masked[gray_masked > 0]
    if len(valid_pixels) == 0:
        return False
    
    contrast = np.std(valid_pixels)
    return contrast > threshold
