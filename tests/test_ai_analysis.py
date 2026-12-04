"""Tests for top-of-the-line AI analysis of findings."""
import pytest
from gradeforge.smart_filtering import (
    analyze_all_findings_with_best_technology,
    should_impact_grade,
    get_finding_impact
)


def test_all_findings_analyzed():
    """All findings should be analyzed and scored, never discarded."""
    findings = [
        {
            "id": "f1",
            "classification": "surface_spot",
            "category": "surface_spot",
            "status": "candidate",
            "severity": "minor",
            "measurements": {"strength": 0.5, "area_mm2": 0.3}
        },
        {
            "id": "f2",
            "classification": "physical_probable_relief",
            "category": "surface_relief_line",
            "status": "confirmed",
            "severity": "moderate",
            "measurements": {"strength": 2.5, "area_mm2": 1.5}
        }
    ]
    
    photo_analysis = {"cardstock": {"found": False}, "texture": {"anomalies": []}}
    
    result = analyze_all_findings_with_best_technology(findings, photo_analysis)
    
    # All findings should be returned
    assert result["total_analyzed"] == 2
    assert len(result["findings"]) == 2
    
    # All findings should have AI confidence scores
    for f in result["findings"]:
        assert "ai_confidence" in f
        assert 0.0 <= f["ai_confidence"] <= 1.0


def test_weak_measurements_still_scored():
    """Even weak measurements should get AI confidence scores."""
    finding = {
        "id": "f1",
        "classification": "surface_spot",
        "category": "surface_spot",
        "status": "candidate",
        "severity": "minor",
        "measurements": {"strength": 0.1}  # Very weak
    }
    
    photo_analysis = {"cardstock": {"found": False}, "texture": {"anomalies": []}}
    
    result = analyze_all_findings_with_best_technology([finding], photo_analysis)
    
    # Finding should still be analyzed and scored
    assert len(result["findings"]) == 1
    assert "ai_confidence" in result["findings"][0]
    assert result["findings"][0]["ai_confidence"] >= 0.0


def test_unconfirmed_findings_scored():
    """Unconfirmed findings should still be scored by AI."""
    finding = {
        "id": "f1",
        "classification": "physical_probable_relief",
        "category": "surface_relief_line",
        "status": "candidate",  # Not confirmed
        "severity": "moderate",
        "measurements": {"strength": 1.5, "area_mm2": 1.0}
    }
    
    photo_analysis = {"cardstock": {"found": False}, "texture": {"anomalies": []}}
    
    result = analyze_all_findings_with_best_technology([finding], photo_analysis)
    
    assert len(result["findings"]) == 1
    # AI analysis should give it a reasonable confidence score
    assert result["findings"][0]["ai_confidence"] > 0.3


def test_should_impact_grade_uses_ai_confidence():
    """Grade impact decision should use AI confidence."""
    # High AI confidence
    finding_high = {"ai_confidence": 0.8}
    assert should_impact_grade(finding_high) is True
    
    # Low AI confidence
    finding_low = {"ai_confidence": 0.1}
    assert should_impact_grade(finding_low) is False
    
    # Threshold boundary
    finding_boundary = {"ai_confidence": 0.2}
    assert should_impact_grade(finding_boundary) is True


def test_get_finding_impact_returns_confidence():
    """Finding impact should be proportional to AI confidence."""
    finding = {"ai_confidence": 0.75}
    impact = get_finding_impact(finding)
    assert impact == 0.75
    
    finding2 = {"ai_confidence": 0.3}
    impact2 = get_finding_impact(finding2)
    assert impact2 == 0.3


def test_no_findings_returns_clean_card():
    """No findings should indicate a clean card with high confidence."""
    result = analyze_all_findings_with_best_technology([], {})
    
    assert result["total_analyzed"] == 0
    assert result["analysis_confidence"] == 1.0
    assert "clean" in result["summary"].lower()
