"""Shared production camera, synthetic streams. No customer photographs."""
import pytest
from .test_photo_upload_lifecycle import chromium, static_url, FLIP_CAMERA


@pytest.mark.parametrize("stall", ["play", "clock"])
def test_frozen_stream_releases_camera(chromium, static_url, stall):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width":390,"height":844})
    try:
        page.add_init_script(FLIP_CAMERA)
        page.add_init_script("""HTMLMediaElement.prototype.play=()=>new Promise(()=>{});""" if stall=="play"
                             else """Object.defineProperty(HTMLMediaElement.prototype,'currentTime',{get:()=>0});""")
        page.route("**/api/smart",lambda r:r.fulfill(json={"enabled":True,"default":True}))
        page.goto(static_url)
        page.click("#smart-start")
        page.wait_for_function("tracks.length===1")
        expect(page.locator("#gc-again")).to_be_visible(timeout=12000)
        assert page.evaluate("tracks[0].readyState==='ended' && !front_full.files.length")
        page.click("#gc-close")
    finally:
        page.close()


def test_reverse_uses_original_and_rejection_never_submits(chromium, static_url):
    from playwright.sync_api import expect
    page=chromium.new_page(viewport={"width":390,"height":844})
    calls=[]
    errors=[]
    def check(route):
        body=route.request.post_data_buffer
        calls.append(body)
        front=b'front_full' in body and b'back_full' not in body
        route.fulfill(json={"accepted":front,"reason_code":"ready" if front else "duplicate_front",
                           "reason":"Flip your card."})
    try:
        page.on("pageerror",lambda exc: errors.append(str(exc)))
        page.route("**/api/smart",lambda r:r.fulfill(json={"enabled":True,"default":True}))
        page.route("**/api/photo/capture-check",check)
        page.route("**/api/analyze*",lambda r:(errors.append("unexpected submission"),r.abort()))
        page.add_init_script(FLIP_CAMERA)
        page.goto(static_url)
        page.click("#smart-start")
        page.wait_for_function("front_full.files.length===1")
        page.evaluate("window.flipped=true")
        expect(page.locator("#gc-use")).to_be_visible(timeout=20000)
        assert len(calls)==4
        assert all(b'name="primary"' in body and b'front_full.jpg' in body for body in calls[1:])
        assert page.evaluate("front_full.files.length===1 && !back_full.files.length && tracks[0].readyState==='ended'")
        assert not errors
    finally:
        page.close()


def test_front_objective_before_flip_is_not_a_grade(chromium, static_url):
    from playwright.sync_api import expect
    page=chromium.new_page(viewport={"width":375,"height":812})
    errors=[]
    try:
        page.on("pageerror",lambda exc: errors.append(str(exc)))
        page.route("**/api/smart",lambda r:r.fulfill(json={"enabled":True,"default":True}))
        page.route("**/api/photo/capture-check",lambda r:r.fulfill(json={
            "accepted":True,"scan":{"identified":False,"partial_identity":{"product":["Mosaic"]}}}))
        page.route("**/api/smart/check",lambda r:r.fulfill(json={
            "slots":["front_full"],"sides":{"front":{"ready":{"surface":False},
            "suggestions":[{"slot":"angled_1","priority":80,"category":"surface",
                            "message":"Move the light slightly left."}]}},
            "readiness":{"status":"ready_to_analyze","photographs":1}}))
        page.route("**/api/analyze*",lambda r:(errors.append("premature submit"),r.abort()))
        page.add_init_script(FLIP_CAMERA)
        page.goto(static_url)
        page.click("#smart-start")
        page.wait_for_function("front_full.files.length===1")
        expect(page.locator("#gc-help")).to_contain_text("Move the light slightly left.")
        assert page.evaluate("!back_full.files.length && tracks[0].readyState==='live'")
        page.click("#gc-close")
        assert page.evaluate("front_full.files.length===1 && tracks[0].readyState==='ended'")
        assert not errors
    finally:
        page.close()


def test_similar_back_with_changed_local_panel_reaches_validation(chromium, static_url):
    page=chromium.new_page(viewport={"width":390,"height":844})
    checks=[]
    def check(route):
        checks.append(route.request.post_data_buffer)
        route.fulfill(json={"accepted":True})
    try:
        page.route("**/api/smart",lambda r:r.fulfill(json={"enabled":True,"default":True}))
        page.route("**/api/photo/capture-check",check)
        page.route("**/api/smart/check",lambda r:r.abort())
        # Same layout except a small high-contrast printed panel.
        page.add_init_script(FLIP_CAMERA.replace("160,200,460,290", "300,375,100,125"))
        page.goto(static_url)
        page.click("#smart-start")
        page.wait_for_function("front_full.files.length===1")
        page.wait_for_timeout(1100)
        assert len(checks)==1
        page.evaluate("window.flipped=true")
        page.wait_for_function("back_full.files.length===1",timeout=6500)
        assert len(checks)==2 and b'name="primary"' in checks[-1]
    finally:
        page.close()
