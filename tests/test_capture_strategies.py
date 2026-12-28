"""Exercise actual file controls, strategy changes, draft ownership and camera handoff."""
import pytest
from playwright.sync_api import expect
from .test_photo_upload_lifecycle import chromium, make_photo


def _start(page, url, enabled):
    page.route("**/api/smart", lambda route: route.fulfill(
        json={"enabled": True, "adaptive_profiles": enabled}))
    page.goto(url)
    page.click("#mode-smart")


def test_capture_strategy_is_opt_in(chromium, app_url):
    page = chromium.new_page()
    try:
        _start(page, app_url, False)
        expect(page.locator("#capture-strategy")).to_be_hidden()
        assert "X-Capture-Strategy" not in page.evaluate("smartCapture.metrics()")
    finally:
        page.close()


@pytest.mark.parametrize("width", [390, 1440])
def test_strategies_keep_inventory_evidence_and_draft(chromium, app_url, width):
    page = chromium.new_page(viewport={"width":width,"height":844})
    try:
        _start(page, app_url, True)
        page.on("dialog", lambda dialog:dialog.accept())
        choice=page.locator("#capture-strategy")
        expect(choice).to_have_value("smart")
        # Only the evidence assessments are controlled. The actual upload
        # lifecycle, panel, session, and server-side draft routes are exercised.
        page.evaluate("""() => {
          const original=fetch;
          window.checks=0;
          window.fetch=(url,options)=>{
            if(url!=='/api/smart/check')return original(url,options);
            checks++;
            const slots=[...options.body.keys()].filter(k=>options.body.get(k) instanceof File).sort();
            const sides={};
            for(const side of ['front','back']){
              if(!slots.includes(side+'_full'))continue;
              const ready={centering:true,corners:true,edges:true,surface:false};
              const suggestions=side==='front'?
                  [{priority:75,category:'surface',slot:'angled_1',targets:['front_dents'],message:'Check front'}]:
                  slots.includes('back_light_1')?[]:
                  [{priority:74,category:'surface',slot:'back_light_1',
                    targets:['back_dents','back_linear_marks'],message:'Check back'}];
              sides[side]={ready,suggestions,structure:'visible_outline_only'};
            }
            return Promise.resolve(Response.json({slots,sides}));
          };
        }""")
        for slot in ("front_full", "back_full"):
            page.locator("#"+slot).set_input_files(make_photo())
        guide=page.locator("#smart-guidance")
        expect(guide).to_contain_text("Check front")
        expect(page.locator("#back_light_1")).to_have_count(0)
        choice.select_option("precision")
        expect(page.locator("#back_light_1")).to_have_count(1)
        expect(guide).to_contain_text("Check front")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        choice.select_option("quick")
        expect(guide).to_contain_text("Check back")
        assert page.evaluate("checks")==1
        assert page.evaluate("async()=> (await smartCapture.advance(back_full)).id")=="back_light_1"
        page.locator("#back_light_1").set_input_files(make_photo())
        expect(guide).to_contain_text("Screening paused")
        expect(page.locator("#smart-evidence")).to_contain_text("Photo recommended")
        assert page.evaluate("async()=> (await smartCapture.advance(back_light_1))===undefined")
        expect(page.locator("#go")).to_be_enabled()
        choice.select_option("smart")
        assert page.evaluate("async()=> (await smartCapture.advance(back_light_1)).id")=="angled_1"
        choice.select_option("precision")
        assert page.evaluate("smartCapture.metrics()['X-Capture-Strategy']")=="precision"
        page.click("#draft-save")
        expect(page.locator("#draft-status")).to_contain_text("Photos saved")
        page.reload()
        page.click("#mode-smart")
        page.click("#draft-resume")
        expect(page.locator("#draft-status")).to_contain_text("restored")
        expect(choice).to_have_value("precision")
        assert page.evaluate("photoInputs.filter(p=>p.files.length).length")==3
        page.click("#mode-comprehensive")
        expect(choice).to_be_hidden()
        assert page.evaluate("photoInputs.filter(p=>p.required).length")==13
        assert page.evaluate("photoInputs.filter(p=>p.files.length).length")==3
    finally:
        page.close()


def test_strategy_config_requires_both_switches(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from gradeforge.app import create_app
    from gradeforge.config import Settings
    monkeypatch.delenv("GRADEFORGE_ADAPTIVE_PROFILES", raising=False)
    assert Settings.from_env().adaptive_profiles is False
    monkeypatch.setenv("GRADEFORGE_ADAPTIVE_PROFILES","1")
    assert Settings.from_env().adaptive_profiles is True
    cfg=Settings(paywall=False,smart_capture=True,adaptive_profiles=True)
    with TestClient(create_app(tmp_path, cfg)) as client:
        assert client.get("/api/smart").json()["adaptive_profiles"] is True
        cfg.smart_capture=False
        assert "adaptive_profiles" not in client.get("/api/smart").json()
