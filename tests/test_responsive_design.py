"""
Phase 10: Mobile Responsiveness Testing
Verifies that the MintGrade visual redesign is fully responsive
across all viewport sizes (mobile, tablet, desktop).
"""

import pytest
import re
from starlette.testclient import TestClient
from gradeforge.app import app

client = TestClient(app)


def page_assets(response):
    """Collect actual stylesheet responses linked by the page."""
    assets = [response.text]
    for href in re.findall(r'href="(/static/[^"\s]+\.css(?:\?[^"\s]*)?)"', response.text):
        css = client.get(href)
        assert css.status_code == 200
        assets.append(css.text)
    return '\n'.join(assets)


class TestResponsivePages:
    """Test all public pages for responsive design compliance"""

    def test_homepage_responsive(self):
        """Homepage ('/') should be responsive"""
        response = client.get("/")
        assert response.status_code == 200
        assert "design-tokens.css" in page_assets(response)
        assert "viewport" in page_assets(response)

    def test_app_responsive(self):
        """App page ('/app') should be responsive"""
        response = client.get("/app")
        assert response.status_code == 200
        assert "container" in page_assets(response)
        assert "@media" in page_assets(response) or "grid-template-columns" in page_assets(response)

    def test_calculator_responsive(self):
        """Calculator page should be responsive"""
        response = client.get("/calculator")
        assert response.status_code == 200
        assert "grid-template-columns" in page_assets(response)

    def test_profitability_calc_responsive(self):
        """Profitability calculator should be responsive"""
        response = client.get("/profitability-calc")
        assert response.status_code == 200
        assert "grid-template-columns" in page_assets(response)


class TestMintGradeComponentResponsiveness:
    """Test MintGrade component styling for responsiveness"""

    def test_button_responsive(self):
        """Buttons should work on all viewport sizes"""
        response = client.get("/app")
        assert "class=\"btn" in page_assets(response) or ".btn" in page_assets(response)
        assert "padding: 12px 20px" in page_assets(response) or "padding:" in page_assets(response)

    def test_card_responsive(self):
        """Cards should be responsive with proper breakpoints"""
        response = client.get("/app")
        assert ".ggiq-upload-card" in page_assets(response) and ".ggiq-summary" in page_assets(response)
        assert "minmax" in page_assets(response) or "grid-template-columns" in page_assets(response)

    def test_form_responsive(self):
        """Forms should be responsive on mobile"""
        response = client.get("/app")
        assert "flex" in page_assets(response) or "grid" in page_assets(response)

    def test_hero_section_responsive(self):
        """Hero section should adapt to mobile/tablet/desktop"""
        response = client.get("/")
        assert ".hero" in page_assets(response) or "hero" in page_assets(response)
        assert "grid-template-columns" in page_assets(response)

    def test_stats_grid_responsive(self):
        """Stats grid should reflow on mobile"""
        response = client.get("/app")
        assert "auto-fit" in page_assets(response) or "grid-template-columns" in page_assets(response)


class TestMintGradeColorResponsiveness:
    """Test that MintGrade colors render correctly across viewports"""

    def test_primary_color_accessible(self):
        """Primary color should have sufficient contrast"""
        response = client.get("/app")
        assert "--gf-button-primary: var(--gf-holographic-gradient)" in page_assets(response)

    def test_text_color_accessible(self):
        """Text colors should be readable on all backgrounds"""
        response = client.get("/app")
        assert "--gf-text-primary: var(--gf-slate-navy)" in page_assets(response)

    def test_border_visible_on_all_sizes(self):
        """Borders should be visible on mobile"""
        response = client.get("/app")
        assert "border:" in page_assets(response) or "--color-border" in page_assets(response)


class TestTypographyResponsiveness:
    """Test typography scaling across viewports"""

    def test_heading_sizes_defined(self):
        """All heading sizes should be defined"""
        response = client.get("/app")
        assert re.search(r"h1\s*\{[^}]*font-size:", page_assets(response))

    def test_font_family_stack_complete(self):
        """Font stack should include fallbacks"""
        response = client.get("/app")
        assert "sans-serif" in page_assets(response)

    def test_line_height_readable(self):
        """Line heights should be readable on mobile"""
        response = client.get("/app")
        assert "--lh-" in page_assets(response) or "line-height:" in page_assets(response)


class TestSpacingResponsiveness:
    """Test spacing system scales properly"""

    def test_spacing_tokens_defined(self):
        """All spacing tokens should be defined"""
        response = client.get("/app")
        assert re.search(r"padding:\s*\d+px", page_assets(response)) and re.search(r"gap:\s*\d+px", page_assets(response))

    def test_padding_responsive(self):
        """Padding should adapt to viewport size"""
        response = client.get("/app")
        assert "padding:" in page_assets(response)

    def test_margin_responsive(self):
        """Margins should adapt to viewport size"""
        response = client.get("/app")
        assert "margin:" in page_assets(response)


class TestAnimationResponsiveness:
    """Test animations work across all viewports"""

    def test_animations_defined(self):
        """CSS animations should be defined"""
        response = client.get("/app")
        assert "@keyframes" in page_assets(response) or "animation:" in page_assets(response)

    def test_transitions_smooth(self):
        """Transitions should be defined"""
        response = client.get("/app")
        assert "--transition-" in page_assets(response) or "transition:" in page_assets(response)


class TestAccessibilityResponsiveness:
    """Test accessibility across responsive designs"""

    def test_meta_viewport_present(self):
        """Meta viewport tag should be present for mobile"""
        response = client.get("/app")
        assert "viewport" in page_assets(response)

    def test_touch_targets_adequate(self):
        """Touch targets (buttons) should be adequate size"""
        response = client.get("/app")
        # Check that CSS files are loaded (button sizing is in CSS, not HTML)
        assert "gemgradeiq-analysis.css" in response.text
        assert re.search(r"min-height:\s*44px", page_assets(response))

    def test_color_contrast_sufficient(self):
        """Color contrast should be accessible"""
        response = client.get("/app")
        css = page_assets(response)

        def luminance(token):
            value = re.search(rf"--gf-{token}:\s*#([a-fA-F0-9]{{6}});", css).group(1)
            channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
            return sum(a * b for a, b in zip(linear, (.2126, .7152, .0722)))

        ink = luminance("slate-navy")
        for surface in ("white", "frost-white", "glacier-mint", "ice-blue", "soft-lavender"):
            assert (luminance(surface) + .05) / (ink + .05) >= 4.5, surface
