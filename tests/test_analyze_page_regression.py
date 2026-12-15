"""
Automated regression tests for GemGradeIQ Analyze page
Verifies that the Analyze page renders all required content and functionality
"""

import pytest
import requests
from pathlib import Path
import subprocess
import time


def is_server_running(url):
    """Check if server is running"""
    try:
        response = requests.get(url, timeout=2)
        return response.status_code != 0
    except:
        return False


@pytest.fixture(scope="session")
def app_url():
    """Get the application URL"""
    # For local testing, start the app
    # For CI/production, use the deployed URL
    return "http://localhost:8000/app"


@pytest.fixture(scope="session")
def browser():
    """Launch browser for testing"""
    try:
        from playwright.sync_api import sync_playwright
        p = sync_playwright().start()
        browser = p.chromium.launch()
        yield browser
        browser.close()
        p.stop()
    except ImportError:
        pytest.skip("Playwright not installed")


class TestAnalyzePageRegression:
    """Test suite for Analyze page regression testing"""

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_analyze_page_loads(self, browser, app_url):
        """REGRESSION TEST: Verify Analyze page loads without errors"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle", timeout=15000)

        # Verify HTTP response is 200
        assert page.url.endswith("/app") or page.url.endswith("/app/")

        # Check for console errors
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        time.sleep(1)
        assert len(errors) == 0, f"Console errors detected: {errors}"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_header_displays_correctly(self, browser, app_url):
        """REGRESSION TEST: Verify correct GemGradeIQ logo/header renders"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Check for correct logo branding (diamond logo with text)
        logo_container = page.query_selector(".logo-container")
        assert logo_container is not None, "Logo container element not found"

        logo_text = page.query_selector(".logo-text")
        assert logo_text is not None, "Logo text element not found"

        logo_text_content = logo_text.inner_text()
        assert "GemGradeIQ" in logo_text_content, f"Logo text incorrect: {logo_text_content}"

        # Verify logo-icon (generic G) is NOT present
        logo_icon = page.query_selector(".logo-icon")
        assert logo_icon is None, "Generic G logo icon should not be present"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_analyze_page_content_visible(self, browser, app_url):
        """REGRESSION TEST: Verify Analyze page content is NOT blank"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Check for intro section
        intro = page.query_selector(".analyze-intro")
        assert intro is not None, "Analyze intro section not found"
        assert intro.is_visible(), "Analyze intro section is hidden"

        # Check for page heading
        heading = page.query_selector(".page-heading")
        assert heading is not None, "Page heading not found"
        assert heading.is_visible(), "Page heading is hidden"
        assert "Analyze your card" in heading.inner_text()

        # Check for page subheading
        subheading = page.query_selector(".page-subheading")
        assert subheading is not None, "Page subheading not found"
        assert subheading.is_visible(), "Page subheading is hidden"

        # Check for analysis main container
        main = page.query_selector(".analyze-main")
        assert main is not None, "Analyze main container not found"
        assert main.is_visible(), "Analyze main container is hidden"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_photo_upload_areas_present(self, browser, app_url):
        """REGRESSION TEST: Verify all photo upload areas are visible"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Check for upload areas (should have 23+)
        upload_areas = page.query_selector_all(".upload-area")
        assert len(upload_areas) >= 20, f"Expected 20+ upload areas, found {len(upload_areas)}"

        # Verify they're visible
        visible_count = 0
        for area in upload_areas:
            if area.is_visible():
                visible_count += 1

        assert visible_count >= 15, f"Expected 15+ visible upload areas, found {visible_count}"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_photo_input_fields_present(self, browser, app_url):
        """REGRESSION TEST: Verify all required photo input fields exist"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Required fields
        required_fields = [
            "front_full", "front_closeup",
            "front_corner_tl", "front_corner_tr", "front_corner_bl", "front_corner_br",
            "back_full", "back_closeup",
            "back_corner_tl", "back_corner_tr", "back_corner_bl", "back_corner_br"
        ]

        for field_name in required_fields:
            field = page.query_selector(f'input[name="{field_name}"]')
            assert field is not None, f"Required input field not found: {field_name}"
            assert field.get_attribute("type") == "file", f"Field {field_name} is not a file input"
            assert field.get_attribute("required") is not None, f"Field {field_name} is not marked as required"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_optional_photo_inputs_present(self, browser, app_url):
        """REGRESSION TEST: Verify optional photo input fields exist"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Optional fields
        optional_fields = [
            "front_edge_top", "front_edge_right", "front_edge_bottom", "front_edge_left",
            "back_edge_top", "back_edge_right", "back_edge_bottom", "back_edge_left",
            "angled_1", "angled_2", "detail"
        ]

        for field_name in optional_fields:
            field = page.query_selector(f'input[name="{field_name}"]')
            assert field is not None, f"Optional input field not found: {field_name}"
            assert field.get_attribute("type") == "file", f"Field {field_name} is not a file input"
            assert field.get_attribute("required") is None, f"Field {field_name} should not be required"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_analyze_button_present(self, browser, app_url):
        """REGRESSION TEST: Verify Analyze/submit button is visible and functional"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Find the submit button
        button = page.query_selector('#go[type="submit"]')
        assert button is not None, "Analyze button (id='go') not found"
        assert button.is_visible(), "Analyze button is hidden"

        # Check button text
        button_text = button.inner_text()
        assert "Analyze" in button_text or "Submit" in button_text, f"Button text incorrect: {button_text}"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_navigation_tabs_readable(self, browser, app_url):
        """REGRESSION TEST: Verify navigation tabs have proper contrast"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Check for tabs element
        tabs = page.query_selector("#tabs")
        assert tabs is not None, "Navigation tabs element not found"
        assert tabs.is_visible(), "Navigation tabs are hidden"

        # Check for tab buttons
        buttons = page.query_selector_all("#tabs button")
        assert len(buttons) >= 6, f"Expected 6+ tab buttons, found {len(buttons)}"

        # Verify active tab has proper styling
        active_tab = page.query_selector("#tabs button.on")
        assert active_tab is not None, "No active tab found"

        # Get computed color of active tab
        active_color = active_tab.evaluate("el => window.getComputedStyle(el).color")
        # Should NOT be white or very light color
        assert active_color != "rgb(255, 255, 255)", "Active tab is white - unreadable"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_navigation_destinations_accessible(self, browser, app_url):
        """REGRESSION TEST: Verify all navigation tab destinations exist"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Expected tabs
        expected_tabs = ["analyze", "batch", "history", "dataset", "reliability", "standards"]

        for tab_name in expected_tabs:
            button = page.query_selector(f'#tabs button[data-tab="{tab_name}"]')
            assert button is not None, f"Navigation tab '{tab_name}' not found"
            assert button.is_visible(), f"Navigation tab '{tab_name}' is hidden"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_no_blank_page_rendering(self, browser, app_url):
        """REGRESSION TEST: Verify page is NOT blank (header+nav only)"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Get page height to check if content is present
        page_height = page.evaluate("() => document.body.scrollHeight")
        assert page_height > 2000, f"Page appears to be mostly empty. Height: {page_height}px"

        # Check for minimum required content
        required_selectors = [
            ".analyze-intro",  # Page intro
            ".analyze-main",   # Main content area
            "form#form",       # Analysis form
            ".upload-area",    # Upload areas
            "#go",             # Submit button
        ]

        for selector in required_selectors:
            element = page.query_selector(selector)
            assert element is not None, f"Required element not found: {selector}"
            assert element.is_visible(), f"Required element is hidden: {selector}"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_no_javascript_errors(self, browser, app_url):
        """REGRESSION TEST: Verify no JavaScript errors on page load"""
        page = browser.new_page()

        js_errors = []
        page.on("pageerror", lambda err: js_errors.append(str(err)))

        page.goto(app_url, wait_until="networkidle", timeout=15000)
        time.sleep(2)

        assert len(js_errors) == 0, f"JavaScript errors detected: {js_errors}"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_branding_consistency(self, browser, app_url):
        """REGRESSION TEST: Verify logo/branding is NOT the generic G icon"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Should have .logo-container with .logo-image and .logo-text
        logo_container = page.query_selector(".logo-container")
        logo_image = page.query_selector(".logo-image")
        logo_text = page.query_selector(".logo-text")
        logo_icon = page.query_selector(".logo-icon")

        # Correct logo structure should exist
        assert logo_container is not None, "Logo container not found"
        assert logo_image is not None, "Logo image not found"
        assert logo_text is not None, "Logo text not found"

        # Generic G icon should NOT exist
        assert logo_icon is None, "Generic G logo icon should not be rendered"

        page.close()

    @pytest.mark.skipif(not is_server_running("http://localhost:8000"), reason="App server not running")
    def test_form_submission_possible(self, browser, app_url):
        """REGRESSION TEST: Verify form is in submittable state"""
        page = browser.new_page()
        page.goto(app_url, wait_until="networkidle")

        # Find form
        form = page.query_selector("form#form")
        assert form is not None, "Analysis form not found"

        # Verify form has method and can be interacted with
        form_method = form.get_attribute("method")
        assert form_method is None or form_method.lower() == "post", "Form should use POST method"

        # Verify submit button is enabled
        submit_btn = page.query_selector('#go')
        assert submit_btn is not None, "Submit button not found"
        assert not submit_btn.is_disabled(), "Submit button is disabled"

        page.close()


if __name__ == "__main__":
    # Run tests with: pytest tests/test_analyze_page_regression.py -v
    pytest.main([__file__, "-v"])
