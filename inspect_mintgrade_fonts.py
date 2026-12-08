#!/usr/bin/env python3
"""
Inspect MintGrade's actual rendered fonts using Playwright
Provides typography audit for GradeForge alignment
"""

try:
    from playwright.sync_api import sync_playwright
    import json

    def inspect_fonts(url, element_selector, description):
        """Inspect computed font properties of an element"""
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=15000)

            try:
                element = page.query_selector(element_selector)
                if element:
                    font_family = element.evaluate("el => window.getComputedStyle(el).fontFamily")
                    font_size = element.evaluate("el => window.getComputedStyle(el).fontSize")
                    font_weight = element.evaluate("el => window.getComputedStyle(el).fontWeight")
                    line_height = element.evaluate("el => window.getComputedStyle(el).lineHeight")
                    letter_spacing = element.evaluate("el => window.getComputedStyle(el).letterSpacing")

                    print(f"\n{description}:")
                    print(f"  Font Family: {font_family}")
                    print(f"  Font Size: {font_size}")
                    print(f"  Font Weight: {font_weight}")
                    print(f"  Line Height: {line_height}")
                    print(f"  Letter Spacing: {letter_spacing}")

                    return {
                        "selector": element_selector,
                        "description": description,
                        "fontFamily": font_family,
                        "fontSize": font_size,
                        "fontWeight": font_weight,
                        "lineHeight": line_height,
                        "letterSpacing": letter_spacing
                    }
            except Exception as e:
                print(f"  Error inspecting {description}: {e}")
            finally:
                browser.close()
        return None

    print("=" * 70)
    print("MINTGRADE.APP TYPOGRAPHY AUDIT")
    print("=" * 70)

    # Inspect various typography elements on MintGrade
    elements_to_inspect = [
        ("https://www.mintgrade.app/", "header", "Header/Logo"),
        ("https://www.mintgrade.app/", "h1", "Main Heading"),
        ("https://www.mintgrade.app/", "h2", "Section Heading"),
        ("https://www.mintgrade.app/", "p", "Body Text"),
        ("https://www.mintgrade.app/", "button", "Button Text"),
        ("https://www.mintgrade.app/", "nav a", "Navigation Links"),
    ]

    results = []
    for url, selector, description in elements_to_inspect:
        result = inspect_fonts(url, selector, description)
        if result:
            results.append(result)

    print("\n" + "=" * 70)
    print("RECOMMENDED GRADEFORGE TYPOGRAPHY MAPPING")
    print("=" * 70)

    # Based on common patterns, provide recommendations
    recommendations = {
        "headings": "Use MintGrade's heading font (likely Bricolage Grotesque or similar)",
        "body": "Use MintGrade's body font (likely Figtree or similar)",
        "technical": "Use MintGrade's monospace font (likely JetBrains Mono or similar)",
        "navigation": "Match navigation styling exactly"
    }

    for role, recommendation in recommendations.items():
        print(f"\n{role.upper()}:")
        print(f"  {recommendation}")

    print("\n" + "=" * 70)

except ImportError:
    print("Playwright not installed. Installing...")
    import subprocess
    subprocess.run(["pip", "install", "playwright"], check=True)
    subprocess.run(["playwright", "install"], check=True)
    print("Playwright installed. Run the script again.")
