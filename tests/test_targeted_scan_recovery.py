"""Targeted retakes must preserve usable observations."""
import pytest

from gradeforge.smart_capture import advise
from .test_director_gaps import _stack


@pytest.mark.parametrize("invalid", ["light1", "light2"])
def test_preserve_verified_direction_when_registration_is_incomplete(invalid):
    result = _stack()
    reg = result["registration"]
    reg["lighting"] = [{"role": role, "ok": True} for role in ("light1", "light2")]
    reg["lighting_stack"]["illumination"]["light2"] = {"directional": True}
    result["view_analysis"].append(dict(role="light2", usable=True, region_verified=True,
                                        landmark_validation={"verified": True}))
    result["view_analysis"][int(invalid[-1])]["landmark_validation"]["verified"] = False
    checks = result["view_analysis"][0]["checks"]
    checks["surface_relief_dipole"] = dict(status="unable_to_assess")
    checks["surface_relief_line"]["compared_views"] = ["primary", "light1", "light2"]
    advice = advise("front", result, {"front_full", "angled_1", "angled_2"}, [])
    assert not advice["ready"]["surface"]
    assert [s["slot"] for s in advice["suggestions"]] == ["angled_" + invalid[-1]]
    assert advice["suggestions"][0]["targets"] == ["front_dents"]


@pytest.mark.parametrize("side,slot,region", [("front", "detail", "surface"), ("back", "back_closeup", None)])
def test_unmatched_surface_detail_gets_one_targeted_retry(side, slot, region):
    result = _stack()
    result["findings"] = [{"target": "artwork", "classification": "indeterminate_angle_dependent",
                           "severity": "moderate"}]
    result["registration"]["macros"] = [{"slot": region, "registered": False}]
    supplied = {side+"_full", slot, "angled_1" if side == "front" else "back_light_1"}
    advice = advise(side, result, supplied, [])
    assert [s["slot"] for s in advice["suggestions"]] == [slot]
    assert "surrounding artwork" in advice["suggestions"][0]["message"]
    result["registration"]["macros"][0]["registered"] = True
    advice = advise(side, result, supplied, [])
    assert not advice["suggestions"]
    assert not advice["ready"]["surface"]
    assert advice["limitations"]


@pytest.mark.parametrize("target", ["edge_top", "corner_bl", "artwork"])
def test_confirmed_findings_do_not_require_reconfirmation(target):
    result = _stack()
    result["findings"] = [{"target": target, "severity": "moderate", "status": "confirmed"}]
    supplied = {"front_full", "angled_1"}
    assert not advise("front", result, supplied, [])["suggestions"]
    result["findings"].append({"target": target, "severity": "minor", "status": "candidate"})
    assert advise("front", result, supplied, [])["suggestions"]


@pytest.mark.parametrize("used", ["light1", "light2"])
def test_preserve_only_light_actually_used_by_successful_check(used):
    result = _stack()
    reg = result["registration"]
    reg["lighting"] = [{"role": role, "ok": True} for role in ("light1", "light2")]
    reg["lighting_stack"]["illumination"]["light2"] = {"directional": True}
    result["view_analysis"].append(dict(role="light2", usable=True, region_verified=True,
                                        landmark_validation={"verified": True}))
    checks = result["view_analysis"][0]["checks"]
    checks["surface_relief_line"]["compared_views"] = ["primary", used]
    checks["surface_relief_dipole"] = dict(status="unable_to_assess")
    advice = advise("front", result, {"front_full", "angled_1", "angled_2"}, [])
    assert [s["slot"] for s in advice["suggestions"]] == ["angled_2" if used == "light1" else "angled_1"]
