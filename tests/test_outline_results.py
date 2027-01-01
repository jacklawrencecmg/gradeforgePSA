"""Exercise the production report renderer for partial perimeter measurements."""
import pytest
from .test_photo_upload_lifecycle import chromium, static_url


@pytest.mark.parametrize("width", [390, 1440])
def test_outline_results_keep_limits_and_do_not_infer_condition(chromium, static_url, width):
    from playwright.sync_api import expect
    page = chromium.new_page(viewport={"width": width, "height": 844})
    try:
        page.goto(static_url, wait_until="domcontentloaded")
        page.click('[data-tab="psa-data"]')
        corner = dict(id="front_corner_tl", label="Front TL corner", group="corners",
                      side="front", status="not_assessable", impact="open", roi_state="no",
                      detail={"radius_mm": .12})
        edge = dict(id="back_edge_bottom", label="Back bottom edge", group="edges",
                    side="back", status="limited", impact="open", roi_state="partial",
                    detail={"roughness_rms_mm": 0})
        report = dict(gem=dict(characteristics=[corner, edge]),
                      analysis_confidence=dict(categories={"corners": {"evaluated": 0}}))
        page.evaluate("report=>displayPSAData(report)", report)
        summary = page.locator("#analysis-results-container .ggiq-summary")
        expect(summary).to_contain_text("Outline measured", timeout=1500)
        expect(summary).not_to_contain_text("No issue detected")
        measurements = summary.locator(".outline-measurements")
        measurements.locator("summary").click(timeout=2000)
        expect(measurements).to_contain_text("Front top-left corner · radius 0.12 mm")
        expect(measurements).to_contain_text("Back bottom edge · roughness (RMS) 0 mm")
        expect(measurements).to_contain_text("Whitening remains uncertain")
        expect(summary).not_to_contain_text("Projected PSA Grade")
        corner["detail"] = {"radius_mm": -1}
        edge["detail"] = {"roughness_rms_mm": False}
        page.evaluate("report=>displayPSAData(report)", report)
        expect(measurements).to_have_count(0)
        expect(summary).not_to_contain_text("Outline measured", timeout=1500)
    finally:
        page.close()
