from .test_partial_scan_evidence import EmptyChecklist
from gradeforge.intelligence.identify import rank
from gradeforge.smart_capture import scan_choices
from .test_photo_upload_lifecycle import chromium, static_url


def test_unconfirmed_scan_is_not_a_selection(chromium, static_url):
    from playwright.sync_api import expect
    match = rank(EmptyChecklist(), {"front":"Panini Mosaic 2020", "back":"2021"})
    assert match["partial_identity"] == {"manufacturer":["Panini"],"product":["Mosaic"],
                                   "year":["2020","2021"]}
    scan = scan_choices(match, None)
    assert not scan["choices"] and not scan["identified"] and not scan["capture_card"]
    page = chromium.new_page(viewport={"width":320,"height":800})
    try:
        page.route("**/api/smart", lambda r:r.fulfill(json={"enabled":True,"default":True}))
        page.goto(static_url)
        page.wait_for_function("!!window.smartCapture")
        assert page.evaluate("x=>partialCardText(x)", scan) == "Possible details · Panini · Mosaic. Exact card unconfirmed."
        page.evaluate("x=>displayPSAData({identification:x,gem:{characteristics:[]}})", match)
        summary = page.locator("#analysis-results-container .ggiq-summary")
        expect(summary).to_contain_text("Panini · Mosaic")
        expect(summary).not_to_contain_text("2021")
        assert not page.locator("#smart-name").input_value()
        for evidence in ({"conflicts":["number"]},{"visual":{"front":{"side_hint":"back"}}}):
            assert not scan_choices(dict(match,evidence=evidence),None).get("partial_identity")
    finally:
        page.close()
