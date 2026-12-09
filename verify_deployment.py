"""
GradeForge Visual Verification & Regression Testing Script
Captures screenshots at 7 viewport sizes and runs functional tests
"""
import asyncio
import os
import json
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright

SCREENSHOTS_DIR = Path("./gradeforge_screenshots")
SCREENSHOTS_DIR.mkdir(exist_ok=True)

VIEWPORTS = {
    "mobile_375": (375, 812),
    "mobile_390": (390, 844),
    "mobile_393": (393, 852),
    "mobile_430": (430, 932),
    "tablet_768": (768, 1024),
    "desktop_1440": (1440, 900),
    "desktop_1920": (1920, 1080),
}

GRADEFORGE_URL = "https://gradeforgepsa.fly.dev"

async def capture_screenshots():
    """Capture homepage and analysis page at all viewport sizes"""
    async with async_playwright() as p:
        browser = await p.chromium.launch()

        results = {
            "timestamp": datetime.now().isoformat(),
            "screenshots": {},
            "errors": [],
            "console_logs": {}
        }

        for viewport_name, (width, height) in VIEWPORTS.items():
            context = await browser.new_context(viewport={"width": width, "height": height})
            page = await context.new_page()

            console_logs = []
            page.on("console", lambda msg: console_logs.append({
                "type": msg.type,
                "text": msg.text,
                "location": str(msg.location)
            }))

            # Capture homepage
            try:
                await page.goto(GRADEFORGE_URL, wait_until="networkidle", timeout=10000)
                await page.wait_for_load_state("domcontentloaded")

                screenshot_path = SCREENSHOTS_DIR / f"homepage_{viewport_name}.png"
                await page.screenshot(path=str(screenshot_path), full_page=True)

                results["screenshots"][f"homepage_{viewport_name}"] = str(screenshot_path)
                results["console_logs"][f"homepage_{viewport_name}"] = console_logs
                print(f"[OK] Homepage screenshot: {viewport_name} ({width}x{height})")

            except Exception as e:
                results["errors"].append(f"Homepage {viewport_name}: {str(e)}")
                print(f"[FAIL] Homepage error: {viewport_name} - {e}")

            await context.close()

            # Capture analysis page
            context = await browser.new_context(viewport={"width": width, "height": height})
            page = await context.new_page()

            console_logs = []
            page.on("console", lambda msg: console_logs.append({
                "type": msg.type,
                "text": msg.text,
                "location": str(msg.location)
            }))

            try:
                await page.goto(f"{GRADEFORGE_URL}/app", wait_until="networkidle", timeout=10000)
                await page.wait_for_load_state("domcontentloaded")

                screenshot_path = SCREENSHOTS_DIR / f"analysis_{viewport_name}.png"
                await page.screenshot(path=str(screenshot_path), full_page=True)

                results["screenshots"][f"analysis_{viewport_name}"] = str(screenshot_path)
                results["console_logs"][f"analysis_{viewport_name}"] = console_logs
                print(f"[OK] Analysis screenshot: {viewport_name} ({width}x{height})")

            except Exception as e:
                results["errors"].append(f"Analysis {viewport_name}: {str(e)}")
                print(f"[FAIL] Analysis error: {viewport_name} - {e}")

            await context.close()

        await browser.close()
        return results


async def test_functional_requirements():
    """Test functional requirements for homepage and analysis page"""
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context()
        page = await context.new_page()

        results = {
            "homepage_tests": {},
            "analysis_tests": {},
            "errors": []
        }

        console_errors = []
        page.on("console", lambda msg: console_errors.append({
            "type": msg.type,
            "text": msg.text
        }) if msg.type == "error" else None)

        # Test homepage
        print("\n[TEST] Testing Homepage Functional Requirements...")
        try:
            await page.goto(GRADEFORGE_URL, wait_until="networkidle")

            # Check for horizontal overflow
            overflow = await page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
            results["homepage_tests"]["no_horizontal_overflow"] = not overflow
            print(f"  {'[OK]' if not overflow else '[FAIL]'} No horizontal overflow: {not overflow}")

            # Check "Analyze My Card" button exists and is clickable
            analyze_btn = page.locator('text=Analyze My Card')
            is_visible = await analyze_btn.is_visible()
            results["homepage_tests"]["analyze_button_visible"] = is_visible
            print(f"  {'[OK]' if is_visible else '[FAIL]'} Analyze My Card button visible: {is_visible}")

            # Check "Learn More" button exists
            learn_more = page.locator('text=Learn More')
            learn_more_visible = await learn_more.is_visible()
            results["homepage_tests"]["learn_more_visible"] = learn_more_visible
            print(f"  {'[OK]' if learn_more_visible else '[FAIL]'} Learn More button visible: {learn_more_visible}")

            # Check badge text (more specific selector to avoid multiple matches)
            badge = page.locator('.badge')
            badge_visible = await badge.is_visible() if await badge.count() > 0 else False
            results["homepage_tests"]["ai_powered_badge_visible"] = badge_visible
            print(f"  {'[OK]' if badge_visible else '[FAIL]'} AI-POWERED badge visible: {badge_visible}")

            # Check heading text
            heading = page.locator('text=Analyze your card')
            heading_visible = await heading.is_visible()
            results["homepage_tests"]["heading_visible"] = heading_visible
            print(f"  {'[OK]' if heading_visible else '[FAIL]'} Heading visible: {heading_visible}")

            results["homepage_tests"]["console_errors"] = len(console_errors)
            print(f"  Console errors: {len(console_errors)}")

        except Exception as e:
            error_msg = str(e)[:100]
            results["errors"].append(f"Homepage test: {error_msg}")
            print(f"  [FAIL] Error occurred")

        # Test analysis page
        print("\n[TEST] Testing Analysis Page Functional Requirements...")
        console_errors = []

        try:
            await page.goto(f"{GRADEFORGE_URL}/app", wait_until="networkidle")

            # Check for horizontal overflow
            overflow = await page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth")
            results["analysis_tests"]["no_horizontal_overflow"] = not overflow
            print(f"  {'[OK]' if not overflow else '[FAIL]'} No horizontal overflow: {not overflow}")

            # Count photo upload containers
            upload_areas = page.locator('.upload-area')
            count = await upload_areas.count()
            results["analysis_tests"]["upload_containers_count"] = count
            print(f"  {'[OK]' if count == 23 else '[FAIL]'} Upload containers visible: {count}/23")

            # Verify file inputs exist
            file_inputs = page.locator('input[type="file"]')
            file_count = await file_inputs.count()
            results["analysis_tests"]["file_inputs_count"] = file_count
            print(f"  {'[OK]' if file_count == 23 else '[FAIL]'} File inputs: {file_count}/23")

            # Test clicking on first upload area (should trigger file picker)
            first_upload = page.locator('.upload-area').first
            is_visible = await first_upload.is_visible()
            results["analysis_tests"]["first_upload_visible"] = is_visible
            print(f"  {'[OK]' if is_visible else '[FAIL]'} First upload container visible: {is_visible}")

            # Check for heading
            heading = page.locator('text=Analyze Your Card')
            heading_visible = await heading.is_visible()
            results["analysis_tests"]["heading_visible"] = heading_visible
            print(f"  {'[OK]' if heading_visible else '[FAIL]'} Page heading visible: {heading_visible}")

            # Check for section titles
            front_section = page.locator('text=Front Photos')
            front_visible = await front_section.is_visible()
            results["analysis_tests"]["front_photos_section"] = front_visible
            print(f"  {'[OK]' if front_visible else '[FAIL]'} Front Photos section visible: {front_visible}")

            back_section = page.locator('text=Back Photos')
            back_visible = await back_section.is_visible()
            results["analysis_tests"]["back_photos_section"] = back_visible
            print(f"  {'[OK]' if back_visible else '[FAIL]'} Back Photos section visible: {back_visible}")

            additional_section = page.locator('text=Additional Photos')
            additional_visible = await additional_section.is_visible()
            results["analysis_tests"]["additional_photos_section"] = additional_visible
            print(f"  {'[OK]' if additional_visible else '[FAIL]'} Additional Photos section visible: {additional_visible}")

            # Check for submit button
            submit_btn = page.locator('text=Analyze Card')
            submit_visible = await submit_btn.is_visible()
            results["analysis_tests"]["submit_button_visible"] = submit_visible
            print(f"  {'[OK]' if submit_visible else '[FAIL]'} Submit button visible: {submit_visible}")

            results["analysis_tests"]["console_errors"] = len(console_errors)
            print(f"  Console errors: {len(console_errors)}")

        except Exception as e:
            error_msg = str(e)[:100]
            results["errors"].append(f"Analysis test: {error_msg}")
            print(f"  [FAIL] Error occurred")

        await browser.close()
        return results


async def main():
    print(">> Starting GradeForge Verification Suite...\n")

    # Capture screenshots
    print(">> Capturing screenshots at 7 viewport sizes...")
    screenshot_results = await capture_screenshots()

    # Run functional tests
    functional_results = await test_functional_requirements()

    # Combine results
    all_results = {
        "verification_date": datetime.now().isoformat(),
        "screenshots": screenshot_results,
        "functional_tests": functional_results
    }

    # Save results to JSON
    results_file = SCREENSHOTS_DIR / "verification_results.json"
    with open(results_file, "w") as f:
        json.dump(all_results, f, indent=2)

    print(f"\n[OK] Verification complete!")
    print(f"[*] Screenshots saved to: {SCREENSHOTS_DIR}")
    print(f"[*] Results saved to: {results_file}")

    # Print summary
    print("\n" + "="*60)
    print("VERIFICATION SUMMARY")
    print("="*60)
    print(f"Screenshots captured: {len(screenshot_results['screenshots'])}")
    print(f"Screenshot errors: {len(screenshot_results['errors'])}")

    print("\nFunctional Test Results:")
    homepage_pass = sum(1 for v in functional_results["homepage_tests"].values() if v is True)
    homepage_total = len([v for k, v in functional_results["homepage_tests"].items() if k != "console_errors"])
    print(f"  Homepage: {homepage_pass}/{homepage_total} tests passed")

    analysis_pass = sum(1 for v in functional_results["analysis_tests"].values() if v is True)
    analysis_total = len([v for k, v in functional_results["analysis_tests"].items() if k != "console_errors"])
    print(f"  Analysis: {analysis_pass}/{analysis_total} tests passed")

    print("\n" + "="*60)
    return all_results


if __name__ == "__main__":
    asyncio.run(main())
