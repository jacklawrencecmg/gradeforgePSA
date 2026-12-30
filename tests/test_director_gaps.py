"""Small ledger controls for the director, independent of detector sensitivity."""
import pytest

from gradeforge.smart_capture import advise
from .test_smart_capture import _director_result
from .test_photo_upload_lifecycle import chromium, make_photo


def _stack():
    result = _director_result()
    result["view_analysis"].append(dict(role="light1", usable=True, region_verified=True,
                                        landmark_validation={"verified": True}))
    result["view_analysis"][0]["checks"] = {
        key: dict(status="evaluated", value=0, compared_views=["primary", "light1"])
        for key in ("surface_relief_line", "surface_relief_dipole")}
    return result


def review(result):
    return advise("back", result, {"back_full", "back_light_1"}, [])


@pytest.mark.parametrize("mutation", ["failed", "missing", "unverified", "unrelated"])
def test_ready_requires_both_relief_checks_on_verified_directional_views(mutation):
    result = _stack()
    assert review(result)["ready"]["surface"]
    checks = result["view_analysis"][0]["checks"]
    if mutation == "failed":
        checks["surface_relief_dipole"] = {"status": "failed"}
    elif mutation == "missing":
        del checks["surface_relief_dipole"]
    elif mutation == "unverified":
        result["view_analysis"][1]["landmark_validation"]["verified"] = False
    else:
        checks["surface_relief_dipole"]["compared_views"] = ["primary", "macro1"]
    answer = review(result)
    assert not answer["ready"]["surface"]
    if mutation == "failed":
        assert not answer["suggestions"] and answer["limitations"]
    else:
        assert answer["suggestions"][0]["slot"] == "back_light_1"
        assert "back_dents" in answer["suggestions"][0]["targets"]


def test_resolved_scratch_is_not_an_expected_gain_from_another_exposure():
    result = _stack()
    result["view_analysis"][0]["checks"]["surface_relief_dipole"] = {"status": "unable_to_assess"}
    item = review(result)["suggestions"][0]
    assert item["targets"] == ["back_dents"]
    assert "dent" in item["message"]


def test_reverse_mark_requires_local_inspection_only_once():
    result = _stack()
    result["findings"] = [{"target": "artwork", "severity": "moderate",
                           "classification": "indeterminate_angle_dependent"}]
    answer = review(result)
    assert not answer["ready"]["surface"]
    assert [s["slot"] for s in answer["suggestions"]] == ["back_closeup"]
    with_detail = advise("back", result, {"back_full", "back_light_1", "back_closeup"}, [])
    assert not with_detail["suggestions"] and with_detail["limitations"]
    result["findings"][0]["classification"] = "artifact_glare"
    assert review(result)["ready"]["surface"]


def test_supplement_stops_after_unchanged_retake_and_resumes_on_progress(chromium, app_url):
    """Exercise actual upload revisions with a controlled unchanged evidence gap."""
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    try:
        page.goto(app_url)
        page.click("#mode-smart")
        page.evaluate("""() => {
            const original = fetch;
            window.step = 0;
            window.fetch = (url,options) => {
                if(url!=='/api/smart/check')return original(url,options);
                const slots = [...options.body.keys()].filter(k=>options.body.get(k) instanceof File).sort();
                const sides = {};
                for(const side of ['front','back']){
                    if(!slots.includes(side+'_full')) continue;
                    const targets=window.step===3?['back_dents']:['back_dents','back_linear_marks'];
                    const ready={centering:true,corners:true,edges:true,surface:side==='front'};
                    const suggestions=side==='front'?[]:[{category:'surface',priority:74,
                        slot:'back_light_1',message:'Move the light',targets}];
                    sides[side]={ready,suggestions,structure:'visible_outline_only'};
                }
                return Promise.resolve(Response.json({slots,sides}));
            };
        }""")
        for slot in ("front_full", "back_full"):
            page.locator("#"+slot).set_input_files(make_photo())
        expect(page.locator("#smart-guidance")).to_contain_text("Move the light")
        for step in (1, 2, 3):
            page.evaluate("v=>window.step=v", step)
            page.locator("#back_light_1").set_input_files(make_photo())
            expect(page.locator("#smart-evidence")).to_have_attribute("aria-busy", "false")
            if step == 2:
                expect(page.locator("#smart-guidance")).to_contain_text("same evidence")
                expect(page.locator("#smart-start")).to_be_hidden()
                expect(page.locator("#smart-scope")).to_contain_text("Limited assessment")
                expect(page.locator("#go")).to_be_enabled()
                assert page.evaluate("photoInputs.filter(p=>p.files.length).length") == 3
            else:
                expect(page.locator("#smart-start")).to_be_visible()
                expect(page.locator("#smart-guidance")).to_contain_text("Move the light")
    finally:
        page.close()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, True, "0", 0.5])
def test_invalid_dent_count_is_processing_failure_not_retake(value):
    result = _stack()
    result["view_analysis"][0]["checks"]["surface_relief_dipole"]["value"] = value
    advice = review(result)
    assert not advice["ready"]["surface"]
    assert not advice["suggestions"]
    assert any("interrupted" in text for text in advice["limitations"])


def test_partial_centering_does_not_require_replacing_a_valid_primary():
    result = _stack()
    result["centering"] = dict(measurable=False, conflicting_axes=["lr"],
                               partial_axes={"tb": dict(split=[51, 49], uncertainty_pct=1)})
    advice = review(result)
    assert not advice["ready"]["centering"]
    assert advice["ready"]["surface"]
    assert not advice["suggestions"]
    assert any("left/right" in text and "top/bottom" in text for text in advice["limitations"])
