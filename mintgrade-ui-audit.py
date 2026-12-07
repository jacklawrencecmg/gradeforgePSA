#!/usr/bin/env python3
"""
MintGrade UI Audit Tool
Extracts exact design specifications from https://mintgrade.app/

Usage: python mintgrade-ui-audit.py
Output: design-reference/mintgrade/
"""

import asyncio
import json
import os
from pathlib import Path
from playwright.async_api import async_playwright

OUTPUT_DIR = Path(__file__).parent / "design-reference" / "mintgrade"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PAGES_TO_AUDIT = [
    {
        "name": "homepage",
        "url": "https://mintgrade.app/",
        "description": "Main landing page"
    },
    {
        "name": "centering-calculator",
        "url": "https://mintgrade.app/tools/card-centering-calculator/",
        "description": "Card Centering Calculator tool"
    },
    {
        "name": "grading-cost-calculator",
        "url": "https://mintgrade.app/tools/grading-cost-calculator/",
        "description": "Grading Cost Calculator tool"
    },
    {
        "name": "blog",
        "url": "https://mintgrade.app/blog/",
        "description": "Blog page"
    },
    {
        "name": "about",
        "url": "https://mintgrade.app/about/",
        "description": "About page"
    }
]


async def extract_design_tokens(page):
    """Extract design tokens from a page"""
    return await page.evaluate("""() => {
        const tokens = {
            cssVariables: {},
            rootStyles: {},
            typography: {
                headings: {},
                body: {},
                labels: {}
            },
            colors: {
                background: null,
                surface: null,
                text: null,
                borders: null,
                buttons: {},
                accents: {}
            },
            spacing: {
                headerHeight: null,
                containerPadding: null,
                sectionGap: null,
                cardPadding: null
            },
            gradients: []
        };

        // Extract CSS variables from :root
        const rootStyles = window.getComputedStyle(document.documentElement);
        for (let i = 0; i < rootStyles.length; i++) {
            const prop = rootStyles[i];
            if (prop.startsWith('--')) {
                tokens.cssVariables[prop] = rootStyles.getPropertyValue(prop).trim();
            }
        }

        // Extract computed styles from document element
        tokens.rootStyles = {
            backgroundColor: rootStyles.backgroundColor,
            color: rootStyles.color,
            fontFamily: rootStyles.fontFamily,
            fontSize: rootStyles.fontSize
        };

        // Extract header styles
        const header = document.querySelector('header, nav, [role="banner"]');
        if (header) {
            const styles = window.getComputedStyle(header);
            tokens.spacing.headerHeight = styles.height;
            tokens.colors.background = styles.backgroundColor;
        }

        // Extract h1 styles
        const h1 = document.querySelector('h1');
        if (h1) {
            const styles = window.getComputedStyle(h1);
            tokens.typography.headings.h1 = {
                fontSize: styles.fontSize,
                fontFamily: styles.fontFamily,
                fontWeight: styles.fontWeight,
                lineHeight: styles.lineHeight,
                letterSpacing: styles.letterSpacing,
                color: styles.color
            };
        }

        // Extract h2 styles
        const h2 = document.querySelector('h2');
        if (h2) {
            const styles = window.getComputedStyle(h2);
            tokens.typography.headings.h2 = {
                fontSize: styles.fontSize,
                fontFamily: styles.fontFamily,
                fontWeight: styles.fontWeight,
                lineHeight: styles.lineHeight,
                letterSpacing: styles.letterSpacing,
                color: styles.color
            };
        }

        // Extract h3 styles
        const h3 = document.querySelector('h3');
        if (h3) {
            const styles = window.getComputedStyle(h3);
            tokens.typography.headings.h3 = {
                fontSize: styles.fontSize,
                fontFamily: styles.fontFamily,
                fontWeight: styles.fontWeight,
                lineHeight: styles.lineHeight,
                letterSpacing: styles.letterSpacing,
                color: styles.color
            };
        }

        // Extract body text styles
        const bodyText = document.querySelector('p, body');
        if (bodyText) {
            const styles = window.getComputedStyle(bodyText);
            tokens.typography.body = {
                fontSize: styles.fontSize,
                fontFamily: styles.fontFamily,
                fontWeight: styles.fontWeight,
                lineHeight: styles.lineHeight,
                letterSpacing: styles.letterSpacing,
                color: styles.color
            };
        }

        // Extract button styles
        const primaryButton = document.querySelector('button, [role="button"], .btn-primary, [class*="primary"]');
        if (primaryButton) {
            const styles = window.getComputedStyle(primaryButton);
            tokens.colors.buttons.primary = {
                backgroundColor: styles.backgroundColor,
                color: styles.color,
                fontSize: styles.fontSize,
                padding: styles.padding,
                borderRadius: styles.borderRadius,
                border: styles.border,
                fontWeight: styles.fontWeight,
                boxShadow: styles.boxShadow
            };
        }

        // Extract secondary button styles
        const secondaryButton = document.querySelector('.btn-secondary, [class*="secondary"]');
        if (secondaryButton) {
            const styles = window.getComputedStyle(secondaryButton);
            tokens.colors.buttons.secondary = {
                backgroundColor: styles.backgroundColor,
                color: styles.color,
                fontSize: styles.fontSize,
                padding: styles.padding,
                borderRadius: styles.borderRadius,
                border: styles.border,
                fontWeight: styles.fontWeight
            };
        }

        // Extract background colors
        const body = document.querySelector('body');
        if (body) {
            tokens.colors.background = window.getComputedStyle(body).backgroundColor;
        }

        // Extract all gradient definitions from stylesheets
        for (const sheet of document.styleSheets) {
            try {
                for (const rule of sheet.cssRules || []) {
                    if (rule.style && rule.style.backgroundImage) {
                        const gradient = rule.style.backgroundImage;
                        if (gradient.includes('gradient')) {
                            tokens.gradients.push({
                                selector: rule.selectorText || 'unknown',
                                gradient: gradient
                            });
                        }
                    }
                }
            } catch (e) {
                // Skip CORS-blocked stylesheets
            }
        }

        return tokens;
    }""")


async def extract_element_measurements(page):
    """Extract element-specific measurements"""
    return await page.evaluate("""() => {
        const measurements = {
            header: null,
            hero: null,
            cards: [],
            buttons: [],
            inputs: [],
            containers: [],
            footer: null
        };

        // Header
        const header = document.querySelector('header');
        if (header) {
            const rect = header.getBoundingClientRect();
            const styles = window.getComputedStyle(header);
            measurements.header = {
                height: rect.height,
                width: rect.width,
                padding: styles.padding,
                backgroundColor: styles.backgroundColor,
                borderBottom: styles.borderBottom,
                position: styles.position,
                top: styles.top,
                zIndex: styles.zIndex
            };
        }

        // Hero section
        const hero = document.querySelector('[class*="hero"], section:first-of-type');
        if (hero) {
            const styles = window.getComputedStyle(hero);
            measurements.hero = {
                padding: styles.padding,
                backgroundColor: styles.backgroundColor,
                minHeight: styles.minHeight,
                display: styles.display
            };
        }

        // Cards
        document.querySelectorAll('[class*="card"], [class*="Card"]').forEach((card, idx) => {
            if (idx < 5) {
                const styles = window.getComputedStyle(card);
                measurements.cards.push({
                    borderRadius: styles.borderRadius,
                    boxShadow: styles.boxShadow,
                    backgroundColor: styles.backgroundColor,
                    padding: styles.padding,
                    border: styles.border,
                    borderColor: styles.borderColor
                });
            }
        });

        // Buttons
        document.querySelectorAll('button, [role="button"]').forEach((btn, idx) => {
            if (idx < 5) {
                const styles = window.getComputedStyle(btn);
                measurements.buttons.push({
                    backgroundColor: styles.backgroundColor,
                    color: styles.color,
                    padding: styles.padding,
                    borderRadius: styles.borderRadius,
                    border: styles.border,
                    fontSize: styles.fontSize,
                    fontWeight: styles.fontWeight,
                    height: btn.offsetHeight,
                    width: btn.offsetWidth
                });
            }
        });

        // Input fields
        document.querySelectorAll('input, textarea, [role="textbox"]').forEach((input, idx) => {
            if (idx < 5) {
                const styles = window.getComputedStyle(input);
                measurements.inputs.push({
                    backgroundColor: styles.backgroundColor,
                    borderColor: styles.borderColor,
                    borderRadius: styles.borderRadius,
                    padding: styles.padding,
                    fontSize: styles.fontSize,
                    height: input.offsetHeight
                });
            }
        });

        // Main container
        const mainContainer = document.querySelector('main, [role="main"], .container');
        if (mainContainer) {
            const styles = window.getComputedStyle(mainContainer);
            measurements.containers.push({
                maxWidth: styles.maxWidth,
                padding: styles.padding,
                marginLeft: styles.marginLeft,
                marginRight: styles.marginRight
            });
        }

        // Footer
        const footer = document.querySelector('footer');
        if (footer) {
            const styles = window.getComputedStyle(footer);
            measurements.footer = {
                backgroundColor: styles.backgroundColor,
                color: styles.color,
                padding: styles.padding,
                borderTop: styles.borderTop,
                borderTopColor: styles.borderTopColor
            };
        }

        return measurements;
    }""")


async def audit_page(browser, page_config):
    """Audit a single page"""
    print(f"\n[*] Auditing: {page_config['name']}")
    print(f"   URL: {page_config['url']}")
    print(f"   Description: {page_config['description']}")

    page = await browser.new_page()
    await page.set_viewport_size({"width": 1440, "height": 900})

    try:
        await page.goto(page_config["url"], wait_until="networkidle", timeout=30000)

        # Extract design tokens
        tokens = await extract_design_tokens(page)

        # Extract element measurements
        measurements = await extract_element_measurements(page)

        # Save tokens JSON
        tokens_path = OUTPUT_DIR / f"{page_config['name']}-tokens.json"
        with open(tokens_path, "w") as f:
            json.dump(tokens, f, indent=2)
        print(f"   [+] Tokens saved to: {page_config['name']}-tokens.json")

        # Save measurements JSON
        measurements_path = OUTPUT_DIR / f"{page_config['name']}-measurements.json"
        with open(measurements_path, "w") as f:
            json.dump(measurements, f, indent=2)
        print(f"   [+] Measurements saved to: {page_config['name']}-measurements.json")

        # Take desktop screenshot
        desktop_screen_path = OUTPUT_DIR / f"{page_config['name']}-desktop-1440.png"
        await page.screenshot(path=str(desktop_screen_path), full_page=True)
        print(f"   [+] Desktop screenshot (1440px): {page_config['name']}-desktop-1440.png")

        # Take tablet screenshot
        await page.set_viewport_size({"width": 768, "height": 1024})
        await page.goto(page_config["url"], wait_until="networkidle", timeout=30000)
        tablet_screen_path = OUTPUT_DIR / f"{page_config['name']}-tablet-768.png"
        await page.screenshot(path=str(tablet_screen_path), full_page=True)
        print(f"   [+] Tablet screenshot (768px): {page_config['name']}-tablet-768.png")

        # Take mobile screenshot
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.goto(page_config["url"], wait_until="networkidle", timeout=30000)
        mobile_screen_path = OUTPUT_DIR / f"{page_config['name']}-mobile-390.png"
        await page.screenshot(path=str(mobile_screen_path), full_page=True)
        print(f"   [+] Mobile screenshot (390px): {page_config['name']}-mobile-390.png")

        return True
    except Exception as error:
        print(f"   [-] Error: {str(error)}")
        return False
    finally:
        await page.close()


async def main():
    """Main audit execution"""
    print("\n" + "="*60)
    print("MintGrade UI Audit Tool")
    print("Extracting exact design specifications")
    print("="*60 + "\n")

    async with async_playwright() as p:
        print("[*] Launching Chromium browser...")
        browser = await p.chromium.launch(headless=True)

        success_count = 0
        for page_config in PAGES_TO_AUDIT:
            success = await audit_page(browser, page_config)
            if success:
                success_count += 1

        print(f"\n[+] Audit complete: {success_count}/{len(PAGES_TO_AUDIT)} pages audited")
        print(f"\n[*] Output directory: {OUTPUT_DIR}")
        print("\n[*] Generated files:")
        print("   - {page}-tokens.json (Design tokens and computed styles)")
        print("   - {page}-measurements.json (Element measurements and properties)")
        print("   - {page}-desktop-1440.png (Full-page desktop screenshot)")
        print("   - {page}-tablet-768.png (Full-page tablet screenshot)")
        print("   - {page}-mobile-390.png (Full-page mobile screenshot)")

        print("\n[*] Next steps:")
        print("   1. Review the extracted tokens in design-reference/mintgrade/")
        print("   2. Compare computed styles with current GradeForge styling")
        print("   3. Document any missing values or CSS variables")
        print("   4. Create a centralized design system based on extracted values\n")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
