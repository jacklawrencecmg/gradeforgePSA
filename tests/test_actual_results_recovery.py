"""P0 recovery: preserve evidence without upgrading unsupported condition."""
from gradeforge.gem import analyze_gem

def _report(roi_state, outline_only=True, value=0.12, sources=None):
    side = {"ok": True, "centering": {"measurable": False}, "findings": [], "completeness": {"rois": [
        {"id": "corner_tl", "inspectable": roi_state, "reasons": ["Appearance unavailable"]}
    ]}, "wear": {"corners": [{"id": "tl", "outline_only": outline_only, "radius_mm": value, "measurement_sources": sources or {}}]}}
    # Use the actual characteristic builder, isolating downstream aggregation.
    from unittest.mock import patch
    with patch("gradeforge.gem._experimental_diagnostics", return_value={}), patch("gradeforge.gem._assemble", side_effect=lambda result, std, sides, chars, *args: chars):
        return next(c for c in analyze_gem({"front": side}) if c["id"] == "front_corner_tl")

def test_uninspectable_corner_preserves_measured_outline():
    c = _report("no")
    assert c["status"] == "not_assessable"
    assert c["impact"] == "open"
    assert c["detail"]["radius_mm"] == 0.12
    assert c["roi_state"] == "no"

def test_no_outline_only_measurement_not_invented():
    c = _report("no", outline_only=False)
    assert c["detail"] is None
    assert c["status"] == "not_assessable"

def test_partial_corner_preserves_existing_limitation():
    c = _report("partial")
    assert c["status"] == "limited"
    assert c["detail"]["radius_mm"] == 0.12

def test_invalid_outline_measurements_are_not_reported():
    for value in (float("nan"), float("inf"), -0.1, True, None):
        assert _report("no", value=value)["detail"] is None

def test_registered_alternative_preserves_provenance():
    sources = {"radius_mm": [{"role": "light1", "sha256": "a"*64, "value": 0.12,
                              "source_region": "tl", "source_rotation_deg": 0}]}
    c = _report("partial", outline_only=False, sources=sources)
    assert c["detail"]["measurement_sources"] == sources["radius_mm"]
    assert c["status"] == "limited"
    assert c["impact"] == "open"
