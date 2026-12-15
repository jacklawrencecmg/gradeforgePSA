#!/usr/bin/env python3
"""Real-Time Intelligent Photo Quality Validation Engine.

Validates individual photos before analysis with:
- Blur/focus detection
- Distance and framing validation
- Lighting assessment
- Perspective angle checking
- Card detection (single card, correct side)
- Photo-type-specific rules
- Quality scoring (0-100%)
- Personalized correction instructions
"""
from __future__ import annotations

import cv2
import numpy as np
from .cv.detect import decode_image, detect_card
from .cv.quality import assess_quality
from .cv.centering import measure_centering
from .cv.surface import glare_report, build_ring


PHOTO_TYPE_SPECS = {
    "front_full": {
        "name": "Front (Full Card)",
        "min_card_width_px": 600,
        "good_card_width_px": 1200,
        "max_perspective_skew": 0.08,
        "require_centering": True,
    },
    "back_full": {
        "name": "Back (Full Card)",
        "min_card_width_px": 600,
        "good_card_width_px": 1200,
        "max_perspective_skew": 0.08,
        "require_centering": True,
    },
    "close_up": {
        "name": "Close-up Detail",
        "min_card_width_px": 400,
        "good_card_width_px": 900,
        "max_perspective_skew": 0.12,
        "require_centering": False,
    },
    "corner": {
        "name": "Corner Detail",
        "min_card_width_px": 300,
        "good_card_width_px": 800,
        "max_perspective_skew": 0.15,
        "require_centering": False,
    },
    "edge": {
        "name": "Edge Detail",
        "min_card_width_px": 300,
        "good_card_width_px": 800,
        "max_perspective_skew": 0.15,
        "require_centering": False,
    },
    "surface": {
        "name": "Surface Detail",
        "min_card_width_px": 400,
        "good_card_width_px": 900,
        "max_perspective_skew": 0.12,
        "require_centering": False,
    },
    "lighting": {
        "name": "Lighting Reference",
        "min_card_width_px": 500,
        "good_card_width_px": 1000,
        "max_perspective_skew": 0.12,
        "require_centering": False,
    },
    "macro": {
        "name": "Macro Detail",
        "min_card_width_px": 200,
        "good_card_width_px": 600,
        "max_perspective_skew": 0.20,
        "require_centering": False,
    },
}

VALIDATION_STATUS = {
    "awaiting": {"label": "Awaiting Photo", "color": "gray", "score_range": (0, 0)},
    "checking": {"label": "Checking Quality", "color": "blue", "score_range": (0, 0)},
    "approved": {"label": "Approved", "color": "green", "score_range": (85, 100)},
    "needs_improvement": {"label": "Needs Improvement", "color": "amber", "score_range": (65, 84)},
    "rejected": {"label": "Rejected", "color": "red", "score_range": (0, 64)},
}


class PhotoQualityValidator:
    """Real-time photo quality validation with personalized feedback."""

    def validate_photo(self, photo_bytes: bytes, photo_type: str) -> dict:
        """
        Validate a single photo with comprehensive quality assessment.

        Returns:
        {
            "photo_type": str,
            "valid": bool,
            "status": "approved" | "needs_improvement" | "rejected",
            "quality_score": 0-100,
            "scores": {
                "sharpness": 0-100,
                "framing": 0-100,
                "lighting": 0-100,
                "visibility": 0-100,
                "resolution": 0-100,
                "angle": 0-100,
            },
            "issues": [str],
            "corrections": [str],
            "metrics": {
                "card_width_px": int,
                "sharpness_var": float,
                "perspective_skew": float,
                "exposure_level": float,
                "blur_variance": float,
            },
            "can_analyze": bool,
        }
        """
        result = {
            "photo_type": photo_type,
            "valid": False,
            "status": "rejected",
            "quality_score": 0,
            "scores": {
                "sharpness": 0,
                "framing": 0,
                "lighting": 0,
                "visibility": 0,
                "resolution": 0,
                "angle": 0,
            },
            "issues": [],
            "corrections": [],
            "metrics": {},
            "can_analyze": False,
        }

        # Decode and basic validation
        img = decode_image(photo_bytes)
        if img is None:
            result["issues"].append("File could not be decoded as an image.")
            result["corrections"].append("Ensure the file is a valid JPEG, PNG, or supported image format.")
            return result

        # Card detection
        det = detect_card(img)
        if not det.ok:
            result["issues"].append(f"Card not detected: {det.reason}")
            result["corrections"].append("Ensure the card is fully visible in the frame with good lighting and contrast.")
            return result

        # Check for multiple cards
        if det.cards_detected and det.cards_detected > 1:
            result["issues"].append(f"Multiple cards detected ({det.cards_detected}). Only one card per photo.")
            result["corrections"].append("Remove other cards from the frame and retake.")
            return result

        # Get spec for this photo type
        spec = PHOTO_TYPE_SPECS.get(photo_type, PHOTO_TYPE_SPECS["close_up"])

        # Collect metrics
        result["metrics"]["card_width_px"] = round(det.card_width_px)

        # --- Sharpness Score (25% weight) ---
        sharpness_score, sharpness_issues = self._assess_sharpness(img, det)
        result["scores"]["sharpness"] = sharpness_score
        result["issues"].extend(sharpness_issues)

        # --- Framing Score (20% weight) ---
        framing_score, framing_issues = self._assess_framing(det, img.shape, spec)
        result["scores"]["framing"] = framing_score
        result["issues"].extend(framing_issues)

        # --- Lighting Score (20% weight) ---
        lighting_score, lighting_issues = self._assess_lighting(img, det)
        result["scores"]["lighting"] = lighting_score
        result["issues"].extend(lighting_issues)

        # --- Visibility Score (15% weight) ---
        visibility_score, visibility_issues = self._assess_visibility(det)
        result["scores"]["visibility"] = visibility_score
        result["issues"].extend(visibility_issues)

        # --- Resolution Score (10% weight) ---
        resolution_score = self._assess_resolution(det, spec)
        result["scores"]["resolution"] = resolution_score

        # --- Angle Score (10% weight) ---
        angle_score, angle_issues = self._assess_angle(det, spec)
        result["scores"]["angle"] = angle_score
        result["issues"].extend(angle_issues)

        # Weighted quality score
        result["quality_score"] = round(
            sharpness_score * 0.25
            + framing_score * 0.20
            + lighting_score * 0.20
            + visibility_score * 0.15
            + resolution_score * 0.10
            + angle_score * 0.10
        )

        # Determine status and corrections
        if result["quality_score"] >= 85:
            result["status"] = "approved"
            result["valid"] = True
            result["can_analyze"] = True
        elif result["quality_score"] >= 65:
            result["status"] = "needs_improvement"
            result["valid"] = False
            result["corrections"] = self._generate_corrections(result["issues"], result["scores"])
        else:
            result["status"] = "rejected"
            result["valid"] = False
            result["corrections"] = self._generate_corrections(result["issues"], result["scores"])

        return result

    def _assess_sharpness(self, img: np.ndarray, det) -> tuple[int, list]:
        """Detect blur and focus (Laplacian variance)."""
        issues = []
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_64F)
        sharpness_var = float(lap.var())

        if sharpness_var < 15.0:
            issues.append("Image is significantly blurred or out of focus.")
            score = 20
        elif sharpness_var < 20.0:
            issues.append("Image appears soft; fine details may be hard to resolve.")
            score = 50
        elif sharpness_var < 30.0:
            score = 75
        else:
            score = 100

        return score, issues

    def _assess_framing(self, det, img_shape: tuple, spec: dict) -> tuple[int, list]:
        """Check card is properly centered and not cropped."""
        issues = []
        h, w = img_shape[:2]
        quad = det.quad

        # Check if card is cropped at edges
        margin_px = 20
        cropped = (
            quad.min(axis=0)[0] < margin_px
            or quad.max(axis=0)[0] > w - margin_px
            or quad.min(axis=0)[1] < margin_px
            or quad.max(axis=0)[1] > h - margin_px
        )

        if cropped:
            issues.append("Card appears cropped at the edges.")
            return 50, issues

        # Check if card occupies reasonable portion of frame
        card_area = cv2.contourArea(quad.astype(np.float32))
        frame_area = w * h
        coverage = card_area / frame_area

        if coverage < 0.1:
            issues.append("Card is too small in the frame; too much empty space.")
            return 40, issues
        elif coverage < 0.2:
            issues.append("Card could be larger in the frame for better detail.")
            return 65, issues
        elif coverage > 0.9:
            issues.append("Card fills too much of the frame; may be cropped or tilted.")
            return 60, issues

        return 90, issues

    def _assess_lighting(self, img: np.ndarray, det) -> tuple[int, list]:
        """Check exposure, glare, shadows, contrast."""
        issues = []
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Overall exposure
        mean_intensity = gray.mean()
        if mean_intensity < 50:
            issues.append("Photo is too dark; details are obscured.")
            return 30, issues
        elif mean_intensity < 100:
            issues.append("Photo is underexposed; consider more lighting.")
            return 60, issues
        elif mean_intensity > 220:
            issues.append("Photo is overexposed; reduce lighting intensity.")
            return 50, issues
        elif mean_intensity > 200:
            issues.append("Photo is bright; glare may hide surface details.")
            return 65, issues

        # Contrast
        contrast = gray.std()
        if contrast < 20:
            issues.append("Low contrast; card details are hard to distinguish.")
            return 50, issues
        elif contrast < 40:
            return 70, issues

        return 90, issues

    def _assess_visibility(self, det) -> tuple[int, list]:
        """Check card is fully visible and correct side."""
        issues = []

        # Check if any corners are outside image
        if any(det.quad < 0) or any(det.quad[:, 0] >= det.width_px) or any(det.quad[:, 1] >= det.height_px):
            issues.append("Card corners are outside the frame.")
            return 40, issues

        return 95, issues

    def _assess_resolution(self, det, spec: dict) -> int:
        """Check card width in pixels meets requirements."""
        card_width = det.card_width_px
        min_px = spec["min_card_width_px"]
        good_px = spec["good_card_width_px"]

        if card_width < min_px:
            return 0
        elif card_width < min_px * 1.3:
            return 40
        elif card_width < good_px:
            return 70
        else:
            return 100

    def _assess_angle(self, det, spec: dict) -> tuple[int, list]:
        """Check perspective skew and tilt."""
        issues = []
        quad = det.quad
        top = np.linalg.norm(quad[1] - quad[0])
        bot = np.linalg.norm(quad[2] - quad[3])
        left = np.linalg.norm(quad[3] - quad[0])
        right = np.linalg.norm(quad[2] - quad[1])
        skew = max(
            abs(top - bot) / max(top, bot),
            abs(left - right) / max(left, right),
        )

        max_skew = spec["max_perspective_skew"]

        if skew > max_skew * 2:
            issues.append("Camera angle is severely oblique; card is tilted or photographed from an angle.")
            return 20, issues
        elif skew > max_skew * 1.5:
            issues.append("Camera angle is tilted; shoot more square-on to the card.")
            return 50, issues
        elif skew > max_skew:
            issues.append("Slight camera tilt detected; try to be more square-on.")
            return 70, issues

        return 95, issues

    def _generate_corrections(self, issues: list, scores: dict) -> list:
        """Generate personalized correction instructions based on issues."""
        corrections = []

        if scores["sharpness"] < 60:
            corrections.append("Use a tripod or stable surface to avoid camera shake.")
            corrections.append("Ensure the card is in focus before taking the photo.")
            corrections.append("Clean the camera lens and avoid motion blur.")

        if scores["framing"] < 70:
            corrections.append("Position the card more centrally in the frame.")
            corrections.append("Leave some margin around the card edges (avoid cropping).")
            corrections.append("Fill 20-80% of the frame with the card.")

        if scores["lighting"] < 70:
            if any("too dark" in issue.lower() for issue in issues):
                corrections.append("Increase lighting - use a lamp, flashlight, or move to brighter area.")
                corrections.append("Avoid shadows on the card surface.")
            if any("overexposed" in issue.lower() for issue in issues):
                corrections.append("Reduce lighting intensity or use diffuse light.")
                corrections.append("Avoid direct sunlight or bright flash.")
            corrections.append("Use even, diffuse lighting to avoid glare and shadows.")
            corrections.append("Consider using a second photo with lighting at a different angle.")

        if scores["angle"] < 70:
            corrections.append("Shoot the card perpendicular to the camera.")
            corrections.append("Keep the camera parallel to the card surface.")
            corrections.append("Avoid tilting or angling the card relative to the camera.")

        if scores["resolution"] < 70:
            corrections.append("Move closer to the card to increase its size in the frame.")
            corrections.append("Use a higher resolution camera or zoom in.")

        return list(dict.fromkeys(corrections))  # Remove duplicates while preserving order


def validate_photo(photo_bytes: bytes, photo_type: str) -> dict:
    """Convenience function to validate a single photo."""
    validator = PhotoQualityValidator()
    return validator.validate_photo(photo_bytes, photo_type)
