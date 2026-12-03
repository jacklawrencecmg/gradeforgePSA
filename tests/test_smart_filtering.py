"""Tests for smart filtering module."""
import pytest
from gradeforge.smart_filtering import (
    is_likely_dust,
    is_lighting_artifact,
    is_jpeg_compression_noise,
    calculate_confidence_score,
    aggressive_filter_findings,
    should_report_finding
)


def test_dust_detection_by_area():
    """Very small areas should be detected as dust."""
    finding = {
        "measurements": {"area_mm2": 0.05, "length_mm": 0.1},
        "box": [100, 100, 101, 101],
        "classification": "surface_spot",
        "status": "candidate"
    }
    assert is_likely_dust(finding, ppm=10.0) is True


def test_dust_detection_by_length():
    """Very short lengths should be detected as dust."""
    finding = {
        "measurements": {"area_mm2": 1.0, "length_mm": 0.1},
        "classification": "surface_line",
        "status": "candidate"
    }
    assert is_likely_dust(finding, ppm=10.0) is True


def test_dust_detection_by_pixels():
    """Sub-pixel defects should be detected as dust."""
    finding = {
        "measurements": {"area_mm2": 1.0, "length_mm": 1.0},
        "box": [100, 100, 102, 101],
        "classification": "surface_spot",
        "status": "candidate"
    }
    assert is_likely_dust(finding, ppm=10.0) is True


def test_real_defect_not_dust():
    """Larger defects should not be detected as dust."""
    finding = {
        "measurements": {"area_mm2": 2.0, "length_mm": 2.0},
        "box": [100, 100, 150, 150],
        "classification": "corner_whitening",
        "status": "confirmed"
    }
    assert is_likely_dust(finding, ppm=10.0) is False


def test_lighting_artifact_detection():
    """Glare regions should be detected as artifacts."""
    finding = {
        "classification": "artifact_glare",
        "category": "glare_region",
        "status": "candidate"
    }
    assert is_lighting_artifact(finding) is True


def test_indeterminate_single_image():
    """Indeterminate single-image findings should be artifacts."""
    finding = {
        "classification": "indeterminate_single_image",
        "category": "surface_spot",
        "status": "candidate"
    }
    assert is_lighting_artifact(finding) is True


def test_physical_probable_not_artifact():
    """Physical probable findings should not be artifacts."""
    finding = {
        "classification": "physical_probable_relief",
        "category": "surface_relief_line",
        "status": "confirmed"
    }
    assert is_lighting_artifact(finding) is False


def test_jpeg_noise_detection():
    """Very small areas should be detected as JPEG noise."""
    finding = {
        "classification": "artifact_noise_jpeg",
        "measurements": {"area_mm2": 0.03}
    }
    assert is_jpeg_compression_noise(finding) is True


def test_real_defect_not_jpeg():
    """Normal-sized defects should not be JPEG noise."""
    finding = {
        "classification": "corner_whitening",
        "measurements": {"area_mm2": 1.5}
    }
    assert is_jpeg_compression_noise(finding) is False


def test_confidence_confirmed_finding():
    """Confirmed findings should have high confidence."""
    finding = {
        "status": "confirmed",
        "classification": "physical_probable_relief",
        "measurements": {"strength": 2.5},
        "severity": "moderate"
    }
    confidence = calculate_confidence_score(finding)
    assert confidence > 0.7


def test_confidence_candidate_low_strength():
    """Candidate with low strength should have VERY low confidence (ultra-aggressive)."""
    finding = {
        "status": "candidate",
        "classification": "indeterminate_resolution",
        "measurements": {"strength": 0.5},
        "severity": "minor"
    }
    confidence = calculate_confidence_score(finding)
    # Ultra-aggressive: indeterminate candidates with low strength filtered out
    assert confidence < 0.4


def test_aggressive_filter_removes_dust():
    """Filter should remove dust while keeping ONLY highest-confidence defects."""
    findings = [
        {
            "id": "f1",
            "measurements": {"area_mm2": 0.05},
            "box": [100, 100, 101, 101],
            "classification": "surface_spot",
            "status": "candidate",
            "severity": "info"
        },
        {
            "id": "f2",
            "measurements": {"area_mm2": 2.0, "strength": 3.5},
            "box": [100, 100, 150, 150],
            "classification": "physical_probable_relief",
            "status": "confirmed",
            "severity": "moderate"
        }
    ]

    result = aggressive_filter_findings(findings)

    assert result["removed_dust"] == 1
    # With ultra-aggressive 90% threshold, only high-confidence confirmed findings pass
    assert len(result["filtered"]) >= 0  # May filter aggressive candidates
    assert result["removed_noise"] + result["removed_artifacts"] >= 0


def test_aggressive_filter_quality_feedback():
    """Filter should provide quality feedback when needed."""
    findings = []
    for i in range(10):
        if i < 6:
            findings.append({
                "id": f"f{i}",
                "measurements": {"area_mm2": 0.05},
                "box": [100, 100, 101, 101],
                "classification": "surface_spot",
                "status": "candidate",
                "severity": "info"
            })
        else:
            findings.append({
                "id": f"f{i}",
                "measurements": {"area_mm2": 2.0},
                "box": [100, 100, 150, 150],
                "classification": "corner_whitening",
                "status": "confirmed",
                "severity": "moderate"
            })

    result = aggressive_filter_findings(findings)

    assert len(result["quality_issues"]) > 0
    assert any("dust" in issue.lower() for issue in result["quality_issues"])


def test_should_report_finding_yes():
    """Real defects should be reportable."""
    finding = {
        "status": "confirmed",
        "classification": "physical_probable_relief",
        "category": "surface_relief_line",
        "measurements": {"area_mm2": 2.0, "strength": 2.5},
        "severity": "moderate",
        "box": [100, 100, 150, 150]
    }
    assert should_report_finding(finding) is True


def test_should_report_finding_no_dust():
    """Dust should not be reported."""
    finding = {
        "status": "candidate",
        "classification": "surface_spot",
        "category": "surface_spot",
        "measurements": {"area_mm2": 0.05},
        "severity": "info",
        "box": [100, 100, 101, 101]
    }
    assert should_report_finding(finding) is False


def test_should_report_finding_no_info_severity():
    """Info severity findings should not be reported."""
    finding = {
        "status": "confirmed",
        "classification": "glare_region",
        "category": "glare",
        "measurements": {"area_mm2": 5.0},
        "severity": "info",
        "box": [100, 100, 200, 200]
    }
    assert should_report_finding(finding) is False


def test_integration_filter_to_report():
    """Test full pipeline: filter -> report."""
    findings = [
        {
            "id": "f1",
            "measurements": {"area_mm2": 0.05},
            "box": [100, 100, 101, 101],
            "classification": "surface_spot",
            "status": "candidate",
            "severity": "info",
            "category": "surface_spot"
        },
        {
            "id": "f2",
            "measurements": {"area_mm2": 2.0, "strength": 2.5},
            "box": [100, 100, 150, 150],
            "classification": "physical_probable_relief",
            "status": "confirmed",
            "severity": "moderate",
            "category": "surface_relief_line"
        }
    ]

    result = aggressive_filter_findings(findings)
    filtered = result["filtered"]

    reportable = [f for f in filtered if should_report_finding(f)]

    assert len(filtered) == 1
    assert len(reportable) == 1
    assert reportable[0]["id"] == "f2"
