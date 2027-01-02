"""Regression coverage for the actual 23-slot analysis HTML (no live API writes)."""
from collections import Counter
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import shutil
import subprocess
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "gradeforge" / "static" / "index.html"


class Slots(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inputs = []
        self.single_form = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.single_form = a.get("id") == "form"
        if self.single_form and tag == "input" and a.get("type") == "file":
            self.inputs.append(a)

    def handle_endtag(self, tag):
        if tag == "form":
            self.single_form = False


def test_all_slots_and_api_mappings():
    parser = Slots()
    parser.feed(HTML.read_text(encoding="utf-8"))
    inputs = parser.inputs
    assert len(inputs) == 23
    assert len({a["id"] for a in inputs}) == 23
    assert sum("required" in a for a in inputs) == 13
    counts = Counter(a["name"] for a in inputs)
    for side in ("front", "back"):
        assert counts[side] == 1
        assert counts[side + "_macro"] == 1
        for slot in ("corner_tl", "corner_tr", "corner_bl", "corner_br",
                     "edge_top", "edge_right", "edge_bottom", "edge_left"):
            assert counts[f"shot__{side}__{slot}"] == 1
    assert counts["front_light"] == 2
    assert counts["shot__front__surface"] == 1


def test_scripts_parse(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for JS syntax checking")
    source = HTML.read_text(encoding="utf-8")
    scripts = re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script>", source)
    for i, script in enumerate(scripts):
        if not script.strip():
            continue
        js = tmp_path / f"inline-{i}.js"
        js.write_text(script, encoding="utf-8")
        subprocess.run([node, "--check", str(js)], check=True, capture_output=True)
    subprocess.run([node, "--check", str(HTML.parent / "analysis_progress.js")],
                   check=True, capture_output=True)


@pytest.fixture(scope="module")
def static_url():
    handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT / "gradeforge"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/static/index.html"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture(scope="module")
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


def make_photo():
    # Deterministic test photo, not a real card. Only exercises upload/preview.
    from io import BytesIO
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (800, 1100), "#c0d8d0")
    draw = ImageDraw.Draw(img)
    for y in range(0, 1100, 50):
        draw.rectangle((50, y, 750, y + 20), fill="#345770")
    output = BytesIO()
    img.save(output, "PNG")
    return {"name": "test-card.png", "mimeType": "image/png", "buffer": output.getvalue()}


@pytest.mark.parametrize("width", [1920, 1440, 1024, 768, 390, 375])
def test_photo_lifecycle(chromium, static_url, width):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.goto(static_url, wait_until="domcontentloaded")
        expect(page.locator("#form .upload-frame")).to_have_count(23)
        expect(page.locator("#photo-readiness")).to_be_visible()
        expect(page.locator("#ggiq-ready-count")).to_have_text("0 / 13")
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("0 / 23")
        expect(page.locator("#ggiq-ready-required-uploaded")).to_have_text("0 / 13")
        expect(page.locator("#ggiq-ready-optional-uploaded")).to_have_text("0 / 10")
        expect(page.locator('#form [data-photo-requirement="required"] .ggiq-photo-required')).to_have_count(13)
        expect(page.locator('#form [data-photo-requirement="optional"] .ggiq-photo-optional')).to_have_count(10)
        assert page.evaluate("""Array.from(document.querySelectorAll('#form .upload-area input[type=file]')).every(input => input.closest('.ggiq-upload-card').dataset.photoRequirement === (input.required ? 'required' : 'optional') && document.getElementById(input.getAttribute('aria-describedby').split(' ').at(-1)).textContent === (input.required ? 'Required' : 'Optional'))""")
        expect(page.locator("#ggiq-ready-progress")).to_have_attribute("max", "13")
        assert page.evaluate("document.querySelector('.general-instructions').nextElementSibling.id === 'photo-readiness'")
        assert page.evaluate("document.getElementById('photo-readiness').nextElementSibling.classList.contains('photo-section')")

        for area in page.locator("#form .upload-frame").all():
            expect(area).to_be_visible()
            size = area.bounding_box()
            assert size["height"] >= 270 and size["width"] >= 200
        photo = make_photo()
        front = page.locator("#front_full")
        back = page.locator("#back_full")
        expect(page.locator("#go")).to_be_disabled()
        front.set_input_files(photo)
        back.set_input_files(photo)
        first = front.locator("xpath=ancestor::div[contains(@class, 'upload-item-left')]")
        second = back.locator("xpath=ancestor::div[contains(@class, 'upload-item-left')]")
        expect(first.locator(".upload-frame img")).to_be_visible()
        expect(second.locator(".upload-frame img")).to_be_visible()
        expect(first.locator(".photo-status")).not_to_have_attribute("data-state", "pending")
        expect(second.locator(".photo-status")).not_to_have_attribute("data-state", "pending")
        expect(page.locator("#ggiq-ready-count")).to_have_text("2 / 13")
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("2 / 23")
        expect(page.locator("#ggiq-ready-required-uploaded")).to_have_text("2 / 13")
        expect(page.locator("#ggiq-ready-optional-uploaded")).to_have_text("0 / 10")
        expect(page.locator("#ggiq-ready-progress")).to_have_attribute("value", "2")
        expect(first.locator(".photo-quality-gauge")).to_be_visible()
        button = first.get_by_role("button", name="Remove Front Full photo")
        expect(button).to_be_visible()
        preview = first.locator(".upload-frame img")
        preview.click()
        viewer = page.locator("#photo-viewer")
        expect(viewer).to_be_visible()
        viewer.get_by_text("Zoom").click()
        expect(viewer.locator("img")).to_have_class("magnified")
        page.keyboard.press("Escape")
        expect(viewer).to_be_hidden()
        expect(page.locator("#photo-brief")).to_contain_text("Required photos: 2 of 13")
        frame_box = first.locator(".upload-frame").bounding_box()
        assert button.bounding_box()["y"] >= frame_box["y"] + frame_box["height"]
        button.click()
        expect(first.locator(".upload-placeholder")).to_be_visible()
        expect(first.locator(".upload-frame img")).to_be_hidden()
        expect(second.locator(".upload-frame img")).to_be_visible()
        assert front.evaluate("(el) => el.files.length") == 0
        expect(page.locator("#ggiq-ready-count")).to_have_text("1 / 13")
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("1 / 23")
        expect(page.locator("#ggiq-ready-required-uploaded")).to_have_text("1 / 13")
        optional = page.locator('#form .upload-area input[type="file"]:not([required])').first
        optional.set_input_files(photo)
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("2 / 23")
        expect(page.locator("#ggiq-ready-optional-uploaded")).to_have_text("1 / 10")
        expect(page.locator("#ggiq-ready-count")).to_have_text("1 / 13")
        front.set_input_files(photo)
        expect(first.locator(".upload-frame img")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#clear-photos").click()
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("0 / 23")
        expect(page.locator("#clear-photos")).to_be_hidden()
        assert not errors, errors
    finally:
        page.close()


def test_analysis_submission_includes_every_photo(chromium, static_url):
    from playwright.sync_api import expect
    page = chromium.new_page()
    requests = []
    try:
        page.route("**/api/analyze/start?*", lambda route: route.fulfill(
            json={"analysis_id": "regression-test"}))
        page.route("**/api/analyze/regression-test/progress", lambda route: route.fulfill(
            json={"overall_progress": 0, "stages": [], "total_photos": 23}))
        def respond(route):
            requests.append(route.request.post_data_buffer)
            route.fulfill(json={
                "gem": {"most_likely": {"grade": 9}, "grade_ceiling": {"conservative": 9, "optimistic": 9}},
                "assessment": {"inspection_coverage": {"assessed": 8, "total": 10}},
                "analysis_confidence": {"score": 80, "classification": "High Confidence", "projection_supported": True, "features_evaluated": 8, "features_total": 10, "required_photos_usable": 13, "required_photos": [{}] * 13},
            })
        page.route("**/api/analyze?*", respond)
        page.goto(static_url, wait_until="domcontentloaded")
        photo = make_photo()
        for field in page.locator('#form input[type="file"]').all():
            field.set_input_files(photo)
        for status in page.locator("#form .photo-status").all():
            expect(status).not_to_have_attribute("data-state", "pending")
        page.locator("#card_description").select_option(index=1)
        page.locator("#card_condition").select_option(index=1)
        expect(page.locator("#ggiq-ready-count")).to_have_text("13 / 13")
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("23 / 23")
        expect(page.locator("#ggiq-ready-required-uploaded")).to_have_text("13 / 13")
        expect(page.locator("#ggiq-ready-optional-uploaded")).to_have_text("10 / 10")
        expect(page.locator("#photo-readiness")).to_have_attribute("data-state", "complete")
        page.locator("#go").click()
        expect(page.get_by_text("Projected PSA Grade", exact=True)).to_be_visible()
        expect(page.get_by_text("Analysis Confidence Score", exact=True)).to_be_visible()
        expect(page.locator(".report-lead .ggiq-grade")).to_have_text("9")
        expect(page.locator(".report-lead")).not_to_contain_text("80%")
        assert len(requests) == 1
        assert requests[0].count(b'filename="test-card.png"') == 23
        assert b'name="shot__front__edge_left"' in requests[0]
        assert b'name="shot__back__edge_left"' in requests[0]
    finally:
        page.close()

def test_bulk_upload_interface_uses_backend(chromium, static_url):
    from playwright.sync_api import expect
    page=chromium.new_page(viewport={"width":390,"height":844})
    try:
        page.route("**/api/batch",lambda route:route.fulfill(json={"count":1,"results":[{"id":"abc123","card":"card01","status":"ceilings_only","conservative":8,"optimistic":9,"psa10":"ruled_out"}]}))
        page.goto(static_url,wait_until="domcontentloaded")
        page.locator('[data-tab="bulk-uploads"]').click()
        page.locator("#ggiq-batch-file").set_input_files({"name":"cards.zip","mimeType":"application/zip","buffer":b"test fixture"})
        page.locator("#ggiq-batch-submit").click()
        expect(page.locator("#ggiq-batch-rows")).to_contain_text("card01")
        expect(page.locator("#ggiq-batch-rows")).to_contain_text("8–9")
        expect(page.locator("#ggiq-batch-export")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        page.close()

def test_card_intelligence_scenarios_and_history(chromium, static_url):
    from playwright.sync_api import expect
    page=chromium.new_page(viewport={"width":390,"height":844})
    try:
        page.goto(static_url,wait_until="domcontentloaded")
        page.locator('[data-tab="card-intelligence"]').click()
        for key,value in {"raw":"100","gem":"250","other":"100","cost":"30","fee":"10","prob":"50"}.items():
            page.locator("#ci-"+key).fill(value)
        page.locator("#ci-calculate").click()
        expect(page.locator("#ci-economics")).to_contain_text("$37.50")
        page.fill("#ci-insurance", "2.50")
        page.fill("#ci-extra", "3")
        page.click("#ci-calculate")
        expect(page.locator("#ci-economics")).to_contain_text("$32.00")
        expect(page.locator("#ci-economics")).to_contain_text("break even: $139.45")
        page.fill("#ci-fee", "100")
        page.click("#ci-calculate")
        expect(page.locator("#ci-economics")).to_contain_text("Neither scenario is profitable")
        expect(page.locator("#ci-economics")).not_to_contain_text("Infinity")
        page.fill("#ci-extra", "-1")
        page.click("#ci-calculate")
        expect(page.locator("#ci-economics")).to_contain_text("nonnegative")
        page.evaluate("""localStorage.setItem('ggiq-local-history-v1', JSON.stringify(['old123']))""")
        page.evaluate("window.GGIQHistory.remember('abc123')")
        page.locator("#ci-history-refresh").click()
        expect(page.locator("#ci-history")).to_contain_text("abc123")
        expect(page.locator("#ci-history")).to_contain_text("old123")
        page.locator("#ci-history-clear").click()
        expect(page.locator("#ci-history-status")).to_contain_text("No analysis")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        page.close()


@pytest.mark.parametrize("width", [390, 1440])
def test_comprehensive_browser_to_saved_report(chromium, app_url, monkeypatch, width, record_property):
    """No API stubs. Check ordering, evidence and persistence through the actual mobile form."""
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    from gradeforge.cv.view_analysis import CHECKS

    machine = "0123456789abcd"
    monkeypatch.setenv("FLY_MACHINE_ID", machine)
    context = chromium.new_context(base_url=app_url, viewport={"width": width, "height": 844})
    try:
        page = context.new_page()
        errors = []
        polls = []
        page.on("request", lambda r: polls.append(r.headers.get("fly-force-instance-id"))
                if r.url.endswith("/progress") else None)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(app_url, wait_until="domcontentloaded")
        for field, data in comprehensive_photos().items():
            page.locator("#" + field).set_input_files({"name": field + ".jpg", "mimeType": "image/jpeg", "buffer": data})
        if width == 390:
            page.locator("#card_description").select_option(index=1)
            page.locator("#card_condition").select_option(index=1)
        else:
            assert not page.locator("#form select:required").count()
        expect(page.locator("#go")).to_be_enabled(timeout=35000)
        # Capture the real upstream response before delivering it to the page,
        # which may immediately navigate and evict Chromium response bodies.
        captured = []
        def retain_analysis(route):
            upstream = route.fetch(timeout=120000, max_redirects=0)
            body = upstream.body()
            captured.append((upstream.status, body))
            route.fulfill(response=upstream, body=body)
        page.route("**/api/analyze?*", retain_analysis)
        with page.expect_response("**/api/analyze?*", timeout=120000) as response:
            page.locator("#go").click()
        assert len(captured) == 1
        status, body = captured[0]
        assert response.value.ok and 200 <= status < 300, body[:300]
        assert response.value.request.headers.get("fly-force-instance-id") == machine
        assert polls and set(polls) == {machine}
        import json
        result = json.loads(body)
        assert result["analysis_instance"] == machine
        assert result["integrity"]["requested"] == "comprehensive"
        assert result["integrity"]["verified_photos"] == 23
        assert sum(v["required"] for v in result["photo_analysis"]["photos"]) == 13
        assert all(v["capture_method"] == "library" for v in result["photo_analysis"]["photos"])
        assert result["photos"]["totals"] == {"uploaded": 23, "used": 23, "not_used": 0}
        assert result["processing"]["photos_processed"] == result["processing"]["photos_received"] == 23
        ledger = result["photo_analysis"]
        assert ledger["photo_count"] == ledger["photos_used"] == 23
        assert ledger["counts"]["failed"] == 0
        assert sum(ledger["counts"].values()) == 23 * len(CHECKS)
        # The controlled 23-photo fixture includes native pixels, opposite light
        # angles, full cards, individual corners and edges. Check actual outputs.
        assert ledger["unique_checks_evaluated"] == len(set(CHECKS)) == 90
        measured = {key for row in ledger["photos"] for key, value in row["checks"].items()
                    if value["status"] == "evaluated" and value.get("value") is not None}
        assert measured == set(CHECKS)
        assert len({row["sha256"] for row in ledger["photos"]}) == 23
        assert result["analysis_confidence"]["required_photos_usable"] == 13
        assert result["front"]["registration"]["lighting"][1]["rotation_deg"] == 180
        for side in ("front", "back"):
            views = result[side]["view_analysis"]
            assert all("local_inspection" in row for row in views)
            full = next(row for row in views if row["role"] == "macro1")
            assert "independent_condition" in full
            assert full["checks"]["centering_horizontal"]["status"] == "evaluated"
            assert all(row["checks"]["registered_ssim"]["status"] == "evaluated" for row in views[1:])
        progress_id = response.value.url.split("progress_id=")[1]
        progress = page.request.get("/api/analyze/" + progress_id + "/progress").json()
        assert progress["photos_processed"] == 23 and progress["is_complete"]
        assert progress["features_evaluated"] == ledger["unique_checks_evaluated"]
        assert progress["total_features"] == len(CHECKS)
        saved = page.request.get("/api/history/" + result["id"]).json()["result"]
        assert saved["photo_analysis"] == ledger
        twin = saved["digital_twin"]
        assert twin == result["digital_twin"]
        assert twin["assessment_id"] == result["id"]
        assert twin["verified_originals"] == 23
        viewer = page.locator("#card-twin")
        viewer.locator("summary").first.click()
        for face in ("front", "back"):
            if face == "back":
                viewer.get_by_label("Card side").select_option(face)
            img = viewer.locator("img")
            expect(img).to_have_attribute("alt", "Rectified "+face+" photograph")
            expect(img).to_be_visible()
            assert img.evaluate("i=>[i.naturalWidth,i.naturalHeight]") == twin["sides"][face]["geometry"]["canvas"]
        viewer.locator("summary").first.click()
        expect(page.locator("#psa-data")).to_be_visible()
        expect(page.locator(".photo-inspection")).to_have_count(23)
        expect(page.locator(".condition-grid > div")).to_have_count(4)
        expect(page.get_by_text("What may be limiting your grade?")).to_be_visible()
        details = page.locator("#grade-details")
        assert not details.evaluate("d=>d.open")
        details.get_by_text("View detailed analysis",exact=True).click()
        methods = page.locator(".research-methods")
        expect(methods.locator("summary")).to_contain_text("of 25 evaluated")
        methods.locator("summary").click()
        expect(methods.locator("li")).to_have_count(25)
        methods.locator("summary").click()
        page.get_by_text("Photo-by-photo inspection", exact=False).first.click()
        page.locator(".photo-inspection summary").first.click()
        expect(page.locator(".photo-inspection .ggiq-heatmap").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert saved["identification"]["revision"] == 1
        assert saved["processing"]["identification_seconds"] >= 0
        expect(page.locator("#ci-result")).to_be_visible()
        assert result["precision"]["additional_checks"] == 24
        assert result["precision"]["measured"] >= 20
        assert not result["precision"]["failed_sides"]
        assert result["precision"]["distribution"] is None
        signal = page.locator("#ci-result summary",has_text="Precision evidence")
        signal.click()
        page.get_by_role("button",name="Inspect original").first.click()
        expect(page.locator("#ci-result canvas").first).to_be_visible()
        page.get_by_role("button",name="Hide marker").first.click()
        page.get_by_role("button",name="Show marker").first.click()
        signal.click()
        outcome = page.locator("#ci-result summary",has_text="Record an actual PSA grade")
        outcome.click()
        page.get_by_label("PSA grade (1–10",exact=False).fill("8.5")
        page.get_by_role("button",name="Save actual grade").click()
        expect(page.locator("#ci-result")).to_contain_text("user reported · private")
        page.once("dialog",lambda d:d.accept())
        page.get_by_role("button",name="Withdraw and delete outcome").click()
        expect(page.locator("#ci-result")).to_contain_text("No grade recorded")
        outcome.click()
        page.get_by_text("Correct card details",exact=True).click()
        for key, val in {"subject":"Shohei Ohtani","manufacturer":"Topps","year":"2024",
                         "product":"Chrome","number":"1","parallel":"Gold Wave","finish":"Chrome"}.items():
            page.locator(f'#ci-result [name="{key}"]').fill(val)
        # Retain the actual upstream body before Chromium can evict it.
        identity_responses = []
        def retain_identity(route):
            upstream = route.fetch(timeout=120000, max_redirects=0)
            body = upstream.body()
            identity_responses.append((upstream.status, body))
            route.fulfill(response=upstream, body=body)
        page.route("**/api/history/*/identity", retain_identity)
        try:
            with page.expect_response("**/api/history/*/identity") as correction:
                page.get_by_role("button",name="Save for this analysis").click()
            assert correction.value.ok
            assert correction.value.request.headers.get("fly-force-instance-id") == machine
            assert len(identity_responses) == 1
            status, body = identity_responses[0]
            assert 200 <= status < 300
            import json
            updated = json.loads(body)
        finally:
            page.unroute("**/api/history/*/identity", retain_identity)
        assert updated["identification"]["revision"] == 2
        assert "Refractor" in updated["inspection_profile"]["profiles"]
        assert updated["photo_analysis"] == ledger
        endpoint = "/api/history/" + result["id"] + "/identity"
        stale = {"revision":1, "fields":{"subject":"Stale update"}}
        assert page.request.post(endpoint, data=stale).status == 409
        stranger = chromium.new_context(base_url=app_url)
        try:
            assert stranger.request.post(endpoint, data={**stale, "revision":2}).status == 403
        finally:
            stranger.close()
        expect(page.locator("#ci-result")).to_contain_text("Card confirmed by you")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        url = page.locator("#ci-result a",has_text="Open Card Economics").get_attribute("href")
        economics = context.new_page()
        assert economics.context == page.context
        from time import monotonic
        from urllib.parse import urlsplit, parse_qs
        started = monotonic()
        requests, exceptions = [], []
        def elapsed():
            return round((monotonic() - started) * 1000, 2)
        def relevant(req):
            return "/api/history/" in req.url or "/static/identity.js" in req.url
        def request_event(req):
            if relevant(req):
                requests.append(dict(event="request", url=req.url, method=req.method,
                                     machine=req.headers.get("fly-force-instance-id"), ms=elapsed()))
        def response_event(resp):
            if relevant(resp.request):
                requests.append(dict(event="response", url=resp.url, status=resp.status,
                                     ms=elapsed(), timing=resp.request.timing))
        def failed_event(req):
            if relevant(req):
                requests.append(dict(event="failed", url=req.url, failure=req.failure, ms=elapsed()))
        economics.on("request", request_event)
        economics.on("response", response_event)
        economics.on("requestfailed", failed_event)
        economics.on("pageerror", lambda error: exceptions.append(dict(error=str(error), ms=elapsed())))
        economics.on("console", lambda msg: exceptions.append(dict(error=msg.text, ms=elapsed())) if msg.type == "error" else None)
        try:
            economics.goto(url)
            expect(economics.locator("#ci-economics-report")).to_contain_text("Shohei Ohtani")
            assert economics.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        finally:
            try:
                state = economics.evaluate("""() => {
                    const p = document.getElementById('ci-economics-report');
                    return {ready:document.readyState, identityScript:typeof window.GemIdentity,
                            panel:p ? {hidden:p.hidden,text:p.textContent,html:p.innerHTML} : null};
                }""")
            except Exception as exc:
                state = dict(snapshot_error=str(exc))
            try:
                record_property("card_economics_diagnostic", json.dumps(dict(
                    viewport=width, saved_url=url, actual_url=economics.url,
                    report_id=result["id"], fragment=parse_qs(urlsplit(url).fragment),
                    expected_machine=machine, requests=requests, exceptions=exceptions,
                    rendering=state, elapsed_ms=elapsed()), allow_nan=False))
            finally:
                economics.close()
        page.reload(wait_until="domcontentloaded")
        page.locator('[data-tab="card-intelligence"]').click()
        with page.expect_response("**/api/history/" + result["id"]) as history:
            page.get_by_role("button", name="Open report").click()
        assert history.value.ok
        expect(page.locator("#ci-result")).to_contain_text("Shohei Ohtani")
        assert history.value.request.headers.get("fly-force-instance-id") == machine
        expect(page.locator(".photo-inspection")).to_have_count(23)
        report = page.locator("#ci-result")
        report.get_by_text("Search card identities and variants", exact=True).click()
        search = report.locator(".gg-catalog")
        search.locator("input").first.fill("Bulbasaur #001/165")
        search.locator("input").last.fill("reverse holo")
        search.get_by_text("Search catalog", exact=True).click()
        identity_responses.clear()
        page.route("**/api/history/*/identity", retain_identity)
        try:
            with page.expect_response("**/api/history/*/identity") as chosen:
                search.get_by_text("Apply to this report", exact=True).click()
            assert chosen.value.ok
            assert len(identity_responses) == 1
            status, body = identity_responses[0]
            assert 200 <= status < 300
            revised = json.loads(body)
        finally:
            page.unroute("**/api/history/*/identity", retain_identity)
        assert revised["identification"]["revision"] == 3
        assert revised["identification"]["identity"]["finish"] == ["Reverse Holofoil"]
        assert revised["photo_analysis"] == ledger
        expect(report).to_contain_text("Bulbasaur")
        assert not errors
    finally:
        context.close()



def test_progress_routing_is_optional_and_expired_trackers_are_reclaimed(client, monkeypatch):
    from gradeforge.progress_tracker import get_progress_tracker

    monkeypatch.delenv("FLY_MACHINE_ID", raising=False)
    start = client.post("/api/analyze/start?total_photos=23").json()
    assert "analysis_instance" not in start
    old = start["analysis_id"]
    tracker = get_progress_tracker()
    tracker.get_progress(old).created_at -= 3601
    monkeypatch.setenv("FLY_MACHINE_ID", "invalid,instance")
    new = client.post("/api/analyze/start").json()
    assert "analysis_instance" not in new
    assert client.get(f"/api/analyze/{old}/progress").status_code == 404
    assert client.get(f"/api/analyze/{new['analysis_id']}/progress").status_code == 200


def test_validate_whole_card_and_reject_ambiguous_frames(client):
    import cv2
    import numpy as np
    from . import synth

    card, mask = synth.textured_side(3)
    photo = synth.photograph(cv2.convertScaleAbs(card, alpha=1.18), mask, scale=1.25, blur=.25)

    def submit(img, kind):
        response = client.post("/api/photo/validate", data={"photo_type": kind},
                               files={"photo": ("photo.jpg", synth.encode(img), "image/jpeg")})
        assert response.status_code == 200, response.text
        return response.json()

    good = submit(photo, "front_full")
    assert good["valid"] and good["can_analyze"] and good["status"] == "approved"
    assert good["metrics"]["card_width_px"] == pytest.approx(1250, abs=10)
    assert good["scores"]["visibility"] == 95
    ambiguous = submit(np.hstack([photo, photo]), "back_full")
    assert not ambiguous["valid"] and "Multiple cards" in ambiguous["issues"][0]
    assert ambiguous["corrections"]


def test_validate_closeup_uses_frame_optics_without_inventing_geometry(client):
    from . import synth

    card, _ = synth.textured_side(3)
    for i, data in enumerate((synth.encode(card[:600, :600]), synth.encode(card[:50, :50]), b"invalid")):
        response = client.post("/api/photo/validate", data={"photo_type": "corner"},
                               files={"photo": ("corner.jpg", data, "image/jpeg")})
        assert response.status_code == 200, response.text
        result = response.json()
        if i == 0:
            assert result["metrics"]["sharpness_var"] > 0
            assert result["metrics"]["scope"] == "frame"
            assert result["metrics"]["card_width_px"] is None
            assert result["scores"]["angle"] is None and result["scores"]["visibility"] is None
            assert result["scores"]["resolution"] >= 70
        else:
            assert result["status"] == "rejected" and result["corrections"]


def test_front_only_real_report_retains_upload(chromium, app_url):
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context = chromium.new_context(base_url=app_url, viewport={"width":375,"height":812})
    try:
        page = context.new_page()
        page.goto("/app")
        page.locator("#front_full").set_input_files(dict(name="front.jpg",mimeType="image/jpeg",
                                                        buffer=comprehensive_photos()["front_full"]))
        page.locator("#card_description").select_option(index=1)
        page.locator("#card_condition").select_option(index=1)
        expect(page.locator("#go")).to_be_disabled()
        with page.expect_response("**/api/analyze?*", timeout=90000) as response:
            page.locator("#partial-analysis").click()
        assert response.value.ok
        report = response.value.json()
        assert report["photo_analysis"]["photos_used"] == 1
        assert not report["analysis_confidence"]["projection_supported"]
        expect(page.locator(".report-lead")).to_contain_text("Not established")
        expect(page.locator(".report-lead .ggiq-grade")).to_have_count(0)
        assert page.locator("#front_full").evaluate("el=>el.files.length") == 1
    finally:
        context.close()


def test_guided_camera_streams_and_review(chromium, static_url):
    """Real browser video tracks from canvas. No camera hardware or remote images."""
    from playwright.sync_api import expect
    context = chromium.new_context(viewport={"width":375,"height":812})
    try:
        page = context.new_page()
        page.add_init_script("""
          window.tracks=[];
          window.scene='blank';
          Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{
            if(scene==='deny') throw new Error('denied');
            const c=document.createElement('canvas');
            c.width=800;c.height=1000;
            const g=c.getContext('2d');
            function paint(){
              g.fillStyle='#393738';g.fillRect(0,0,800,1000);
              if(scene==='blank')return;
              if(scene==='dark'||scene==='glare'){
                g.fillStyle=scene==='dark'?'#111':'white';g.fillRect(0,0,800,1000);return;
              }
              g.save();
              if(window.edgeFlip){g.translate(800,0);g.scale(-1,1);}
              if(window.edgeVertical){
                g.translate(168,0);g.transform(0,1,1,0,-210,0);g.scale(1.4,1);
              }
              if(scene==='rotated'){g.translate(400,500);g.rotate(.035);g.translate(-400,-500);}
              if(scene==='handheld' || scene==='sway'){
                const direction=Math.floor(performance.now()/165)%2 ? 1 : -1;
                g.translate(direction*(scene==='handheld'?2:22),0);
              }
              if(scene==='inset'){
                g.translate(400,500);g.scale(.92,.92);g.translate(-400,-500);
              }
              if(scene==='moving')g.translate(Math.random()*16,0);
              const points={
                closer:[[89,65],[711,65],[711,935],[89,935]],
                near:[[58,20],[742,20],[742,980],[58,980]],
                far:[[200,220],[600,220],[600,780],[200,780]],
                shifted:[[200,100],[772,100],[772,900],[200,900]],
                sideways:[[30,235],[770,235],[770,765],[30,765]],
                full:[[114,100],[686,100],[686,900],[114,900]],
                close:[[68,35],[732,35],[732,965],[68,965]],
                corner:[[168,210],[900,210],[900,1100],[168,1100]],
                edge:[[-10,210],[900,210],[900,1100],[-10,1100]],
                tilt:[[140,152],[660,48],[660,952],[140,848]],
                detail:[[-10,-10],[900,-10],[900,1100],[-10,1100]]
              }[scene]||[[114,100],[686,100],[686,900],[114,900]];
              g.beginPath();points.forEach(([x,y])=>g.lineTo(x,y));g.closePath();
              g.fillStyle='#e0cb94';g.fill();g.clip();
              g.fillStyle='#17466a';
              if(scene!=='blur') for(let j=0;j<38;j++)for(let i=0;i<30;i++)
                g.fillRect(18*i+140,18*j+158,9,9);
              g.restore();
            }
            paint();
            const s=c.captureStream(20),t=s.getVideoTracks()[0];
            tracks.push(t);
            const clock=setInterval(()=>t.readyState==='ended'?clearInterval(clock):paint(),50);
            return s;
          }}});
        """)
        page.goto(static_url,wait_until="domcontentloaded")
        expect(page.locator(".gc-launch")).to_have_count(23)
        def launch(slot):
            page.locator(".ggiq-upload-card").filter(has=page.locator("#"+slot)).locator(".gc-launch").click()
        first = page.locator(".ggiq-upload-card").filter(has=page.locator("#front_full"))
        expect(page.locator(".gc-library")).to_have_count(23)
        with page.expect_file_chooser() as files:
            first.locator(".gc-library").click()
        assert files.value.element.get_attribute("id") == "front_full"
        first.locator(".upload-frame").click()
        expect(page.locator("#gc-lines")).to_be_visible()
        assert page.locator("#gc-lines").evaluate("c=>c.getContext('2d').getLineDash()") == [1,6]
        expect(page.locator("#gc-shoot")).to_be_enabled()
        page.wait_for_timeout(1250)
        expect(page.locator("#gc-use")).to_be_hidden()
        for scene, hint in [("near","Too close."),("far","Too far away."),("shifted","Move left."),
                            ("sideways","Straighten"),("dark","Too dark"),("glare","Glare detected"),
                            ("blur","Image blurry")]:
            page.evaluate("v=>scene=v",scene)
            expect(page.locator("#gc-status")).to_contain_text(hint,timeout=3000)
            expect(page.locator("#gc-use")).to_be_hidden()
        page.evaluate("scene='full'")
        expect(page.locator("#gc-status")).to_have_text("Perfect — hold still.")
        expect(page.locator("#guided-camera")).to_have_attribute("data-signal","ready")
        page.evaluate("scene='near'")
        expect(page.locator("#gc-status")).to_contain_text("Too close.")
        page.wait_for_timeout(800)
        expect(page.locator("#gc-use")).to_be_hidden()
        page.evaluate("scene='full'")
        expect(page.locator("#gc-use")).to_be_visible(timeout=8000)
        assert page.evaluate("tracks.at(-1).readyState==='ended'")
        assert page.locator("#front_full").evaluate("el=>el.files.length")==0
        page.locator("#gc-use").click()
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("1 / 23")
        assert page.locator("#front_full").evaluate("el=>el.files[0].name")=="front_full.jpg"
        page.evaluate("scene='sway'")
        launch("back_full")
        expect(page.locator("#gc-shoot")).to_be_enabled()
        page.wait_for_timeout(1500)
        expect(page.locator("#gc-use")).to_be_hidden()
        for scene in ("handheld", "closer", "inset"):
            if scene in ("closer", "inset"):
                launch("back_full")
            page.evaluate("s=>scene=s", scene)
            expect(page.locator("#guided-camera")).to_have_attribute("data-signal", "ready")
            expect(page.locator("#gc-use")).to_be_visible()
            expect(page.locator("#gc-still")).to_have_attribute("data-method", "automatic")
            page.evaluate("scene='blank'")
            page.locator("#gc-close").click()
        page.evaluate("scene='rotated'")
        first.get_by_role("button", name="Replace Photo", exact=False).click()
        expect(page.locator("#gc-use")).to_be_visible(timeout=8000)
        page.locator("#gc-close").click()
        for slot,scene in [("back_closeup","close"),("front_corner_tl","corner"),
                           ("back_edge_top","edge"),("angled_1","tilt"),("detail","detail")]:
            page.evaluate("s=>window.scene=s",scene)
            launch(slot)
            expect(page.locator("#gc-use")).to_be_visible(timeout=8000)
            assert page.locator("#gc-still").evaluate("c=>[c.width,c.height]")==[800,1000]
            page.locator("#gc-close").click()
            assert page.locator("#"+slot).evaluate("el=>el.files.length")==0
        # A slim rim beside a printed pattern can be lost at preview scale.
        for slot in ("front_edge_left","back_edge_right"):
            page.evaluate("right=>{scene='edge';window.edgeVertical=true;window.edgeFlip=right}",slot.endswith("right"))
            launch(slot)
            expect(page.locator("#gc-use")).to_be_visible(timeout=8000)
            page.locator("#gc-close").click()
        page.evaluate("window.edgeVertical=false; window.edgeFlip=false; scene='corner'")
        launch("back_corner_br")
        expect(page.locator("#gc-shoot")).to_be_enabled()
        page.wait_for_timeout(1350)
        expect(page.locator("#gc-use")).to_be_hidden()
        page.locator("#gc-shoot").click()
        page.locator("#gc-again").click()
        expect(page.locator("#gc-shoot")).to_be_enabled()
        page.keyboard.press("Escape")
        assert page.evaluate("tracks.every(t=>t.readyState==='ended')")
        page.evaluate("scene='deny'")
        launch("front_full")
        expect(page.locator("#gc-status")).to_contain_text("Camera unavailable")
        page.locator("#gc-close").click()
        assert page.locator("#front_full").evaluate("el=>el.files.length")==1
    finally:
        context.close()


@pytest.mark.parametrize("width", [320, 375, 768, 1280])
def test_catalog_search_and_fill(chromium, app_url, width):
    from playwright.sync_api import expect
    context = chromium.new_context(base_url=app_url, viewport={"width":width,"height":840})
    try:
        page = context.new_page()
        page.goto("/app")
        page.locator('[data-tab="card-intelligence"]').click()
        form = page.locator("#ci-catalog")
        name, variant = form.locator("input").all()
        name.fill("bulbas")
        variant.fill("reverse holo")
        variant.press("Enter")
        expect(form.locator(".gg-catalog-row").first).to_contain_text("Bulbasaur")
        form.get_by_text("Fill card details").first.click()
        expect(page.locator("#ci-name")).to_have_value("Bulbasaur")
        expect(page.locator("#ci-number")).to_have_value("001/165")
        expect(page.locator("#ci-analysis-label")).to_have_value("")
        form.get_by_text("Clear", exact=True).click()
        name.fill("Topps Chrome")
        name.press("Enter")
        form.get_by_text("Next",exact=True).click()
        expect(form.get_by_role("status")).to_contain_text("11–20")
        assert form.evaluate("e=>e.scrollWidth <= e.clientWidth + 1")
        name.fill("nothingmatchedxyz")
        name.press("Enter")
        expect(form.get_by_role("status")).to_contain_text("No matches")
    finally:
        context.close()


def test_report_economics_requires_matching_grade_prices(chromium, static_url):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    try:
        page.route("**/api/history/abcdef123456", lambda route: route.fulfill(json={"result": {
            "analysis_confidence": {"projection_supported": True}, "gem": {"most_likely": {"grade": 9}}}}))
        page.goto(static_url.replace("index.html", "profitability-calc.html#report=abcdef123456"))
        expect(page.locator("#grade")).to_have_value("9")
        expect(page.locator("#rawValue")).to_have_value("")
        expect(page.locator("#gradedValue")).to_have_value("")
        expect(page.locator("#scenarioGrid article")).to_have_count(0)
        page.locator("#rawValue").fill("100")
        page.locator("#gradedValue").fill("350")
        expect(page.locator("#summaryText")).to_contain_text("profit")
        page.locator("#grade").select_option("10")
        expect(page.locator("#gradedValue")).to_have_value("")
        page.locator("#gradedValue").fill("80")
        expect(page.locator("#summaryText")).to_contain_text("loss")
        expect(page.locator("#scenarioGrid article")).to_have_count(2)
        page.locator("#grade").select_option("9")
        expect(page.locator("#gradedValue")).to_have_value("350")
    finally:
        page.close()


def test_preview_cannot_certify_borderless_grading(chromium, app_url):
    from playwright.sync_api import expect
    from . import synth
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    try:
        page.goto(app_url)
        photo = synth.encode(synth.photograph(*synth.make_card(lr=(2, 2), tb=(2, 2))))
        page.locator("#front_full").set_input_files(dict(name="test.jpg", mimeType="image/jpeg", buffer=photo))
        expect(page.locator("#partial-analysis")).to_be_visible()
        expect(page.locator(".has-photo .photo-status")).not_to_have_text("Ready")
        page.locator("#card_description").select_option(index=1)
        page.locator("#card_condition").select_option(index=1)
        page.locator("#partial-analysis").click()
        expect(page.locator(".report-lead")).to_contain_text("Not established", timeout=90000)
        expect(page.locator(".ggiq-summary").filter(has=page.locator(".report-lead"))).to_contain_text(
            "outline measurements are available")
        expect(page.locator(".condition-grid")).to_contain_text("Outline measured · condition uncertain")
        expect(page.locator(".condition-grid")).to_contain_text("Unable to assess")
        expect(page.locator(".condition-grid")).not_to_contain_text("No issue detected")
        expect(page.locator('[data-stage="Corner Analysis"] .stage-status')).to_have_text("Partial")
        expect(page.locator('[data-stage="Projected PSA Grade Calculation"] .stage-status')).to_have_text("Unable to Assess")
    finally:
        page.close()


@pytest.mark.parametrize("width,height,vw,vh,automatic", [
    (720, 1280, 390, 844, True),
    (1280, 720, 844, 390, False),
    (1280, 854, 1280, 900, False),
])
def test_camera_native_geometry(chromium, static_url, width, height, vw, vh, automatic):
    """A 5:7 reference through a real stream, rendered preview, form and backend decoder."""
    import base64
    from gradeforge.cv.decode import decode
    from playwright.sync_api import expect

    context = chromium.new_context(viewport={"width": vw, "height": vh})
    try:
        page = context.new_page()
        page.goto(static_url, wait_until="domcontentloaded")
        page.evaluate("""([w,h])=>{
          const c=document.createElement('canvas'), g=c.getContext('2d');
          c.width=w; c.height=h;
          const unit=Math.round(Math.min(w/5,h/7)*.8/2)*2;
          const x=(w-unit*5)/2,y=(h-unit*7)/2;
          function paint(){
            g.fillStyle='#222';g.fillRect(0,0,w,h);
            g.fillStyle='#ddd';g.fillRect(x,y,5*unit,7*unit);
            g.fillStyle='#345';
            for(let i=20;i<5*unit-20;i+=22)
              for(let j=20;j<7*unit-20;j+=22)g.fillRect(x+i,y+j,10,10);
            g.fillStyle='red';g.fillRect(0,0,24,24);
          }
          paint();setInterval(paint,50);
          navigator.mediaDevices.getUserMedia=async()=>c.captureStream(20);
        }""", [width, height])
        page.locator(".gc-launch").first.click()
        expect(page.locator("#gc-shoot")).to_be_enabled()
        video = page.locator("#gc-frame video")
        assert video.evaluate("v=>[v.videoWidth,v.videoHeight]") == [width, height]
        for element in (video, page.locator("#gc-lines")):
            box = element.bounding_box()
            assert abs(box["width"] - box["height"] * width / height) < .1
            assert element.evaluate("e=>getComputedStyle(e).objectFit") == "contain"
        if automatic:
            expect(page.locator("#gc-status")).to_have_text("Perfect — hold still.")
        else:
            page.locator("#gc-shoot").click()
        expect(page.locator("#gc-use")).to_be_visible(timeout=8000)
        assert page.locator("#gc-still").evaluate("c=>[c.width,c.height]") == [width, height]
        page.locator("#gc-use").click()
        expect(page.locator("#ggiq-ready-uploaded")).to_have_text("1 / 23")
        encoded = page.evaluate("""async()=>{
          const file=new FormData(document.querySelector('#form')).get('front');
          const reader=new FileReader();
          return new Promise(resolve=>{
            reader.onload=()=>resolve(reader.result.split(',')[1]);
            reader.readAsDataURL(file);
          });
        }""")
        image = decode(base64.b64decode(encoded))
        assert image.shape == (height, width, 3)
        assert image[12, 12, 2] > 220  # asymmetric marker survives without mirroring
        ys, xs = (image.min(axis=2) > 170).nonzero()
        assert abs((xs.max()-xs.min()+1)/(ys.max()-ys.min()+1) - 5/7) < .003
    finally:
        context.close()


def test_camera_lens_and_live_rotation(chromium, static_url):
    from playwright.sync_api import expect

    context = chromium.new_context(viewport={"width": 390, "height": 844})
    try:
        page = context.new_page()
        page.goto(static_url, wait_until="domcontentloaded")
        page.evaluate("""()=>{
          window.requests=[];
          const devices=['Back Ultra Wide Camera','Back Camera','Front Camera']
            .map((label,i)=>({kind:'videoinput',label,deviceId:String(i)}));
          navigator.mediaDevices.enumerateDevices=async()=>devices;
          navigator.mediaDevices.getUserMedia=async({video})=>{
            requests.push(video);
            const c=window.sensor=document.createElement('canvas');
            c.width=720;c.height=960;
            const g=c.getContext('2d');
            g.fillRect(0,0,c.width,c.height);
            const stream=c.captureStream(20), track=stream.getVideoTracks()[0];
            const id=video.deviceId?.ideal || '0';
            Object.defineProperty(track,'label',{value:devices[id].label});
            track.getSettings=()=>({deviceId:id});
            const clock=setInterval(()=>track.readyState==='ended'?clearInterval(clock):
              g.fillRect(0,0,c.width,c.height),50);
            return stream;
          };
        }""")
        page.locator(".gc-launch").first.click()
        page.wait_for_function("requests.length===2")
        expect(page.locator("#gc-shoot")).to_be_enabled()
        assert page.evaluate("requests[1].deviceId.ideal") == "1"
        assert page.evaluate("requests.every(v=>v.facingMode.ideal==='environment' && !('zoom' in v))")
        page.set_viewport_size({"width": 844, "height": 390})
        page.evaluate("sensor.width=960; sensor.height=720")
        page.wait_for_function("document.querySelector('#gc-lines').width===320")
        frame = page.locator("#gc-frame").bounding_box()
        assert abs(frame["width"]/frame["height"] - 4/3) < .001
        assert page.locator("#gc-lines").bounding_box() == page.locator("#gc-frame video").bounding_box()
        page.locator("#gc-shoot").click()
        assert page.locator("#gc-still").evaluate("c=>[c.width,c.height]") == [960, 720]
    finally:
        context.close()


def test_failed_outline_can_reopen_one_camera_without_clearing_files(chromium, app_url):
    from playwright.sync_api import expect
    from io import BytesIO
    from PIL import Image
    buffer = BytesIO()
    Image.new("RGB", (800, 1000), "#888888").save(buffer, "PNG")
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    try:
        page.goto(app_url)
        page.locator("#front_full").set_input_files(
            dict(name="blank.png", mimeType="image/png", buffer=buffer.getvalue()))
        page.locator("#front_corner_tr").set_input_files(make_photo())
        page.locator("#card_description").select_option(index=1)
        page.locator("#card_condition").select_option(index=1)
        expect(page.locator('.ggiq-upload-card').filter(has=page.locator('#front_full')).locator(".photo-status")).to_contain_text("Review recommended")
        page.locator("#partial-analysis").click()
        expect(page.locator("#analysis-results-container h2").first).to_have_text("More evidence needed", timeout=90000)
        page.locator("#retry-view").click()
        expect(page.locator("#guided-camera")).to_be_visible()
        assert page.locator("#front_corner_tr").evaluate("i=>i.files.length") == 1
        assert page.locator("#front_full").evaluate("i=>i.files.length") == 1
    finally:
        page.close()


def test_smart_library_and_report(chromium, app_url):
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context = chromium.new_context(base_url=app_url, viewport={"width":375,"height":812})
    try:
        page = context.new_page()
        page.set_default_timeout(12000)
        page.on("pageerror", lambda error: print(str(error)[:170]))
        page.goto(app_url)
        page.click("#mode-smart")
        expect(page.locator(".upload-item:visible")).to_have_count(2)
        photos = comprehensive_photos()
        for key in ("front_full","back_full","angled_1"):
            page.locator("#"+key).set_input_files({"name":key+".jpg","mimeType":"image/jpeg","buffer":photos[key]})
            if key != "front_full":
                expect(page.locator("#smart-evidence div")).to_have_count(4, timeout=30000)
        page.click("#mode-comprehensive")
        expect(page.locator(".upload-item:visible")).to_have_count(23)
        assert page.locator('#form input[type=file]:required').count()==13
        page.click("#mode-smart")
        expect(page.locator("#go")).to_be_enabled(timeout=30000)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        with page.expect_response("**/api/analyze?*",timeout=60000) as resp:
            page.click("#go")
        assert resp.value.ok,resp.value.text()[:200]
        result=resp.value.json()
        assert result["integrity"]["requested"]=="smart"
        assert result["photo_analysis"]["photo_count"]==3
        assert result["integrity"]["outcome"]=="partial"
        expect(page.locator(".condition-grid > div")).to_have_count(4)
        page.locator("#grade-details summary").first.click()
        assert page.request.get("/api/history/"+result["id"]).json()["result"]["integrity"]==result["integrity"]
        assert result["integrity"]["next_photo"]["slot"]=="back_light_1"
        page.click("#continue-view")
        expect(page.locator("#gc-title")).to_contain_text("Back · side lighting")
        page.click("#gc-close")
        assert page.evaluate("photoInputs.filter(p=>p.files.length).length===3")
    finally:
        context.close()


FLIP_CAMERA = """
        window.tracks=[];
        Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{
          const c=document.createElement('canvas'); c.width=1600;c.height=2000;
          const g=c.getContext('2d'); g.scale(2,2);
          const s=c.captureStream(20),t=s.getVideoTracks()[0];tracks.push(t);
          const clock=setInterval(()=>{
            if(t.readyState==='ended')return clearInterval(clock);
            g.fillStyle='#393738';g.fillRect(0,0,800,1000);
            g.fillStyle='#e0cb94';g.fillRect(114,100,572,800);
            g.fillStyle='#17466a';
            if(window.flipped)g.fillRect(160,200,460,290);
            for(let j=0;j<38;j++)for(let i=0;i<30;i++)g.fillRect(18*i+140,18*j+158,9,9);
          },50);
          return s;
        }}});
        """


def test_smart_continuous(chromium, app_url):
    from playwright.sync_api import expect
    context=chromium.new_context(viewport={"width":390,"height":844})
    try:
        page=context.new_page()
        page.set_default_timeout(8000)
        page.on("pageerror",lambda error:print(str(error)[:170]))
        page.add_init_script(FLIP_CAMERA)
        page.goto(app_url)
        page.click("#mode-smart")
        page.click("#smart-start")
        page.wait_for_function("front_full.files.length===1")
        page.wait_for_timeout(1400)
        assert page.evaluate("!back_full.files.length && tracks.length===1 && tracks[0].readyState==='live'")
        page.evaluate("window.flipped=true")
        page.wait_for_function("back_full.files.length===1")
        expect(page.locator("#smart-evidence div")).to_have_count(4,timeout=30000)
        if page.is_visible("#gc-close"):
            page.click("#gc-close")
        assert page.evaluate("tracks.length===1 && tracks[0].readyState==='ended'")
    finally:
        context.close()


def test_smart_continuous_backend_rejection(chromium, app_url):
    from playwright.sync_api import expect
    context=chromium.new_context(viewport={"width":390,"height":844})
    try:
        page=context.new_page()
        page.set_default_timeout(8000)
        page.on("pageerror",lambda error:print(str(error)[:170]))
        page.add_init_script("""
        window.tracks=[];
        Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>{
          const c=document.createElement('canvas'); c.width=800;c.height=1000;
          const g=c.getContext('2d');
          const s=c.captureStream(20),t=s.getVideoTracks()[0];tracks.push(t);
          const clock=setInterval(()=>{
            if(t.readyState==='ended')return clearInterval(clock);
            g.fillStyle='#393738';g.fillRect(0,0,800,1000);
            g.fillStyle='#e0cb94';g.fillRect(114,100,572,800);
            g.fillStyle='#17466a';
            if(window.flipped)g.fillRect(160,200,460,290);
            for(let j=0;j<38;j++)for(let i=0;i<30;i++)g.fillRect(18*i+140,18*j+158,9,9);
          },50);
          return s;
        }}});
        """)
        page.route("**/api/photo/capture-check", lambda route: route.fulfill(json=dict(accepted=False, reason="Insufficient card resolution")))
        page.goto(app_url)
        page.click("#mode-smart")
        page.click("#smart-start")
        expect(page.locator("#gc-use")).to_be_visible(timeout=30000)
        assert page.evaluate("front_full.files.length===0 && back_full.files.length===0")
        page.click("#gc-use")
        page.wait_for_function("front_full.files.length===1 && back_full.files.length===0")
    finally:
        context.close()


def test_smart_preview_interruption_and_retake(chromium, app_url):
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context = chromium.new_context(viewport={"width": 375, "height": 812})
    try:
        page = context.new_page()
        page.goto(app_url)
        page.click("#mode-smart")
        page.route("**/api/smart/check", lambda route: route.abort(), times=1)
        photos = comprehensive_photos()
        for slot in ("front_full", "back_full"):
            page.locator("#"+slot).set_input_files({"name":"same.jpg","mimeType":"image/jpeg",
                                                     "buffer":photos["front_full"]})
        expect(page.locator("#smart-retry")).to_be_visible()
        expect(page.locator("#go")).to_be_disabled()
        page.click("#smart-retry")
        expect(page.locator("#smart-guidance")).to_contain_text("Retake the back",timeout=30000)
        expect(page.locator("#go")).to_be_disabled()
        page.locator("#back_full").set_input_files({"name":"back.jpg","mimeType":"image/jpeg",
                                                    "buffer":photos["back_full"]})
        expect(page.locator("#go")).to_be_enabled(timeout=30000)
        assert page.evaluate("front_full.files[0].name==='same.jpg'")
        page.on("dialog", lambda dialog: dialog.accept())
        page.click("#smart-discard")
        assert page.evaluate("photoInputs.every(p=>!p.files.length)")
        expect(page.locator("#go")).to_be_disabled()
    finally:
        context.close()


@pytest.mark.parametrize("width", [390, 1440])
def test_smart_directional_lighting_to_supported_report(chromium, app_url, width):
    """Deliberately off-centre synthetic artwork. Tests rule execution, not PSA accuracy."""
    from playwright.sync_api import expect
    from .synth import encode, lit, photograph, textured_side, reverse_exposure
    context = chromium.new_context(base_url=app_url, viewport={"width":width,"height":844})
    try:
        page = context.new_page()
        page.set_default_timeout(30000)
        page.goto(app_url)
        page.click("#mode-smart")
        card, mask = textured_side(3)
        card[:,92:972] = card[:,60:940].copy()
        card[:,:92] = 30
        def add(slot, data):
            def upload():
                page.locator("#"+slot).set_input_files({"name":slot+".jpg","mimeType":"image/jpeg","buffer":data})
            if slot == "front_full":
                upload()
                return
            with page.expect_response("**/api/smart/check") as check:
                upload()
            assert check.value.ok
            result = check.value.json()
            # The response can arrive before the browser commits the new recommendation.
            page.wait_for_function("""document.querySelector('#smart-evidence')
                .getAttribute('aria-busy') === 'false'""")
            expect(page.locator("#smart-retry")).to_be_hidden()
            return result
        add("front_full", encode(photograph(card, mask, scale=1., seed=3)))
        initial = add("back_full", encode(photograph(*textured_side(8), scale=1., seed=8)))
        expect(page.locator("#smart-evidence div")).to_have_count(4)
        assert initial["slots"] == ["back_full", "front_full"]
        assert any(s["slot"] == "back_light_1" for s in initial["sides"]["back"]["suggestions"])
        add("angled_1", encode(photograph(lit(card,ramp=(-.14,0)),mask,scale=1.,angle=2,seed=2)))
        expect(page.locator("#smart-evidence div")).to_have_count(4)
        front = add("angled_2", encode(photograph(lit(card,ramp=(.2,0)),mask,scale=1.,angle=4,seed=4)))
        assert front["slots"] == ["angled_1", "angled_2", "front_full"]
        assert set(front["sides"]) == {"front"}
        assert front["sides"]["front"]["photo_warnings"] == {}
        assert not front["sides"]["front"]["suggestions"]
        expect(page.locator("#back_light_1")).to_have_count(1)
        back = add("back_light_1", reverse_exposure())
        assert back["slots"] == ["back_full", "back_light_1"]
        expect(page.locator("#go")).to_be_enabled()
        with page.expect_response("**/api/analyze?*",timeout=90000) as response:
            page.click("#go")
        assert response.value.ok, response.value.text()[:180]
        result=response.value.json()
        assert result["integrity"]["verified_photos"]==5
        assert result["integrity"]["missing_core"]==[]
        assert result["analysis_confidence"]["projection_supported"]
        assert result["back"]["surface"]["artwork_relief_assessed"]
        assert result["gem"]["most_likely"]["grade"]==6
        expect(page.locator(".ggiq-grade").first).to_have_text("6")
        expect(page.locator(".centering-answer")).to_have_count(2)
        expect(page.locator(".centering-answer").first).to_contain_text("Left/right")
        expect(page.locator(".characteristic-answer")).to_have_count(result["analysis_confidence"]["features_total"])
        assert page.request.get("/api/history/"+result["id"]).json()["result"]["integrity"]==result["integrity"]
    finally:
        context.close()


def test_smart_resume_after_reload(chromium, app_url):
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context=chromium.new_context(viewport={"width":375,"height":812})
    try:
        page=context.new_page()
        page.on("pageerror", lambda exc:print(str(exc)[:120]))
        page.goto(app_url)
        page.click("#mode-smart")
        front=comprehensive_photos()["front_full"]
        page.locator("#front_full").set_input_files({"name":"private.jpg","mimeType":"image/jpeg","buffer":front})
        page.fill("#smart-name", "Édition privée 123")
        page.click("#draft-save")
        expect(page.locator("#draft-status")).to_contain_text("Photos saved")
        assert "privée" not in page.evaluate("JSON.stringify(sessionStorage)")
        assert "private.jpg" not in page.evaluate("JSON.stringify(sessionStorage)")
        page.on("dialog", lambda d:d.accept())
        page.reload()
        page.click("#mode-smart")
        page.click("#draft-resume")
        expect(page.locator("#draft-status")).to_contain_text("restored")
        expect(page.locator("#smart-name")).to_have_value("Édition privée 123")
        assert page.evaluate("front_full.files[0].size")==len(front)
        expect(page.locator("#smart-guidance")).to_contain_text("Flip")
        with page.expect_response(lambda r:r.url.endswith("/api/smart/draft") and r.request.method=="DELETE") as removal:
            page.click("#smart-discard")
        assert removal.value.ok
        assert page.evaluate("!front_full.files.length")
    finally:
        context.close()


def test_smart_rejects_stale_and_incomplete_assessments(chromium, app_url):
    """Deliver responses out of order even if the client aborted the old fetch."""
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context = chromium.new_context(viewport={"width": 390, "height": 844})
    try:
        page = context.new_page()
        page.goto(app_url)
        page.click("#mode-smart")
        page.evaluate("""() => {
            const original = window.fetch;
            window.checks = [];
            window.fetch = (url, options) => {
                if (url !== '/api/smart/check') return original(url, options);
                return new Promise(resolve => {
                    const slots = [...options.body.keys()].filter(k => options.body.get(k) instanceof File).sort();
                    checks.push((recommend, incomplete=false) => {
                        const ready = {centering:true, corners:true, edges:true, surface:!recommend};
                        const front = {ready, suggestions:[]};
                        const back = {ready, suggestions:recommend ? [
                            {slot:'back_light_1', category:'surface', priority:74, message:'Check reverse light'}
                        ] : []};
                        resolve(Response.json({slots:incomplete ? slots.slice(1) : slots, sides:{front, back}}));
                    });
                });
            };
        }""")
        photos = comprehensive_photos()
        for index, slot in enumerate(("front_full", "back_full", "angled_1", "angled_2")):
            page.locator("#"+slot).set_input_files({"name":slot+".jpg", "mimeType":"image/jpeg",
                                                     "buffer":photos[slot]})
            if index:
                page.wait_for_function(f"checks.length === {index}")
                expect(page.locator("#go")).to_be_disabled()
            if index == 2:
                page.evaluate("checks[1](true)")
                expect(page.locator("#back_light_1")).to_have_count(1)
                page.evaluate("checks[0](false)")
                page.wait_for_function("document.querySelector('#smart-evidence').getAttribute('aria-busy')==='false'")
                expect(page.locator("#smart-guidance")).to_contain_text("Check reverse light")
        page.evaluate("checks[2](false,true)")
        expect(page.locator("#smart-retry")).to_be_visible()
        expect(page.locator("#go")).to_be_disabled()
        expect(page.locator("#smart-evidence div")).to_have_count(0)
        page.click("#smart-retry")
        page.wait_for_function("checks.length===4")
        page.evaluate("checks[3](true)")
        expect(page.locator("#back_light_1")).to_have_count(1)
        expect(page.locator("#smart-guidance")).to_contain_text("Check reverse light")
        assert page.evaluate("photoInputs.filter(p=>p.files.length).length") == 4
    finally:
        context.close()


def test_fly_smart_default_and_comprehensive_switch(chromium, app_url, monkeypatch, tmp_path):
    import tomllib
    from pathlib import Path
    from fastapi.testclient import TestClient
    from playwright.sync_api import expect
    from gradeforge.app import create_app
    from gradeforge.config import Settings

    env = tomllib.loads((Path(__file__).parents[1] / "fly.toml").read_text())["env"]
    monkeypatch.setenv("FLY_APP_NAME", "gradeforgepsa")
    from gradeforge.evidence_backend import validate_configuration
    for name in ("BUCKET", "RETENTION_DAYS", "INGESTION_ROLE", "INFERENCE_ROLE"):
        monkeypatch.delenv("GRADEFORGE_WORM_" + name, raising=False)
    with pytest.raises(ValueError, match="Missing WORM configuration"):
        validate_configuration()
    monkeypatch.delenv("FLY_APP_NAME")
    for flag in ("GRADEFORGE_SMART_CAPTURE", "GRADEFORGE_SMART_DEFAULT"):
        monkeypatch.setenv(flag, env[flag])
    with TestClient(create_app(tmp_path, Settings.from_env())) as api:
        settings = api.get("/api/smart").json()
    assert settings == {"enabled": True, "default": True}
    context = chromium.new_context(viewport={"width": 390, "height": 844})
    try:
        page = context.new_page()
        page.route("**/api/smart", lambda route: route.fulfill(json=settings))
        page.goto(app_url)
        expect(page.locator("#mode-smart")).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".upload-item:visible")).to_have_count(2)
        expect(page.locator("#front_full, #back_full")).to_have_count(2)
        page.click("#mode-comprehensive")
        expect(page.locator(".upload-item:visible")).to_have_count(23)
        expect(page.locator('.upload-item input[type="file"][required]')).to_have_count(13)
        page.reload()
        expect(page.locator("#mode-smart")).to_have_attribute("aria-pressed", "true")
    finally:
        context.close()


@pytest.mark.parametrize("width", [390, 1440])
def test_comprehensive_without_details_and_lost_response(chromium, app_url, width, record_property):
    """Real grading. Lose the first response after saving, then replay the identical request."""
    import json
    from playwright.sync_api import expect
    from .synth import comprehensive_photos, reverse_exposure
    context = chromium.new_context(base_url=app_url, viewport={"width": width, "height": 844})
    try:
        page = context.new_page()
        page.goto(app_url)
        page.click("#mode-smart")
        page.click("#smart-more")
        page.locator("#back_light_1").set_input_files(
            {"name":"reverse.jpg", "mimeType":"image/jpeg", "buffer":reverse_exposure()})
        page.click("#mode-comprehensive")
        for slot, photo in comprehensive_photos(offset_front=True).items():
            page.locator("#"+slot).set_input_files({"name":slot+".jpg","mimeType":"image/jpeg","buffer":photo})
        expect(page.locator("#go")).to_be_enabled(timeout=35000)
        assert not page.locator("#form select:required").count()
        # Reproduce a disconnect after the real server has committed a report.
        attempts = []
        delivered = []
        def capture(saved, stage):
            # Synthetic test data only; retain the complete actual API response.
            record_property(f"assessment_{width}_{stage}", json.dumps(dict(status=saved.status, response=saved.json()), allow_nan=False))
        def deliver(route):
            attempts.append(route.request.headers["idempotency-key"])
            if len(attempts) == 1 and width == 390:
                saved = route.fetch(timeout=120000)
                capture(saved, "lost_response")
                assert saved.ok, saved.status
                route.abort()
            else:
                saved = route.fetch(timeout=120000)
                capture(saved, "delivered_response")
                delivered.append(saved.json())
                route.fulfill(response=saved)
        page.route("**/api/analyze?*", deliver)
        if width == 390:
            page.click("#go")
            expect(page.locator(".analysis-submit-error")).to_contain_text("still here", timeout=130000)
            assert page.evaluate("photoInputs.filter(i=>i.files.length).length") == 24
            expect(page.locator("#go")).to_be_enabled()
        with page.expect_response("**/api/analyze?*", timeout=120000) as response:
            page.click("#go")
        assert response.value.ok
        assert len(delivered) == 1
        result = delivered[0]
        assert len(attempts) == (2 if width == 390 else 1)
        assert len(set(attempts)) == 1
        assert result["integrity"]["requested"] == "comprehensive"
        assert result["processing"]["photos_received"] == result["processing"]["photos_processed"] == 24
        assert result["integrity"]["missing_core"] == []
        assert result["analysis_confidence"]["projection_supported"]
        assert result["gem"]["most_likely"]["grade"] == 6
        expect(page.locator(".ggiq-grade").first).to_have_text("6")
        expect(page.locator(".centering-answer")).to_have_count(2)
        expect(page.locator(".centering-answer").first).to_contain_text("Left/right")
        expect(page.locator(".characteristic-answer")).to_have_count(result["analysis_confidence"]["features_total"])
        items = page.request.get("/api/history").json()["items"]
        assert [item["id"] for item in items] == [result["id"]]
    finally:
        context.close()


def test_analyze_feedback_and_tracking_failure(chromium, app_url):
    """An unavailable progress service cannot swallow a valid submission."""
    from playwright.sync_api import expect
    context = chromium.new_context(base_url=app_url)
    try:
        page = context.new_page()
        page.goto(app_url)
        expect(page.locator("#submission-status")).to_contain_text("Add the required photo")
        page.evaluate("""() => {
            const real=window.fetch;
            window.sent=[];
            window.fetch=(url, options)=>{
                const path=new URL(url,location.href).pathname;
                if(path==='/api/analyze/start')return new Promise((_,reject)=>{
                    window.disconnect=()=>reject(new Error('offline'));
                });
                if(path==='/api/analyze'){
                    sent.push(options.headers['Idempotency-Key']);
                    return Promise.resolve(new Response('',{status:503}));
                }
                return real(url,options);
            };
        }""")
        for field in page.locator('#form input[type=file]:required').all():
            field.set_input_files(make_photo())
        expect(page.locator("#go")).to_be_enabled()
        page.evaluate("""() => {
            document.querySelector('#go').click();
            document.querySelector('#form').requestSubmit();
        }""")
        expect(page.locator("#go")).to_have_text("Analyzing…")
        expect(page.locator("#go")).to_be_disabled()
        expect(page.locator("#submission-status")).to_contain_text("already in progress")
        page.wait_for_function("!!window.disconnect")
        page.evaluate("disconnect()")
        expect(page.locator(".analysis-submit-error")).to_contain_text("still here")
        expect(page.locator("#go")).to_be_enabled()
        assert page.evaluate("sent.length") == 1
        assert page.evaluate("photoInputs.filter(i=>i.files.length).length") == 13
    finally:
        context.close()


def test_smart_stalled_check_can_retry_beside_analyze(chromium, app_url):
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context = chromium.new_context(base_url=app_url, viewport={"width": 390, "height": 844})
    try:
        page = context.new_page()
        page.goto(app_url)
        page.click("#mode-smart")
        page.evaluate("""() => {
            const send=window.fetch, timer=window.setTimeout;
            window.originalTimeout=timer;
            window.fetch=(url, options)=>{
                if(url!=='/api/smart/check')return send(url,options);
                window.fetch=send;
                return new Promise(()=>{}); // even abort cannot settle this test transport
            };
            window.setTimeout=(f,ms,...args)=>timer(f,ms===60000?100:ms,...args);
        }""")
        photos = comprehensive_photos()
        for slot in ("front_full", "back_full"):
            page.locator("#"+slot).set_input_files({"name":slot+".jpg","mimeType":"image/jpeg","buffer":photos[slot]})
        expect(page.locator("#retry-assessment")).to_be_visible()
        expect(page.locator("#submission-status")).to_contain_text("Retry")
        expect(page.locator("#go")).to_be_disabled()
        page.evaluate("window.setTimeout=window.originalTimeout")
        page.click("#retry-assessment")
        expect(page.locator("#go")).to_be_enabled(timeout=30000)
        expect(page.locator("#retry-assessment")).to_be_hidden()
        assert page.evaluate("photoInputs.filter(i=>i.files.length).length") == 2
    finally:
        context.close()


def test_capture_check_uses_grading_pipeline(client):
    import cv2
    from . import synth
    card, mask = synth.textured_side(3)
    photo = synth.photograph(cv2.convertScaleAbs(card, alpha=1.18), mask, scale=1.25, blur=.25)
    data = synth.encode(photo)
    def check(slot, image, primary=None):
        files = {"photo": ("photo.jpg", image, "image/jpeg")}
        if primary is not None:
            files["primary"] = ("primary.jpg", primary, "image/jpeg")
        response = client.post("/api/photo/capture-check", data={"slot": slot}, files=files)
        assert response.status_code == 200, response.text
        return response.json()
    good = check("front_full", data)
    assert good["quality"]["card_width_px"] == pytest.approx(1250, abs=10)
    assert good["accepted"] == (good["quality"]["sharpness_var"] >= 20 and
        good["quality"]["perspective_skew"] <= .08 and not good["glare"]["border_overexposed"]
        and good["glare"]["clipped_fraction"] <= .04)
    assert not check("front_corner_tl", data)["accepted"]
    assert not check("front_corner_tl", data, data)["accepted"]
    assert not check("front_full", synth.encode(cv2.resize(photo, None, fx=.4, fy=.4)))["accepted"]


def test_capture_preflight_rechecks_reference(chromium, app_url):
    from .synth import comprehensive_photos
    context = chromium.new_context()
    try:
        page = context.new_page()
        page.route("**/api/photo/capture-check", lambda route: route.fulfill(json={"accepted": True}))
        page.goto(app_url)
        page.click("#mode-comprehensive")
        photos = comprehensive_photos()
        for slot in ("front_full", "front_closeup"):
            page.locator("#"+slot).set_input_files({"name":slot+".jpg","mimeType":"image/jpeg","buffer":photos[slot]})
        page.wait_for_function("capturePreflight.get(front_closeup.files[0])?.reference === front_full.files[0]")
        page.evaluate("window.originalCloseup=front_closeup.files[0]; window.originalPrimary=front_full.files[0]")
        page.locator("#front_full").set_input_files({"name":"replacement.jpg","mimeType":"image/jpeg","buffer":photos["back_full"]})
        page.wait_for_function("capturePreflight.get(front_closeup.files[0])?.reference === front_full.files[0]")
        assert page.evaluate("front_closeup.files[0]===originalCloseup && front_full.files[0]!==originalPrimary")
    finally:
        context.close()


@pytest.mark.parametrize("metric,value", [("laplacian_variance", 5), ("highlight_fraction", .2),
                                         ("shadow_fraction", .5), ("width_px", 300)])
def test_capture_preflight_rejects_registered_bad_optics(client, monkeypatch, metric, value):
    from gradeforge.cv import pipeline
    from .synth import comprehensive_photos
    photos = comprehensive_photos()
    values = dict(width_px=1200,height_px=1200,laplacian_variance=50,highlight_fraction=.01,shadow_fraction=.01)
    values[metric] = value
    def analyze(*args, **kwargs):
        return dict(ok=True,quality={},surface={"glare":{}},
                    registration={"macros":[dict(registered=True,slot_valid=True)]},
                    view_analysis=[dict(role="macro1",usable=True,checks={
                        k:dict(status="evaluated",value=v) for k,v in values.items()})]), None
    monkeypatch.setattr(pipeline,"analyze_side",analyze)
    response=client.post("/api/photo/capture-check",data={"slot":"front_closeup"},
        files={"photo":("detail.jpg",photos["front_closeup"],"image/jpeg"),
               "primary":("front.jpg",photos["front_full"],"image/jpeg")})
    assert response.status_code==200, response.text
    assert response.json()["accepted"] is False
    assert response.json()["optics"][metric]==value


def test_capture_preflight_latency_diagnostics(client):
    from time import perf_counter
    from statistics import median
    from .synth import comprehensive_photos
    photos = comprehensive_photos()
    for slot in ("front_full", "front_closeup", "angled_1"):
        elapsed, decisions = [], []
        for _ in range(3):
            files = {"photo": (slot+".jpg", photos[slot], "image/jpeg")}
            if slot != "front_full":
                files["primary"] = ("front.jpg", photos["front_full"], "image/jpeg")
            start = perf_counter()
            response = client.post("/api/photo/capture-check", data={"slot":slot}, files=files)
            elapsed.append(perf_counter()-start)
            assert response.status_code == 200, response.text
            decisions.append(response.json()["accepted"])
        assert len(set(decisions)) == 1
        print(f"CAPTURE_PREFLIGHT {slot}: median={median(elapsed):.3f}s max={max(elapsed):.3f}s accepted={decisions[0]}")


@pytest.mark.parametrize("degradation", ["blur", "glare", "shadow", "resolution"])
def test_capture_preflight_pixel_degradation(client, degradation):
    import cv2
    import numpy as np
    from .synth import comprehensive_photos, encode
    photos = comprehensive_photos()
    image = cv2.imdecode(np.frombuffer(photos["front_closeup"], np.uint8), cv2.IMREAD_COLOR)
    if degradation == "blur":
        image = cv2.GaussianBlur(image, (0,0), 35)
    elif degradation == "glare":
        image[:] = 255
    elif degradation == "shadow":
        image = (image.astype(np.float32)*.02).astype(np.uint8)
    else:
        image = cv2.resize(image, (240,320), interpolation=cv2.INTER_AREA)
    data = encode(image)
    decisions = []
    for _ in range(2):
        response = client.post("/api/photo/capture-check", data={"slot":"front_closeup"},
            files={"photo":("degraded.jpg",data,"image/jpeg"),
                   "primary":("front.jpg",photos["front_full"],"image/jpeg")})
        assert response.status_code == 200, response.text
        if degradation == "resolution":
            assert response.json()["source_resolution"] == [240, 320]
        decisions.append(response.json()["accepted"])
    assert decisions == [False, False]


def test_capture_lighting_regions_and_controls(chromium, static_url):
    """Browser hardware is simulated. Exercise real guide analysis and fallback."""
    page = chromium.new_page()
    try:
        page.goto(static_url)
        results = page.evaluate("""async () => {
            const api=window.captureLighting, w=200,h=200;
            const guide={segments:[[[40,40],[160,40]],[[160,40],[160,160]],[[160,160],[40,160]]]};
            function inspect(id,light,profiles=[],sides=[]){
                const gray=new Uint8Array(w*h),rgba=new Uint8Array(w*h*4);
                for(let i=0;i<gray.length;i++){
                    const value=light(i%w,Math.floor(i/w));
                    gray[i]=value;rgba.fill(value,i*4,i*4+3);
                }
                return api.inspect(id,{...guide,sides},w,h,gray,rgba,profiles);
            }
            const paper=(x,y)=>x<40||x>160||y<40||y>160?255:110+(x+y)%24;
            const patch=(x,y)=>x<85&&y<65?255:paper(x,y);
            const shade=(x,y)=>x<70&&y<70?0:paper(x,y);
            const button=document.createElement('button'),note=document.createElement('span');
            const unsupported=api.control({},button,note);
            const hidden=button.hidden;
            unsupported.stop();
            const requests=[],state={torch:false,exposureCompensation:0};
            const controls=api.control({getSettings:()=>state,getCapabilities:()=>({
                torch:true,focusMode:['continuous'],exposureCompensation:{min:-1,max:1,step:.5}}),
                applyConstraints:async c=>{requests.push(c.advanced[0]);Object.assign(state,c.advanced[0]);}
            },button,note);
            // Wait for the hardware request and the settings readback.
            async function settled(){
                for(let i=0;i<100 && button.disabled;i++)
                    await new Promise(resolve=>setTimeout(resolve,10));
                if(button.disabled) throw Error('Camera settings did not settle');
            }
            await settled();
            button.click();await settled();
            button.click();await settled();
            button.click();await settled();
            controls.stop();
            return {hidden,requests,off:!state.torch,
                good:inspect('front_full',paper).issue,
                dark:inspect('back_full',()=>20).issue,
                hot:inspect('front_full',()=>255).issue,
                foil:inspect('angled_1',patch,['Chrome']).issue,
                uneven:inspect('front_full',(x,y)=>x<67?32:200+x%9).issue,
                corner:inspect('front_corner_tl',shade,[],['top','left']).issue,
                edge:inspect('back_edge_left',shade,[],['left']).issue};
        }""")
        assert results["hidden"] and results["off"]
        assert {"torch": True} in results["requests"]
        assert {"focusMode": "continuous"} in results["requests"]
        assert not results["good"]
        assert "dark" in results["dark"]
        assert all("Glare" in results[key] for key in ("hot", "foil"))
        assert "evenly" in results["uneven"]
        assert all(results[key] for key in ("corner", "edge"))
    finally:
        page.close()


@pytest.mark.parametrize("width", [390, 768, 1440])
def test_free_front_uses_analysis_photo_component(chromium, static_url, width):
    """Compare rendered controls before and after attaching the exact same bytes."""
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/api/photo/capture-check", lambda r: r.fulfill(json={"accepted": True}))
    page.route("**/api/centering/check-front", lambda r: r.fulfill(json={"side": "front", "accepted": True}))

    def styles():
        return page.locator(".ggiq-upload-card").first.evaluate("""root=>{
            const selectors=['.upload-area','.upload-label','.upload-hint','.upload-placeholder',
                '.upload-frame','.upload-frame img','.gc-launch','.gc-library','.photo-status',
                '.photo-quality-gauge','.remove-photo-btn','.btn'];
            const keys='width height padding margin font color background border borderRadius boxShadow objectFit gap'.split(' ');
            return [root,...selectors.map(q=>root.querySelector(q))].map(el=>{
                const style=getComputedStyle(el);
                return Object.fromEntries(keys.map(key=>[key,style[key]]));
            });
        }""")
    try:
        rendered = []
        for path, count in (("index.html", 23), ("calculator.html", 1)):
            page.goto(static_url.replace("index.html", path))
            page.evaluate("document.fonts.ready")
            expect(page.locator(".ggiq-upload-card")).to_have_count(count)
            assert page.locator("#form .upload-area input:required").count() == (13 if count == 23 else 1)
            assert page.locator("script[src^='/static/photo-upload.js']").count() == 1
            assert page.locator("#guided-camera").count() == 1
            page.wait_for_timeout(300)  # allow the CSS transitions on mounting to finish
            empty = styles()
            with page.expect_file_chooser() as chooser:
                page.locator(".gc-library").first.click()
            chooser.value.set_files(make_photo())
            host = page.locator(".ggiq-upload-card").first
            expect(host.locator(".upload-frame img")).to_be_visible()
            expect(host.locator(".photo-status")).to_have_attribute("data-state", re.compile("warning|ready"))
            expect(host.locator(".remove-photo-btn")).to_be_visible()
            expect(host.get_by_role("button", name="Replace Photo")).to_be_visible()
            page.mouse.move(0, 0)
            page.wait_for_timeout(300)
            rendered.append((empty, styles()))
            if count == 1:
                expect(page.locator("#canvas")).to_have_attribute("data-measurable", "true")
                host.locator(".upload-frame img").click()
                expect(page.locator("#photo-viewer")).to_be_visible()
                page.keyboard.press("Escape")
                host.locator(".remove-photo-btn").click()
                expect(page.locator("#canvas")).to_be_hidden()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        assert rendered[0] == rendered[1]
        assert not errors
    finally:
        page.close()


@pytest.mark.parametrize("width,automatic", [(390, True), (1440, False)])
def test_free_front_camera_lighting_and_retake(chromium, static_url, width, automatic):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": width, "height": 900})
    checks = []
    def verify(route):
        checks.append(route.request.url)
        route.fulfill(json={"side":"front", "accepted":True})
    page.route("**/api/centering/check-front", verify)
    try:
        page.goto(static_url.replace("index.html", "calculator.html"))
        page.evaluate("""()=>{
            const c=document.createElement('canvas'), g=c.getContext('2d');
            c.width=1600;c.height=2000;g.scale(2,2);
            window.lit=false;
            setInterval(()=>{
                g.fillStyle='#222';g.fillRect(0,0,800,1000);
                if(!window.lit)return;
                g.fillStyle='#ddd';g.fillRect(114,100,572,800);
                g.fillStyle='#345';
                for(let i=140;i<660;i+=20)for(let j=125;j<880;j+=20)g.fillRect(i,j,9,9);
            },50);
            navigator.mediaDevices.getUserMedia=async()=>window.testStream=c.captureStream(20);
        }""")
        page.click("#captureBtn")
        expect(page.locator("#gc-status")).to_contain_text("Too dark")
        if automatic:
            page.evaluate("window.lit=true")
            expect(page.locator("#guided-camera")).to_have_attribute("data-signal","ready")
        else:
            page.click("#gc-shoot")
            expect(page.locator("#gc-status")).to_contain_text("Review recommended")
            page.click("#gc-again")
            page.evaluate("window.lit=true")
            expect(page.locator("#gc-shoot")).to_be_enabled()
            page.click("#gc-shoot")
        expect(page.locator("#gc-use")).to_be_visible()
        assert page.evaluate("testStream.getTracks().every(t=>t.readyState==='ended')")
        page.click("#gc-use")
        expect(page.locator("#canvas")).to_have_attribute("data-measurable","true")
        assert page.locator(".upload-frame img").evaluate("im=>[im.naturalWidth, im.naturalHeight]")==[1600,2000]
        assert len(checks)==1
        page.get_by_role("button",name="Replace Photo").click()
        expect(page.locator("#guided-camera")).to_be_visible()
        page.click("#gc-close")
        expect(page.locator("#canvas")).to_have_attribute("data-measurable","true")
    finally:
        page.close()


@pytest.mark.parametrize("tool,viewport,frame,aspect", [
    (True, (390, 844), (1600, 2000), 7/5),
    (False, (844, 390), (2000, 1600), .6),
    (False, (1440, 900), (1600, 2000), 5/7),
])
def test_perimeter_overlay(chromium, static_url, tool, viewport, frame, aspect):
    """Synthetic live frames. Measure the actual guide passed to the lighting sampler."""
    from playwright.sync_api import expect
    page = chromium.new_page(viewport=dict(zip(("width", "height"), viewport)))
    try:
        page.goto(static_url.replace("index.html", "calculator.html") if tool else static_url)
        page.evaluate("""([w,h,ratio])=>{
            const inspect=captureLighting.inspect;
            captureLighting.inspect=(id,guide,...rest)=>{
                window.lastGuide=guide;
                return inspect(id,guide,...rest);
            };
            const c=document.createElement('canvas'),g=c.getContext('2d');
            c.width=w;c.height=h;
            const W=.8*Math.min(w,h*ratio),H=W/ratio;
            window.spin=.14;
            function draw(){
                g.fillStyle='#222';g.fillRect(0,0,w,h);
                g.save();g.translate(w/2,h/2);g.rotate(spin);
                g.fillStyle='#ccc';g.fillRect(-W/2,-H/2,W,H);
                g.fillStyle='#345';
                for(let x=25-W/2;x<W/2-25;x+=36)
                    for(let y=25-H/2;y<H/2-25;y+=36)g.fillRect(x,y,16,16);
                g.restore();
            }
            draw();setInterval(draw,50);
            navigator.mediaDevices.getUserMedia=async()=>c.captureStream(20);
        }""", [*frame, aspect])
        page.locator(".gc-launch").first.click()
        expect(page.locator("#gc-status")).to_contain_text("counterclockwise")
        rotated = page.evaluate("lastGuide.perimeter.points")
        assert rotated[1][1] > rotated[0][1] + 3
        page.evaluate("spin=0")
        expect(page.locator("#guided-camera")).to_have_attribute("data-signal", "ready")
        tracked = page.evaluate("lastGuide.perimeter.points")
        assert abs(tracked[1][1] - tracked[0][1]) < 2
        ratio = page.evaluate("""()=>{
            const [[a,b],[c,d]]=lastGuide.segments;
            return (b[0]-a[0])/(d[1]-c[1]);
        }""")
        assert ratio == pytest.approx(aspect, abs=.015)
        expect(page.locator("#gc-use")).to_be_visible()
        still = page.locator("#gc-still")
        expect(still).to_have_attribute("data-method","automatic")
        assert still.evaluate("c=>[c.width,c.height]") == list(frame)
        # The central crosshair must not be burned into the original still.
        assert still.evaluate("""c=>{
            const [r,g,b]=c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data;
            return g<=b+5;
        }""")
    finally:
        page.close()


def test_library_geometry_uses_catalog_and_resets_on_edit(chromium, static_url):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    item = {"subject":"Example", "domain":"Baseball", "width_mm":45, "height_mm":75}
    page.route("**/api/card/catalog/search", lambda r:r.fulfill(json={"items":[item],"total":1}))
    try:
        page.goto(static_url)
        page.locator('[data-tab="card-intelligence"]').click()
        page.locator("#ci-catalog input").first.fill("Example")
        page.get_by_role("button",name="Search catalog").first.click()
        page.get_by_role("button",name="Fill card details").click()
        page.evaluate("""async()=>{
            const inspect=captureLighting.inspect;
            captureLighting.inspect=(id,guide,...args)=>{
                const [[a,b],[c,d]]=guide.segments;
                window.ratio=(b[0]-a[0])/(d[1]-c[1]);
                return inspect(id,guide,...args);
            };
            const c=document.createElement('canvas');
            c.width=1200;c.height=1600;
            window.photo=new Image();photo.src=c.toDataURL();await photo.decode();
        }""")
        def geometry():
            return page.evaluate("()=>[checkPhotoRegion('front_full',photo),ratio]")
        issue, ratio = geometry()
        assert "Too dark" in issue
        assert ratio == pytest.approx(.6)
        page.locator("#ci-name").fill("Different card")
        assert geometry()[1] == pytest.approx(5/7)
        for domain, expected in [("Pokémon",63/88),("Magic: The Gathering",63/88),("Yu-Gi-Oh!",59/86)]:
            page.evaluate("domain=>{GemIdentity.captureCard=()=>({domain})}", domain)
            assert geometry()[1] == pytest.approx(expected)
    finally:
        page.close()


@pytest.mark.parametrize('width', [390, 1280])
def test_scan_card_front_to_reverse(chromium, static_url, width):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width":width, "height":844})
    checks = []
    page.route("**/api/smart", lambda r:r.fulfill(json={"enabled":True, "default":True}))

    def capture(route):
        body = route.request.post_data_buffer
        checks.append(body)
        route.fulfill(json={"accepted":True,"scan":{"choices":["Possible base","Possible parallel"],
                          "identified":False,"scan_status":"printing"}})

    page.route("**/api/photo/capture-check", capture)
    page.route("**/api/smart/check", lambda r:r.fulfill(json={
        "slots":["back_full","front_full"],"choices":["Refined card"],"identified":True,
        "sides":{s:{"ready":{},"suggestions":[]} for s in ("front","back")}}))
    try:
        page.goto(static_url)
        expect(page.locator("#smart-start")).to_have_text("Scan Card")
        page.locator("#front_full").set_input_files(make_photo())
        expect(page.locator("#smart-match")).to_contain_text("parallel")
        assert len(checks)==1 and b'name="scan"' in checks[0]
        page.get_by_role("button",name="Use Possible base").click()
        page.evaluate("window.original=document.querySelector('#front_full').files[0]")
        page.locator("#back_full").set_input_files(make_photo())
        expect(page.locator("#scan-candidates")).to_contain_text("Refined card")
        expect(page.locator("#smart-name")).to_have_value("Possible base")
        assert page.evaluate("original===document.querySelector('#front_full').files[0]")
        assert len(checks)==2 and b'name="scan"' not in checks[1]
        page.locator("#front_full").set_input_files([])
        expect(page.locator("#smart-name")).to_have_value("")
        expect(page.locator("#scan-candidates")).to_be_empty()
    finally:
        page.close()


def test_camera_voice_opt_in(chromium, static_url):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    try:
        page.add_init_script("""
            window.cues=[];
            Object.defineProperty(window,'speechSynthesis',{value:{
                speak:line=>cues.push(line.text),cancel:()=>cues.push('cancel')
            }});
            window.SpeechSynthesisUtterance=class {constructor(text){this.text=text;}};
            Object.defineProperty(navigator,'mediaDevices',{value:{
                getUserMedia:async()=>{throw Error('denied');}
            }});
        """)
        page.goto(static_url, wait_until="domcontentloaded")
        page.locator(".gc-launch").first.click()
        expect(page.locator("#gc-status")).to_contain_text("Camera unavailable")
        assert page.evaluate("cues.length") == 0
        page.click("#gc-voice")
        page.wait_for_function("cues.length===1")
        assert page.evaluate("cues[0]") == page.locator("#gc-status").text_content()
        page.click("#gc-close")
        assert page.evaluate("cues[1]") == "cancel"
    finally:
        page.close()


@pytest.mark.parametrize("width", [390, 1440])
def test_saved_smart_report_recovers_after_gateway_timeout(chromium, app_url, width):
    from playwright.sync_api import expect
    from .synth import comprehensive_photos
    context = chromium.new_context(base_url=app_url, viewport={"width": width, "height": 844})
    try:
        page = context.new_page()
        page.goto("/app")
        page.click("#mode-smart")
        photos = comprehensive_photos()
        for key in ("front_full", "back_full"):
            page.locator("#"+key).set_input_files(dict(name=key+".jpg", mimeType="image/jpeg",
                                                       buffer=photos[key]))
        expect(page.locator("#go")).to_be_enabled(timeout=60000)
        saved = []

        def lose_response(route):
            result = route.fetch(timeout=120000)
            assert result.ok
            saved.append((route.request.headers["idempotency-key"], result.json()["id"]))
            route.fulfill(status=504, body="Gateway timeout")

        page.route("**/api/analyze?*", lose_response)
        with page.expect_response("**/api/analyze/result", timeout=150000) as recovered:
            page.click("#go")
        response = recovered.value
        assert response.ok and response.request.method == "GET"
        assert saved == [(response.request.headers["idempotency-key"], response.json()["id"])]
        assert response.json()["processing"]["photos_received"] == 2
        expect(page.locator(".report-lead")).to_be_visible()
        expect(page.locator(".analysis-submit-error")).to_be_hidden()
    finally:
        context.close()


def test_progress_does_not_queue_requests_behind_a_slow_save(chromium, app_url):
    page = chromium.new_page()
    try:
        page.goto(app_url)
        assert page.evaluate("""async () => {
            const manager=new AnalysisProgressManager();
            manager.analysisId='synthetic';
            let count=0, cancelled=false;
            const original=window.fetch;
            window.fetch=(url,options)=>new Promise((resolve,reject)=>{
                count++;
                options.signal.addEventListener('abort',()=>{
                    cancelled=true;
                    reject(new DOMException('Cancelled','AbortError'));
                });
            });
            try {
                const jobs=[manager.fetchProgress(),manager.fetchProgress(),manager.fetchProgress()];
                manager.stopPolling();
                await Promise.all(jobs);
                return [count,cancelled,manager.pollRequest===null];
            } finally { window.fetch=original; }
        }""") == [1, True, True]
    finally:
        page.close()


@pytest.mark.parametrize("width,status", [(320,"ready_to_analyze"), (375,"stopped"),
                                         (390,"collecting"), (430,"ready_to_analyze")])
def test_scan_finish_once(chromium, static_url, width, status):
    from contextlib import nullcontext
    page = chromium.new_page(viewport={"width":width, "height":844})
    submissions = []
    page.add_init_script(FLIP_CAMERA)
    page.route("**/api/smart", lambda r:r.fulfill(json={"enabled":True,"default":True}))
    page.route("**/api/photo/capture-check", lambda r:r.fulfill(json={"accepted":True}))
    page.route("**/api/smart/check", lambda r:r.fulfill(json={
        "slots":["back_full","front_full"],"choices":[],"identified":False,
        "readiness":{"status":status,"photographs":2,"summary":"Checked"},
        "sides":{s:{"ready":dict(centering=True,corners=True,edges=True,surface=True),
                    "structure":"visible_outline_only","suggestions":[]} for s in ("front","back")}}))
    def receive(route):
        submissions.append(route.request.post_data_buffer)
        route.fulfill(status=503,json={"detail":"Temporary interruption"})
    page.route("**/api/analyze*", receive)
    try:
        page.goto(static_url)
        page.click("#smart-start")
        page.wait_for_function("front_full.files.length===1",timeout=12000)
        # The request event precedes the route handler reading the multipart body.
        response = (page.expect_response("**/api/analyze*", timeout=20000)
                    if status == "ready_to_analyze" else nullcontext())
        with response:
            page.evaluate("window.flipped=true")
            page.wait_for_function("back_full.files.length===1 && !document.querySelector('#guided-camera').open",timeout=15000)
        assert len(submissions)==int(status=="ready_to_analyze")
        page.evaluate("window.smartCapture.finishScan()")
        page.wait_for_timeout(500)
        assert len(submissions)==int(status=="ready_to_analyze")
        if submissions:
            assert all(f'name="{s}"'.encode() in submissions[0] for s in ("front","back"))
        assert page.evaluate("front_full.files.length===1 && back_full.files.length===1 && tracks[0].readyState==='ended'")
    finally:
        page.close()
