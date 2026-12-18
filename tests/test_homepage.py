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
    assert f"{len(CHECKS)} photo checks" in response.text
    assert "25 experimental methods" in response.text
    assert "run on conventional hardware and do not determine your grade or confidence score" in response.text
    assert 'href="/static/gemgradeiq-home.css' in response.text
    assert response.text.count('class="gg-sample-header"') == 11
    assert response.text.count('class="gg-sample-footer"') == 11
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
    assert response.text.count("Sample · Tom Brady · Centering") == 1
    assert "tom-brady-downtown.webp" not in response.text
    assert response.text.index("Sample · Tarik Skubal · Centering") < response.text.index("THE PROCESS")
    assert response.text.index('id="technology"') < response.text.index("Sample · Tom Brady · Centering") < response.text.index('id="pricing"')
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
    for image in ("jahmyr-gibbs-kaboom.webp", "matthew-schaefer-rookie-auto.webp", "shohei-ohtani-topps-clean.webp", "cade-cunningham-obsidian-clean.webp", "kylian-mbappe-topps-finest.webp", "pikachu-card.webp", "tom-brady-yellow-downtown.webp", "tarik-skubal-orange-refractor.webp", "paul-skenes-tier-one-clean.webp", "cooper-flagg-maine-event.webp", "giant-dart-gpk.webp"):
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
        expect(page.locator(".gg-sample-image-slot")).to_have_count(11)
        # Exercise all lazy-loaded card files at every supported layout, including
        # the landscape sample. HTTP 200 alone does not establish image integrity.
        dimensions = page.locator(".gg-sample-image-slot img").evaluate_all("""async images =>
            Promise.all(images.map(async img => {
                img.loading = 'eager';
                await img.decode();
                return [img.naturalWidth, img.naturalHeight, +img.getAttribute('width'), +img.getAttribute('height')];
            }))""")
        assert len(dimensions) == 11
        assert all((w, h) == (aw, ah) and w > 0 and h > 0 for w, h, aw, ah in dimensions)
        sizes = page.locator(".gg-sample").evaluate_all("(figures) => figures.map(f => ({w:f.getBoundingClientRect().width,h:f.getBoundingClientRect().height}))")
        assert all(abs(s["w"]-sizes[0]["w"]) <= 1 and abs(s["h"]-sizes[0]["h"]) <= 2 for s in sizes), (width, sizes)
        assert abs(sizes[0]["w"] - min(350, width-32)) <= 1, (width, sizes[0])
        if width >= 861:
            # The existing samples retain their desktop positions after adding the foil tip.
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
        # Keep all four points visible at once. On mobile, auto-scrolling
        # between the two corners can move the target during a pointer action.
        page.evaluate("document.fonts.ready")
        canvas.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
        expect(canvas).to_be_in_viewport(ratio=1)
        for x, y, prompt in ((.1,.1,"Now tap the opposite corner."),
                             (.9,.9,"Tap the top-left, then bottom-right corners of the inner printed border."),
                             (.2,.2,"Now tap the opposite corner."),
                             (.8,.8,"Guides ready. Select Calculate Centering.")):
            box = canvas.bounding_box()
            canvas.click(position={"x": box["width"]*x, "y": box["height"]*y})
            expect(page.locator("#guideStatus")).to_have_text(prompt)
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


# Fingerprints of the alpha planes from the six original PNGs, in row-major order.
SOURCE_ALPHA = {
    "jamarr-chase-downtown": "f9dfe9f069cf341a015dc299712f674b0873e338555ae0171799721baaf76ff8",
    "patrick-mahomes-green-kaboom": "8a46a110b91e20a950a9142fa91de25817dc55ea64e7cb9b2b006ff826b9cacf",
    "tarik-skubal-orange-refractor": "13d06aece0634d981c4d7949a6b9029c44cea0096c9d728c6afb860e2bfd98ca",
    "tom-brady-yellow-downtown": "425969b40a3ed3f6a14792115835aab31e3751a94d959f36799caddc3b58c51d",
    "victor-wembanyama-alter-egos": "e8a9f80f44c5acc0f00ef0f2b41d1b4aa7e3700ed60ddfd1c63c32a51cbf9e40",
    "mickey-mantle-baseball-scoops": "128fae97f91bfb306585f4b1732caeefaa5e1d4c31ba3ea8917ceabe4c4ace36",
}

CARD_EXAMPLES = {
    "landing": [("Tarik Skubal", "tarik-skubal-orange-refractor"),
                ("Tom Brady", "tom-brady-yellow-downtown")],
    "calculator": [("Ja’Marr Chase", "jamarr-chase-downtown")],
    "profitability-calc": [("Patrick Mahomes", "patrick-mahomes-green-kaboom")],
    "guides": [("Mickey Mantle", "mickey-mantle-baseball-scoops")],
    "about": [("Victor Wembanyama", "victor-wembanyama-alter-egos")],
}


def test_supplied_card_files_and_routes(client):
    import hashlib
    import cv2
    import numpy as np

    for view, samples in CARD_EXAMPLES.items():
        html = client.get("/" if view == "landing" else "/" + view).text
        assert "/static/gemgradeiq-samples.css" in html
        for player, filename in samples:
            path = f"/static/illustrations/{filename}.webp"
            assert html.count(f'src="{path}"') == 1
            assert f"Sample · {player} · Centering" in html
            response = client.get(path)
            assert response.headers["content-type"] == "image/webp"
            pixels = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_UNCHANGED)
            assert pixels.shape[2] == 4
            assert hashlib.sha256(pixels[:, :, 3].tobytes()).hexdigest() == SOURCE_ALPHA[filename]
            assert (pixels.shape[1] > pixels.shape[0]) == (view == "calculator")


@pytest.mark.parametrize("width", [320, 375, 390, 768, 1024, 1440, 1920])
def test_supplied_cards_match_cooper_flagg(chromium, static_url, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    page.route("https://**", lambda route: route.abort())
    page.route("**/api/me", lambda route: route.fulfill(json={"paywall": False}))
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    frame_style = """f => {
        const style = getComputedStyle(f);
        return [f.offsetWidth, f.offsetHeight, style.boxShadow, style.padding, style.borderRadius,
                f.querySelector('.gg-sample-image-slot').offsetHeight];
    }"""
    try:
        for view, samples in CARD_EXAMPLES.items():
            page.goto(static_url.replace("index.html", view + ".html"), wait_until="domcontentloaded")
            if view == "landing":
                hero = page.locator(".gg-sample-hero").evaluate(frame_style)
                assert hero[0] == min(350, width - 32)
                assert page.locator(".gg-foil-example").bounding_box()["y"] < page.locator("#how-it-works").bounding_box()["y"]
            else:
                target = page.locator(".gg-jump").get_attribute("href")
                assert page.locator(target).is_visible()
            assert not errors, (view, errors)
            if view == "guides":
                cards = page.locator("#guidesGrid .guide-card")
                assert cards.count() == page.locator(".guide-list-item").count() > 0
                initial = cards.count()
                for category in ("basics", "grading", "preparation", "economics", "all"):
                    page.locator(f'[data-category="{category}"]').click()
                    active = page.locator(".category-filter.active[aria-pressed=true]")
                    assert active.get_attribute("data-category") == category
                    if category == "all":
                        assert cards.count() == initial
                    else:
                        assert 0 < cards.count() < initial
                        assert set(cards.locator(".guide-category").all_text_contents()) == {category}
                assert not errors, errors
            for player, name in samples:
                img = page.locator(f'.gg-sample img[src$="/{name}.webp"]')
                assert player in img.get_attribute("alt")
                assert img.evaluate("""async img => {
                    img.loading = 'eager';
                    await img.decode();
                    const style = getComputedStyle(img);
                    return img.naturalWidth === +img.getAttribute('width')
                        && img.naturalHeight === +img.getAttribute('height')
                        && style.objectFit === 'contain' && style.clipPath === 'none'
                        && style.filter === 'none' && img.offsetWidth > 0 && img.offsetHeight > 0;
                }""")
                assert img.locator("xpath=ancestor::figure").evaluate(frame_style) == hero
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    finally:
        page.close()


def public_routes():
    """All published HTML endpoints, including guides outside the main catalog."""
    from gradeforge.app import STATIC
    return ["/", "/app", "/admin", "/calculator", "/profitability-calc", "/guides",
            "/about", "/contact", "/faq", "/pricing", "/privacy", "/terms"] + [
        "/guide/" + path.stem for path in sorted((STATIC / "guides").glob("*.html"))
    ]


def test_every_internal_destination_and_recovery_page(client):
    from urllib.parse import urljoin, urlsplit

    documents = {}
    for path in [*public_routes(), "/missing-page", "/guide/missing-guide"]:
        response = client.get(path, headers={"Accept": "text/html"})
        assert response.status_code == (404 if "missing" in path else 200), path
        assert "/static/site.css" in response.text and "/static/site.js" in response.text, path
        assert "G-XXXXXXXXXX" not in response.text
        assert response.text.count('rel="icon"') == 1, path
        assert 'href="/static/gem-favicon-diamond.png"' in response.text, path
        assert 'src="/static/gem-logo-diamond.png"' in response.text, path
        document = Links()
        document.feed(response.text)
        documents[path] = document
        assert {"main", "gg-nav"} <= document.ids, path
    for path, doc in documents.items():
        for link in doc.links:
            target = urlsplit(urljoin(path, link))
            if target.scheme or target.netloc:
                continue
            assert link and link != "#" and target.path in documents, (path, link)
            if target.fragment:
                assert target.fragment in documents[target.path].ids, (path, link)
    for path in ("/api/missing", "/static/no-such-style.css"):
        error = client.get(path, headers={"Accept": "text/html"})
        assert error.status_code == 404 and "detail" in error.json()
    assert client.get("/guide/missing-guide").json()["detail"] == "Guide not found"


@pytest.mark.parametrize("width", [320, 1440])
def test_all_routes_share_brand_and_fit(chromium, app_url, width):
    from playwright.sync_api import expect

    page = chromium.new_page(viewport={"width": width, "height": 840})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route("https://**", lambda route: route.abort())
    try:
        for path in [*public_routes(), "/missing-page"]:
            page.goto(app_url[:-4] + path, wait_until="domcontentloaded")
            expect(page.locator("main h1").first).to_be_visible()
            expect(page.locator(".gg-header .gg-brand")).to_have_accessible_name("GemGradeIQ home")
            assert page.evaluate("""async () => {
              const font = await document.fonts.load('700 16px "Plus Jakarta Sans"');
              return font.length > 0 && font.every(f => f.status === 'loaded') &&
                [...document.querySelectorAll('body,h1,h2,p,button,input,select,textarea,.gg-brand')]
                  .filter(el => el.offsetWidth).every(el => getComputedStyle(el).fontFamily.startsWith('"Plus Jakarta Sans"'));
            }"""), path
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
            assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)", path
            assert page.locator(".gg-nav .gg-primary").evaluate(
                "el => [getComputedStyle(el).backgroundImage, getComputedStyle(el).color]"
            ) == [
                "linear-gradient(135deg, rgb(102, 235, 203) 0%, rgb(118, 199, 255) 48%, rgb(193, 154, 255) 100%)",
                "rgb(24, 34, 54)",
            ], path
            if width == 320:
                menu = page.locator(".gg-menu")
                menu.click()
                expect(page.locator("#gg-nav")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
                page.keyboard.press("Escape")
                expect(menu).to_be_focused()
                expect(page.locator("#gg-nav")).to_be_hidden()
            assert not errors, (path, errors)
    finally:
        page.close()


def test_economics_grade_fees_batch_and_invalid_inputs(chromium, app_url):
    from playwright.sync_api import expect

    page = chromium.new_page(viewport={"width": 375, "height": 810})
    try:
        page.goto(app_url[:-4] + "/profitability-calc")
        expect(page.locator("#totalCost")).to_have_text("$43.00")
        expect(page.locator("#breakEvenGrade")).to_have_text("$180.50")
        page.fill("#quantity", "2")
        page.fill("#membershipCost", "10")
        expect(page.locator("#totalCost")).to_have_text("$96.00")
        expect(page.locator("#costPerCard")).to_have_text("$48.00")
        expect(page.locator("#summaryText")).to_contain_text("$129.00 in total ($64.50 per card)")
        expect(page.locator("#breakEvenGrade")).to_have_text("$185.50")
        expect(page.locator(".scenario-profit").first).to_have_text("$129.00")
        page.select_option("#grade", "9")
        expect(page.locator("#gradedValue")).to_have_value("150.00")
        expect(page.locator("#incrementalProfit")).to_have_text("-$71.00")
        expect(page.locator(".scenario-profit").nth(1)).to_have_text("-$71.00")
        page.fill("#gradedValue", "185.50")
        expect(page.locator("#breakdownTotalProfit")).to_have_text("$0.00")
        page.select_option("#company", "cgc")
        page.select_option("#service", "express")
        expect(page.locator("#baseFee")).to_have_value("48.00")
        expect(page.locator(".scenario-title").first).to_have_text("CGC 10")
        expect(page.locator("#gradedValue")).to_have_value("185.50")
        for bad in ["", "0", "1.5", "1001"]:
            page.fill("#quantity", bad)
            expect(page.locator("#totalCost")).to_have_text("—")
            expect(page.locator("#scenarioGrid")).to_be_empty()
        page.fill("#quantity", "3")
        page.fill("#gradedValue", "-1")
        expect(page.locator("#breakdownTotalProfit")).to_have_text("—")
        page.fill("#gradedValue", "250")
        expect(page.locator("#breakEvenGrade")).to_have_text("$211.84")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        page.close()


def test_access_faq_and_contact(chromium, app_url):
    from playwright.sync_api import expect

    page = chromium.new_page(viewport={"width": 390, "height": 840})
    root = app_url[:-4]
    try:
        page.goto(root + "/pricing")
        expect(page.locator("#gg-price-title")).to_have_text("Free access currently available")
        expect(page.locator("#gg-paid")).to_be_hidden()
        page.route("**/api/me", lambda route: route.fulfill(json={
            "paywall": True, "billing_ready": True, "price": "$9/month", "per_grade": "$2"}))
        for path in ("/", "/pricing"):
            page.goto(root + path)
            expect(page.locator("#gg-monthly")).to_have_text("$9/month")
            expect(page.locator("#gg-per-grade")).to_have_text("$2")
            expect(page.locator("#gg-paid")).to_be_visible()
        page.route("**/api/me", lambda route: route.fulfill(status=503))
        page.goto(root + "/pricing")
        expect(page.locator("#gg-paid")).to_be_hidden()
        expect(page.locator("#gg-price-status")).to_contain_text("could not be checked")
        page.goto(root + "/faq")
        items = page.locator("details.faq-item")
        assert items.count() >= 15
        for item in items.all():
            item.locator("summary").focus()
            page.keyboard.press("Enter")
            expect(item.locator(".faq-answer")).to_be_visible()
            page.keyboard.press("Space")
            expect(item.locator(".faq-answer")).to_be_hidden()
        page.goto(root + "/contact")
        page.locator(".submit-btn").click()
        expect(page.locator("#name")).to_be_focused()
        page.fill("#name", "Sample User")
        page.fill("#email", "test@example.com")
        page.select_option("#subject", "bug")
        page.fill("#message", "Draft & test")
        # Headless Chromium has no email client. The UI must retain the draft.
        page.locator(".submit-btn").click()
        expect(page.locator("#draft-status")).to_contain_text("bugs@gradeforge.app")
        expect(page.locator("#message")).to_have_value("Draft & test")
    finally:
        page.close()


def test_tool_navigation_and_dataset_forms(chromium, app_url):
    from playwright.sync_api import expect

    page = chromium.new_page(viewport={"width": 320, "height": 820})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        page.goto(app_url)
        for tab in ("single-card", "bulk-uploads", "grading-standards", "psa-data", "card-intelligence", "dataset"):
            button = page.locator(f'[data-tab="{tab}"]')
            button.click()
            expect(button).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".tab-content.active")).to_have_id(tab)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab
        expect(page.locator(".grade-scale dt")).to_have_count(10)
        expect(page.locator("#dsv")).to_contain_text("Collection funnel")
        for view, content in (("models", "Model versions"), ("integrity", "Leakage audit"),
                              ("annotate", "Link pre-grading photographs"), ("cards", "Register a physical card")):
            page.locator("#ds").get_by_role("button", name=view, exact=True).click()
            expect(page.locator("#dsv")).to_contain_text(content)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), view
        page.get_by_label("Label", exact=True).fill("QA example")
        page.get_by_role("checkbox", name="I took these photographs").check()
        page.get_by_role("button", name="Register", exact=True).click()
        expect(page.locator("#dsv")).to_contain_text("Link analysed photographs")
        expect(page.locator("#dsv")).to_contain_text("QA example")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
    finally:
        page.close()


def test_annotation_box_belongs_to_selected_side(chromium, app_url):
    from playwright.sync_api import expect
    from .test_photo_upload_lifecycle import make_photo

    page = chromium.new_page(viewport={"width": 390, "height": 840}, has_touch=True)
    image = make_photo()["buffer"]
    saved = []

    def annotation(route):
        if route.request.method == "POST":
            saved.append(route.request.post_data_json)
            route.fulfill(json={"warning": None})
        else:
            route.fulfill(json={"items": []})

    page.route("**/api/dataset/cards", lambda r: r.fulfill(json={
        "items": [{"card_uid": "test", "n_images": 1, "label": "Test"}]}))
    page.route("**/api/dataset/cards/test", lambda r: r.fulfill(json={
        "images": [{"analysis_id": "abc", "phase": "pre_grading"}]}))
    page.route("**/api/dataset/annotations*", annotation)
    page.route("**/api/history/abc/image/*", lambda r: r.fulfill(body=image, content_type="image/png"))
    try:
        page.goto(app_url)
        page.locator('[data-tab="dataset"]').click()
        page.locator("#ds").get_by_role("button", name="annotate", exact=True).click()
        page.get_by_label("Annotator", exact=True).fill("Tester")
        canvas = page.locator("#dsv canvas")

        def mark():
            expect(canvas).to_be_visible()
            canvas.scroll_into_view_if_needed()
            box = canvas.bounding_box()
            page.mouse.move(box["x"] + 24, box["y"] + 24)
            page.mouse.down()
            page.mouse.move(box["x"] + 76, box["y"] + 90)
            page.mouse.up()

        mark()
        page.get_by_label("Side", exact=True).select_option("back")
        expect(canvas).to_be_visible()
        save = page.get_by_role("button", name="Save annotation")
        save.click()
        expect(page.locator("#dsv [role=status]")).to_contain_text("drag a box")
        assert not saved
        mark()
        save.click()
        expect(page.locator("#dsv [role=status]")).to_contain_text("saved")
        assert len(saved) == 1 and saved[0]["side"] == "back"
        assert saved[0]["box"][2] > 0 and saved[0]["box"][3] > 0
    finally:
        page.close()
