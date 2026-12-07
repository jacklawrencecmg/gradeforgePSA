#!/usr/bin/env node

/**
 * MintGrade UI Audit Tool
 * Extracts exact design specifications from https://mintgrade.app/
 *
 * Usage: node mintgrade-ui-audit.mjs
 * Output: design-reference/mintgrade/
 */

import { chromium } from 'playwright';
import * as fs from 'fs';
import * as path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUTPUT_DIR = path.join(__dirname, 'design-reference', 'mintgrade');

// Ensure output directory exists
if (!fs.existsSync(OUTPUT_DIR)) {
  fs.mkdirSync(OUTPUT_DIR, { recursive: true });
}

const PAGES_TO_AUDIT = [
  {
    name: 'homepage',
    url: 'https://mintgrade.app/',
    description: 'Main landing page'
  },
  {
    name: 'centering-calculator',
    url: 'https://mintgrade.app/tools/card-centering-calculator/',
    description: 'Card Centering Calculator tool'
  },
  {
    name: 'grading-cost-calculator',
    url: 'https://mintgrade.app/tools/grading-cost-calculator/',
    description: 'Grading Cost Calculator tool'
  },
  {
    name: 'blog',
    url: 'https://mintgrade.app/blog/',
    description: 'Blog page'
  },
  {
    name: 'about',
    url: 'https://mintgrade.app/about/',
    description: 'About page'
  }
];

/**
 * Extract computed styles from an element
 */
function getComputedStyles(element) {
  const styles = window.getComputedStyle(element);
  return {
    color: styles.color,
    backgroundColor: styles.backgroundColor,
    fontSize: styles.fontSize,
    fontFamily: styles.fontFamily,
    fontWeight: styles.fontWeight,
    lineHeight: styles.lineHeight,
    letterSpacing: styles.letterSpacing,
    padding: styles.padding,
    paddingTop: styles.paddingTop,
    paddingRight: styles.paddingRight,
    paddingBottom: styles.paddingBottom,
    paddingLeft: styles.paddingLeft,
    margin: styles.margin,
    marginTop: styles.marginTop,
    marginRight: styles.marginRight,
    marginBottom: styles.marginBottom,
    marginLeft: styles.marginLeft,
    borderRadius: styles.borderRadius,
    border: styles.border,
    borderColor: styles.borderColor,
    borderWidth: styles.borderWidth,
    boxShadow: styles.boxShadow,
    opacity: styles.opacity,
    textAlign: styles.textAlign,
    display: styles.display,
    flexDirection: styles.flexDirection,
    gap: styles.gap,
    width: styles.width,
    height: styles.height,
    maxWidth: styles.maxWidth,
    minHeight: styles.minHeight,
    backdropFilter: styles.backdropFilter,
    textTransform: styles.textTransform,
    textDecoration: styles.textDecoration
  };
}

/**
 * Extract design tokens from a page
 */
async function extractDesignTokens(page) {
  return await page.evaluate(() => {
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
      tokens.typography.headings.headerHeight = styles.height;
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
  });
}

/**
 * Extract element-specific measurements
 */
async function extractElementMeasurements(page) {
  return await page.evaluate(() => {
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
      if (idx < 5) { // Limit to 5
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
      if (idx < 5) { // Limit to 5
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
      if (idx < 5) { // Limit to 5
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
  });
}

/**
 * Audit a single page
 */
async function auditPage(browser, pageConfig) {
  console.log(`\n📄 Auditing: ${pageConfig.name}`);
  console.log(`   URL: ${pageConfig.url}`);
  console.log(`   Description: ${pageConfig.description}`);

  const page = await browser.newPage();
  page.setViewportSize({ width: 1440, height: 900 });

  try {
    await page.goto(pageConfig.url, { waitUntil: 'networkidle' });

    // Extract design tokens
    const tokens = await extractDesignTokens(page);

    // Extract element measurements
    const measurements = await extractElementMeasurements(page);

    // Save tokens JSON
    const tokensPath = path.join(OUTPUT_DIR, `${pageConfig.name}-tokens.json`);
    fs.writeFileSync(tokensPath, JSON.stringify(tokens, null, 2));
    console.log(`   ✓ Tokens saved to: ${pageConfig.name}-tokens.json`);

    // Save measurements JSON
    const measurementsPath = path.join(OUTPUT_DIR, `${pageConfig.name}-measurements.json`);
    fs.writeFileSync(measurementsPath, JSON.stringify(measurements, null, 2));
    console.log(`   ✓ Measurements saved to: ${pageConfig.name}-measurements.json`);

    // Take desktop screenshot
    const desktopScreenPath = path.join(OUTPUT_DIR, `${pageConfig.name}-desktop-1440.png`);
    await page.screenshot({ path: desktopScreenPath, fullPage: true });
    console.log(`   ✓ Desktop screenshot (1440px): ${pageConfig.name}-desktop-1440.png`);

    // Take tablet screenshot
    page.setViewportSize({ width: 768, height: 1024 });
    await page.goto(pageConfig.url, { waitUntil: 'networkidle' });
    const tabletScreenPath = path.join(OUTPUT_DIR, `${pageConfig.name}-tablet-768.png`);
    await page.screenshot({ path: tabletScreenPath, fullPage: true });
    console.log(`   ✓ Tablet screenshot (768px): ${pageConfig.name}-tablet-768.png`);

    // Take mobile screenshot
    page.setViewportSize({ width: 390, height: 844 });
    await page.goto(pageConfig.url, { waitUntil: 'networkidle' });
    const mobileScreenPath = path.join(OUTPUT_DIR, `${pageConfig.name}-mobile-390.png`);
    await page.screenshot({ path: mobileScreenPath, fullPage: true });
    console.log(`   ✓ Mobile screenshot (390px): ${pageConfig.name}-mobile-390.png`);

    return true;
  } catch (error) {
    console.error(`   ✗ Error: ${error.message}`);
    return false;
  } finally {
    await page.close();
  }
}

/**
 * Main audit execution
 */
async function main() {
  console.log('\n╔════════════════════════════════════════════════════════════╗');
  console.log('║          MintGrade UI Audit Tool                           ║');
  console.log('║   Extracting exact design specifications                   ║');
  console.log('╚════════════════════════════════════════════════════════════╝\n');

  let browser;
  try {
    console.log('🚀 Launching Chromium browser...');
    browser = await chromium.launch({ headless: true });

    let successCount = 0;
    for (const pageConfig of PAGES_TO_AUDIT) {
      const success = await auditPage(browser, pageConfig);
      if (success) successCount++;
    }

    console.log(`\n✅ Audit complete: ${successCount}/${PAGES_TO_AUDIT.length} pages audited`);
    console.log(`\n📁 Output directory: ${OUTPUT_DIR}`);
    console.log('\n📋 Generated files:');
    console.log('   - {page}-tokens.json (Design tokens and computed styles)');
    console.log('   - {page}-measurements.json (Element measurements and properties)');
    console.log('   - {page}-desktop-1440.png (Full-page desktop screenshot)');
    console.log('   - {page}-tablet-768.png (Full-page tablet screenshot)');
    console.log('   - {page}-mobile-390.png (Full-page mobile screenshot)');

    console.log('\n📖 Next steps:');
    console.log('   1. Review the extracted tokens in design-reference/mintgrade/');
    console.log('   2. Compare computed styles with current GradeForge styling');
    console.log('   3. Document any missing values or CSS variables');
    console.log('   4. Create a centralized design system based on extracted values\n');

  } catch (error) {
    console.error('❌ Fatal error:', error.message);
    process.exit(1);
  } finally {
    if (browser) {
      await browser.close();
    }
  }
}

main();
