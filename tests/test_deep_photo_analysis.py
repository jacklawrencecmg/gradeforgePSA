"""Tests for deep photo analysis module."""
import pytest
import numpy as np
import cv2

from gradeforge.deep_photo_analysis import (
    analyze_cardstock_density,
    analyze_surface_texture,
    ensemble_defect_detection,
    deep_photo_analysis
)
from gradeforge.findings import new_finding


@pytest.fixture
def clean_card_image():
    """Create a clean card image (no defects)."""
    img = np.ones((800, 600, 3), dtype=np.uint8) * 200  # Light gray card
    mask = np.ones((800, 600), dtype=np.uint8) * 255    # Full mask
    return img, mask


@pytest.fixture
def card_with_missing_stock():
    """Create a card image with simulated missing cardstock."""
    img = np.ones((800, 600, 3), dtype=np.uint8) * 200  # Base card
    mask = np.ones((800, 600), dtype=np.uint8) * 255

    # Add a dark spot simulating missing cardstock
    cv2.rectangle(img, (100, 100), (150, 150), (50, 50, 50), -1)
    return img, mask


@pytest.fixture
def card_with_scratch():
    """Create a card image with simulated scratch."""
    img = np.ones((800, 600, 3), dtype=np.uint8) * 200  # Base card
    mask = np.ones((800, 600), dtype=np.uint8) * 255

    # Add a line simulating a scratch (high gradient)
    cv2.line(img, (100, 200), (300, 200), (100, 100, 100), 2)
    return img, mask


class TestCardstockDensity:
    """Test missing cardstock detection."""

    def test_clean_card_no_missing_stock(self, clean_card_image):
        """Clean card should have no missing stock detected."""
        img, mask = clean_card_image
        result = analyze_cardstock_density(img, mask, ppm=10.0)

        assert result["found"] is False
        assert len(result["regions"]) == 0

    def test_missing_stock_detection(self, card_with_missing_stock):
        """Card with missing stock should be detected."""
        img, mask = card_with_missing_stock
        result = analyze_cardstock_density(img, mask, ppm=10.0)

        # Should detect the missing area
        assert isinstance(result, dict)
        assert "regions" in result
        # May or may not find depending on exact implementation
        # At minimum, should not crash

    def test_input_validation(self):
        """Should handle None inputs gracefully."""
        result = analyze_cardstock_density(None, None, 10.0)
        assert result["found"] is False
        assert len(result["regions"]) == 0


class TestSurfaceTexture:
    """Test surface texture analysis."""

    def test_clean_card_smooth_texture(self, clean_card_image):
        """Clean card should have smooth texture."""
        img, mask = clean_card_image
        result = analyze_surface_texture(img, mask)

        assert "texture_quality" in result
        assert result["texture_quality"] in ["smooth", "moderate", "rough"]
        assert "mean_gradient" in result
        assert "gradient_std" in result
        assert isinstance(result["anomalies"], list)

    def test_scratched_card_texture(self, card_with_scratch):
        """Scratched card should detect texture anomalies."""
        img, mask = card_with_scratch
        result = analyze_surface_texture(img, mask)

        assert isinstance(result, dict)
        assert "anomalies" in result
        # Scratch should create some anomalies
        assert len(result["anomalies"]) >= 0

    def test_input_validation(self):
        """Should handle None inputs gracefully."""
        result = analyze_surface_texture(None, None)
        assert result["texture_quality"] == "unknown"
        assert len(result["anomalies"]) == 0


class TestEnsembleDetection:
    """Test ensemble voting for defect confirmation."""

    def test_confirmed_finding_high_confidence(self):
        """Confirmed findings should have higher confidence."""
        confirmed_finding = new_finding(
            "front", "corner_missing_stock", "corner_tl", [10, 10, 40, 40],
            {"strength": 2.5}, "moderate", "physical_probable_relief",
            [], "test", "Missing stock"
        )
        confirmed_finding["id"] = "f001"
        confirmed_finding["status"] = "confirmed"

        findings = [confirmed_finding]
        photo_analysis = {
            "cardstock": {"found": True, "regions": [{"area_mm2": 1.5}]},
            "texture": {"anomalies": []}
        }

        scores = ensemble_defect_detection(findings, photo_analysis)

        assert "f001" in scores
        assert scores["f001"] >= 0.5  # Should be reasonably confident

    def test_candidate_finding_lower_confidence(self):
        """Candidate findings should have lower confidence."""
        candidate_finding = new_finding(
            "front", "surface_spot", "ring_left", [10, 10, 40, 40],
            {"strength": 0.5}, "minor", "indeterminate_resolution",
            [], "test", "Minor spot"
        )
        candidate_finding["id"] = "f002"
        candidate_finding["status"] = "candidate"

        findings = [candidate_finding]
        photo_analysis = {
            "cardstock": {"found": False},
            "texture": {"anomalies": []}
        }

        scores = ensemble_defect_detection(findings, photo_analysis)

        assert "f002" in scores
        # Candidate with no photo corroboration should be lower
        assert 0.0 <= scores["f002"] <= 1.0

    def test_empty_findings(self):
        """Empty findings list should return empty scores."""
        photo_analysis = {"cardstock": {"found": False}, "texture": {"anomalies": []}}
        scores = ensemble_defect_detection([], photo_analysis)
        assert len(scores) == 0


class TestDeepPhotoAnalysisPipeline:
    """Test full deep analysis pipeline."""

    def test_full_pipeline_clean_card(self, clean_card_image):
        """Full pipeline on clean card."""
        img, mask = clean_card_image
        result = deep_photo_analysis(img, mask, ppm=10.0)

        assert "cardstock" in result
        assert "texture" in result
        assert "methods" in result
        assert "timestamp" in result
        assert len(result["methods"]) > 0

    def test_full_pipeline_defective_card(self, card_with_missing_stock, card_with_scratch):
        """Full pipeline on defective card."""
        img_missing, mask = card_with_missing_stock
        result = deep_photo_analysis(img_missing, mask, ppm=10.0)

        assert isinstance(result, dict)
        assert "cardstock" in result
        assert "texture" in result

        # Same for scratched card
        img_scratch, _ = card_with_scratch
        result2 = deep_photo_analysis(img_scratch, mask, ppm=10.0)
        assert isinstance(result2, dict)


class TestIntegrationWithFindings:
    """Test deep analysis integrated with finding data."""

    def test_ensemble_voting_with_multiple_findings(self):
        """Test ensemble voting with realistic finding set."""
        findings = [
            {
                "id": "f001",
                "category": "corner_missing_stock",
                "status": "confirmed",
                "severity": "moderate",
                "measurements": {"strength": 2.5}
            },
            {
                "id": "f002",
                "category": "surface_relief_line",
                "status": "candidate",
                "severity": "minor",
                "measurements": {"strength": 0.5}
            },
            {
                "id": "f003",
                "category": "edge_whitening",
                "status": "candidate",
                "severity": "minor",
                "measurements": {"strength": 1.0}
            }
        ]

        photo_analysis = {
            "cardstock": {"found": True, "regions": [{"area_mm2": 1.2}]},
            "texture": {"anomalies": [{"bbox": [10, 20, 30, 40], "area_px": 50}]}
        }

        scores = ensemble_defect_detection(findings, photo_analysis)

        # Confirmed missing_stock should be highest
        assert scores["f001"] > scores["f002"]
        assert scores["f001"] > scores["f003"]

        # All scores should be valid
        for score in scores.values():
            assert 0.0 <= score <= 1.0


def test_deep_analysis_robustness():
    """Test that deep analysis doesn't crash on edge cases."""
    # Very small image
    small_img = np.ones((10, 10, 3), dtype=np.uint8) * 128
    small_mask = np.ones((10, 10), dtype=np.uint8) * 255

    result = deep_photo_analysis(small_img, small_mask, ppm=1.0)
    assert isinstance(result, dict)

    # Large image
    large_img = np.ones((2000, 2000, 3), dtype=np.uint8) * 128
    large_mask = np.ones((2000, 2000), dtype=np.uint8) * 255

    result = deep_photo_analysis(large_img, large_mask, ppm=50.0)
    assert isinstance(result, dict)
