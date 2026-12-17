"""Homepage link, access and responsive browser regression."""
from html.parser import HTMLParser
import pytest
from fastapi.testclient import TestClient
from gradeforge.app import app
from gradeforge.cv.view_analysis import CHECKS
from .test_photo_upload_lifecycle import static_url, chromium

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])

def test_homepage_navigation_and_indexing():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    parser = Links()
    parser.feed(response.text)
    for link in set(parser.links):
        if link.startswith("#"):
            assert link[1:] in parser.ids, link
        elif link.startswith("/"):
            assert client.get(link).status_code == 200, link
    assert "G-XXXXXXXXXX" not in response.text
    assert "99%" not in response.text
    assert "48+ analytical features" in response.text
    assert "Quantum-inspired analysis" in response.text
    assert "Quantum machine learning" in response.text
    for check in CHECKS:
        assert response.text.count(f'data-check="{check}"') == 1
    assert response.text.count('class="gg-tech-card"') == 10
    assert "How our technology helps predict your PSA grade" in response.text
    assert "Results cannot guarantee the actual PSA determination or final assigned grade." in response.text
    assert "All official grades are determined exclusively by PSA." in response.text
    assert "Statistical grade probabilities are reported separately when supported by a validated model." in response.text
    assert "PSA Grade Predictor" in response.text
    assert "experimental methods being developed" in response.text
    assert 'href="/static/gemgradeiq-home.css' in response.text
    assert response.text.count('class="gg-sample-header"') == 10
    assert response.text.count('class="gg-sample-footer"') == 10
    assert "Sample · Giant Dart · Centering" in response.text
    assert response.text.count("Sample · Giant Dart · Centering") == 1
    assert response.text.count('class="gg-feature gg-process-step"') == 4
    assert response.text.index('id="how-it-works"') < response.text.index("Sample · Giant Dart · Centering") < response.text.index('id="technology"')
    assert 'class="gg-btn gg-free-centering" href="/calculator"' in response.text
    assert client.get("/calculator").status_code == 200
    assert '<a href="/profitability-calc">Card Economics</a>' in response.text
    assert client.get("/profitability-calc").status_code == 200
    assert "Sample · Cooper Flagg · Centering" in response.text
    assert "Sample · Paul Skenes · Centering" in response.text
    assert response.text.count("Sample · Paul Skenes · Centering") == 1
    assert "paul-skenes-tier-one.webp" not in response.text
    assert "Sample · Tom Brady · Centering" in response.text
    assert "Sample · Pikachu · Centering" in response.text
    assert "Mintwing" not in response.text
    assert response.text.index("Sample · Cooper Flagg · Centering") < response.text.index("Sample · Jahmyr Gibbs · Centering")
    assert response.text.index('id="faq"') < response.text.index("Sample · Pikachu · Centering")
    assert response.text.count("Sample · Cooper Flagg · Centering") == 1
    assert response.text.count("Sample · Pikachu · Centering") == 1
    assert response.text.count("Sample · Jahmyr Gibbs · Centering") == 1
    assert "jahmyr-gibbs-topps-now.webp" not in response.text
    assert response.text.count("Sample · Cade Cunningham · Centering") == 1
    assert "cade-cunningham-obsidian.webp" not in response.text
    assert response.text.count("Sample · Shohei Ohtani · Centering") == 1
    assert "shohei-ohtani-topps.webp" not in response.text
    assert "Sample · Matthew Schaefer · Centering" in response.text
    assert "Auston Matthews" not in response.text
    assert "Austin Meadows" not in response.text
    for image in ("jahmyr-gibbs-kaboom.webp", "matthew-schaefer-rookie-auto.webp", "shohei-ohtani-topps-clean.webp", "cade-cunningham-obsidian-clean.webp", "kylian-mbappe-topps-finest.webp", "pikachu-card.webp", "tom-brady-downtown.webp", "paul-skenes-tier-one-clean.webp", "cooper-flagg-maine-event.webp", "giant-dart-gpk.webp"):
        asset_path = f"/static/illustrations/{image}"
        assert f'src="{asset_path}"' in response.text
        asset = client.get(asset_path)
        assert asset.status_code == 200
        assert asset.headers["content-type"].startswith("image/webp")
    assert client.get("/robots.txt").status_code == 200
    assert client.get("/sitemap.xml").status_code == 200
    assert "https://gradeforgepsa.fly.dev/sitemap.xml" in client.get("/robots.txt").text
    assert "https://gradeforgepsa.fly.dev/app" in client.get("/sitemap.xml").text

@pytest.mark.parametrize("width", [375, 390, 768, 1024, 1440, 1920])
def test_homepage_layout_and_access(chromium, static_url, width):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.route("**/api/me", lambda route: route.fulfill(json={"paywall": False}))
        page.goto(static_url.replace("index.html", "landing.html"), wait_until="domcontentloaded")
        expect(page.locator("h1")).to_be_visible()
        expect(page.locator(".gg-hero .gg-free-centering")).to_be_visible()
        expect(page.locator(".gg-hero .gg-free-centering")).to_have_attribute("href", "/calculator")
        expect(page.locator("#how-it-works .gg-process-step")).to_have_count(4)
        expect(page.locator("#how-it-works .gg-process-step").first.locator("img")).to_have_attribute("src", "/static/illustrations/shohei-ohtani-topps-clean.webp")
        expect(page.locator("#how-it-works .gg-process-step").last.locator("img")).to_have_attribute("src", "/static/illustrations/giant-dart-gpk.webp")
        assert page.locator("#how-it-works .gg-process-grid").evaluate("(el) => getComputedStyle(el).gridTemplateColumns.split(' ').length") == (2 if 800 <= width <= 860 else 1)
        expect(page.locator(".gg-sample-hero img")).to_have_attribute("src", "/static/illustrations/cooper-flagg-maine-event.webp")
        expect(page.locator(".gg-sample-image-slot")).to_have_count(10)
        # Exercise all lazy-loaded card files at every supported layout, including
        # the landscape sample. HTTP 200 alone does not establish image integrity.
        dimensions = page.locator(".gg-sample-image-slot img").evaluate_all("""async images =>
            Promise.all(images.map(async img => {
                img.loading = 'eager';
                await img.decode();
                return [img.naturalWidth, img.naturalHeight, +img.getAttribute('width'), +img.getAttribute('height')];
            }))""")
        assert len(dimensions) == 10
        assert all((w, h) == (aw, ah) and w > 0 and h > 0 for w, h, aw, ah in dimensions)
        sizes = page.locator(".gg-sample").evaluate_all("(figures) => figures.map(f => ({w:f.getBoundingClientRect().width,h:f.getBoundingClientRect().height}))")
        assert all(abs(s["w"]-sizes[0]["w"]) <= 1 and abs(s["h"]-sizes[0]["h"]) <= 2 for s in sizes), (width, sizes)
        assert abs(sizes[0]["w"] - min(350, width-32)) <= 1, (width, sizes[0])
        if width >= 861:
            # Left/right positions alternate across every successive sample.
            sequence = [
                (".gg-hero-sample", ".gg-intro"),
                ("#features .gg-sample", "#features .gg-sample-heading .gg-section-heading"),
                *[(f"#how-it-works .gg-process-step:nth-child({i}) .gg-sample", f"#how-it-works .gg-process-step:nth-child({i}) .gg-process-copy") for i in range(1, 5)],
                ("#technology .gg-sample", "#technology .gg-sample-heading .gg-section-heading"),
                ("#pricing .gg-sample", "#pricing .gg-sample-heading .gg-section-heading"),
                ("#faq .gg-sample", "#faq .gg-sample-heading .gg-section-heading"),
                (".gg-final .gg-sample", ".gg-final-copy"),
            ]
            for i, (image_selector, text_selector) in enumerate(sequence):
                image = page.locator(image_selector).bounding_box()
                copy = page.locator(text_selector).bounding_box()
                assert image and copy
                assert (image["x"] > copy["x"]) == (i % 2 == 0), (width, i, image, copy)
        expect(page.locator("#faq .gg-sample img")).to_have_attribute("src", "/static/illustrations/pikachu-card.webp")
        expect(page.locator("#gg-price-title")).to_have_text("Free access currently available")
        expect(page.locator("#gg-paid")).to_be_hidden()
        if width <= 860:
            menu = page.locator(".gg-menu")
            expect(page.locator("#gg-nav")).to_be_hidden()
            menu.click()
            expect(menu).to_have_attribute("aria-expanded", "true")
            expect(page.locator("#gg-nav")).to_be_visible()
            economics = page.locator("#gg-nav").get_by_role("link", name="Card Economics", exact=True)
            expect(economics).to_be_visible()
            expect(economics).to_have_attribute("href", "/profitability-calc")
            assert economics.evaluate("(el) => getComputedStyle(el.parentElement).flexDirection") == "column"
            page.keyboard.press("Escape")
            expect(page.locator("#gg-nav")).to_be_hidden()
        cards = page.locator("#technology .gg-tech-card")
        expect(cards).to_have_count(10)
        for card in cards.all():
            expect(card.locator(".gg-tech-body")).to_be_hidden()
            card.locator("summary").click()
            expect(card.locator(".gg-tech-body")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            card.locator("summary").focus()
            page.keyboard.press("Enter")
            expect(card.locator(".gg-tech-body")).to_be_hidden()
        question = page.locator("#faq details").first
        question.locator("summary").click()
        expect(question.locator("p")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not errors, errors
    finally:
        page.close()


def test_sitewide_diamond_branding():
    from xml.etree import ElementTree
    from urllib.parse import urlsplit
    client = TestClient(app)
    sitemap = ElementTree.fromstring(client.get("/sitemap.xml").content)
    paths = [urlsplit(loc.text).path for loc in sitemap.iter() if loc.tag.split("}")[-1] == "loc"]
    assert "/" in paths and "/app" in paths and len(paths) >= 26
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, path
        assert 'src="/static/gem-logo-diamond.png"' in response.text, path
        assert 'href="/static/gem-favicon-diamond.png"' in response.text, path
        assert '/static/gem-logo.png' not in response.text, path
    for asset in ("gem-logo-diamond.png", "gem-favicon-diamond.png", "gem-logo.png"):
        response = client.get(f"/static/{asset}")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("image/png")


@pytest.mark.parametrize("width", [390, 1440])
def test_free_centering_front_only_lifecycle(chromium, static_url, width):
    from playwright.sync_api import expect
    from .test_photo_upload_lifecycle import make_photo
    page = chromium.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        def reply(side):
            page.unroute("**/api/centering/check-front")
            page.route("**/api/centering/check-front", lambda route: route.fulfill(
                json={"side": side, "reason": f"Test {side}"}))
        reply("back")
        page.goto(static_url.replace("index.html", "calculator.html"), wait_until="domcontentloaded")
        expect(page.locator("button[data-side='back']")).to_have_count(0)
        expect(page.locator("#captureBtn")).to_be_visible()
        expect(page.locator("#cameraInput")).to_have_attribute("capture", "environment")
        expect(page.locator("#removeBtn")).to_be_hidden()
        expect(page.locator("#canvas")).to_be_hidden()
        photo = make_photo()
        page.locator("#fileInput").set_input_files(photo)
        expect(page.locator("#sideStatus")).to_have_attribute("data-state", "back")
        expect(page.locator("#canvas")).to_be_visible()
        expect(page.locator("#canvas")).to_have_attribute("data-measurable", "false")
        expect(page.locator("#removeBtn")).to_be_visible()
        expect(page.locator("#clearBtn")).to_be_hidden()
        expect(page.locator("#calculateBtn")).to_be_disabled()
        for _ in range(4):
            page.locator("#canvas").click()
        expect(page.locator("#horizontalRatio")).to_have_text("—")
        expect(page.locator("#gradeDisplay")).to_be_hidden()
        page.locator("#removeBtn").click()
        expect(page.locator("#canvas")).to_be_hidden()
        expect(page.locator("#removeBtn")).to_be_hidden()
        expect(page.locator("#sideStatus")).to_have_attribute("data-state", "empty")
        assert page.locator("#fileInput").evaluate("(el) => el.files.length") == 0
        reply("unknown")
        page.locator("#cameraInput").set_input_files(photo)
        expect(page.locator("#sideStatus")).to_have_attribute("data-state", "unknown")
        expect(page.locator("#canvas")).to_have_attribute("data-measurable", "false")
        page.locator("#removeBtn").click()
        reply("front")
        page.locator("#cameraInput").set_input_files(photo)
        expect(page.locator("#sideStatus")).to_have_attribute("data-state", "front")
        expect(page.locator("#canvas")).to_have_attribute("data-measurable", "true")
        canvas = page.locator("#canvas")
        box = canvas.bounding_box()
        for x, y in ((.1,.1),(.9,.9),(.2,.2),(.8,.8)):
            canvas.click(position={"x": box["width"]*x, "y": box["height"]*y})
        expect(page.locator("#horizontalRatio")).to_have_text("—")
        expect(page.locator("#gradeDisplay")).to_be_hidden()
        expect(page.locator("#calculateBtn")).to_be_enabled()
        page.locator("#calculateBtn").click()
        for ratio_id in ("horizontalRatio", "verticalRatio"):
            value = page.locator("#" + ratio_id).inner_text()
            a, b = map(int, value.split("/"))
            assert a + b == 100 and abs(a - 50) <= 5, value
        expect(page.locator("#gradeNumber")).to_have_text("10")
        page.locator("#removeBtn").click()
        expect(page.locator("#horizontalRatio")).to_have_text("—")
        expect(page.locator("#gradeDisplay")).to_be_hidden()
        expect(page.locator("#canvas")).to_be_hidden()
        assert page.locator("#cameraInput").evaluate("(el) => el.files.length") == 0
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert not errors, errors
    finally:
        page.close()
