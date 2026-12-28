"""Exercise the actual report renderer with a controlled rectified-image endpoint."""
import pytest
from .test_photo_upload_lifecycle import chromium, static_url, make_photo


@pytest.mark.parametrize("width", [390, 1440])
def test_switch_face_and_zoom_only_on_matching_canvas(chromium, static_url, width):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": width, "height": 844})
    png = make_photo()["buffer"]
    page.route("**/api/history/fixture/image/*", lambda r: r.fulfill(body=png, content_type="image/png"))
    try:
        page.goto(static_url, wait_until="domcontentloaded")
        page.click('[data-tab="psa-data"]')
        finding = dict(side="front", target="artwork", category="linear_mark",
                       sources=["abc", "xyz"], box=[.3, .2, .25, .125], status="suspected", severity="unresolved", finding_id="a")
        report = dict(id="fixture", front=dict(ok=True, findings=[
            dict(id="a", summary="Check again", evidence=dict(files={
                "primary_original": dict(file="front_a_primary_original.png", label="Inspect crop")}))]),
            back=dict(ok=True), integrity=dict(outcome="partial"),
            digital_twin=dict(sides=dict(
                front=dict(geometry=dict(canvas=[800, 1100]),
                           observations=[dict(role="light1", container="angled_1", sha256="abc", verified=True),
                                         dict(role="light2", container="angled_2", sha256="xyz", verified=False)],
                           coverage=[dict(region="edge_top", status="visible")]),
                back=dict(geometry=dict(canvas=[100, 200]))),
                defects=[finding, dict(finding, side="back"), dict(finding, status="rejected"),
                         dict(finding, box=[-.2, .3, .5, .1])]))
        page.evaluate("report=>displayPSAData(report)", report)
        twin = page.locator("#card-twin")
        twin.locator("summary").first.click()
        expect(twin.get_by_role("status")).to_contain_text("Choose a finding")
        picker = twin.locator('[aria-label="Inspect finding"]')
        expect(picker.locator("option")).to_have_count(3)
        picker.select_option("0")
        expect(twin.get_by_text("Inspect crop")).to_have_attribute(
            "href", "/api/history/fixture/evidence/front_a_primary_original.png")
        expect(twin.get_by_text("Download supporting photo", exact=False)).to_have_attribute(
            "href", "/api/history/fixture/original/front/light1")
        marker = twin.locator("img + div")
        expect(marker).to_be_visible()
        start = marker.bounding_box()["width"]
        twin.locator('[aria-label="Viewing zoom"]').select_option("2")
        assert marker.bounding_box()["width"] == pytest.approx(2 * start, abs=1)
        assert twin.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        picker.select_option("1")
        expect(marker).to_be_hidden()
        expect(twin.get_by_text("Location unavailable", exact=False)).to_be_visible()
        twin.locator('[aria-label="Card side"]').select_option("back")
        expect(twin.get_by_role("status")).to_contain_text("Markers unavailable")
        picker.select_option("0")
        expect(marker).to_be_hidden()
        expect(twin.get_by_text("Inspect crop")).to_have_count(0)
    finally:
        page.close()
