# MintGrade Visual Replication — Progress Report

**Status:** IN PROGRESS (Phases 1-3 Complete)
**Date:** 2026-12-07
**Reference:** design-reference/mintgrade/ (all extracted assets)

---

## Completed Phases

### Phase 1: Live Website Inspection ✅ COMPLETE
- Extracted all 5 MintGrade pages via Playwright automation
- Captured computed styles, typography, colors, spacing
- Generated screenshots at 3 viewport sizes (1440px, 768px, 390px)
- Extracted JSON specifications for every component
- **Output:** design-reference/mintgrade/ (10 JSON files + 15 screenshots)

### Phase 2: Design System Implementation ✅ COMPLETE
- Created centralized design-tokens.css from extracted MintGrade specs
- Implemented exact typography:
  - Display: Bricolage Grotesque (800 weight)
  - Body: Figtree (400 weight)
  - Monospace: JetBrains Mono
  - Numeric: Unbounded
- Implemented exact color palette (25+ tokens)
- Implemented exact spacing system (4px base increment)
- Implemented holographic gradient (100deg, #10A37F → #3E8DF5 → #A26BFF → #F062B0)
- Implemented shadow system (soft, subtle)
- **Commit:** 770fb91 (274 insertions, 376 deletions)

### Phase 3: Component Library Update ✅ COMPLETE
- Updated components.css to use new design tokens
- Removed all legacy variable references:
  - ~~--color-border-standard~~ → --color-border
  - ~~--color-panel-bg~~ → --color-panel
  - ~~--color-emerald~~ → --color-primary
  - ~~--gradient-brand~~ → --gradient-holo
- Updated all component styles:
  - Header (66px height, 12px 40px padding)
  - Footer (dark navy, holographic top border)
  - Buttons (dark navy primary, white secondary)
  - Cards (white, 20px radius, subtle shadows)
  - Forms (lavender-gray input backgrounds)
  - Accordions (large white containers)
  - All interactive states
- **Commit:** 8e88210 (137 insertions, 135 deletions)

---

## Remaining Phases

### Phase 4: Homepage HTML Structure ⏳ PENDING
**Task:** Rebuild index.html to match MintGrade section order
- Audit existing structure
- Reorganize sections in MintGrade order
- Apply semantic HTML
- Verify no functionality loss
- **Est. Complexity:** High (96KB file, 500+ lines)

### Phase 5-6: Component Styling & Interactive Elements ⏳ PENDING
- Implement hero section (gradient headline, two CTAs)
- Implement sample card display (holographic border, grade number)
- Implement stat cards (three column, gradient numbers)
- Implement guide pills (wrapping, hover states)
- Implement tool cards (image-led, description, CTA)

### Phase 7: Calculator Pages ⏳ PENDING
- Centering calculator (/tools/card-centering-calculator/)
- Grading cost calculator (/tools/grading-cost-calculator/)
- Match MintGrade layouts exactly

### Phase 8: GradeForge AI Analysis Pages ⏳ PENDING
- Styling for analysis/results pages
- Extend design system to custom GradeForge features
- Preserve all existing functionality

### Phase 9: Original Illustration Assets ⏳ PENDING
- 3D product rendering (card in slab with holographic lighting)
- Grading inspection categories (centering, corners, edges, surface)
- Workflow illustrations
- Educational diagrams
- **Blocker:** Requires image generation capability

### Phase 10-11: Mobile Responsiveness ⏳ PENDING
- Test at 390px (mobile)
- Test at 768px (tablet)
- Test at 1440px (desktop)
- Verify no horizontal overflow
- Verify text wrapping
- Verify button/card dimensions

### Phase 12: Visual Regression Testing ⏳ PENDING
- Side-by-side screenshots (MintGrade vs GradeForge)
- Computed style comparison
- Identify remaining mismatches
- Iterative fixes

### Phase 13: Functional Regression Testing ⏳ PENDING
- Run full test suite
- Verify all API endpoints working
- Verify authentication flows
- Verify image analysis pipeline
- Verify payment/subscription features

---

## Design System Specifications (Extracted)

### Typography
| Role | Font | Size | Weight | Line Height | Letter Spacing |
|------|------|------|--------|-------------|----------------|
| H1 | Bricolage | 65.6px | 800 | 1.02 | -2.296px |
| H2 | Bricolage | 40px | 800 | 1.12 | -1.2px |
| H3 | Bricolage | 22.4px | 700 | 1.12 | -0.448px |
| Body | Figtree | 17px | 400 | 1.65 | normal |
| Label | Figtree | 16px | 700 | 1.5 | normal |
| Mono | JetBrains | 14px | 400 | 1.5 | 0.12em |

### Colors
| Token | Value | Usage |
|-------|-------|-------|
| --color-bg | #F7F8FC | Main background |
| --color-surface | #FFFFFF | Cards, containers |
| --color-heading | #0F1220 | H1-H6 text |
| --color-text | #3E435E | Body text |
| --color-primary | #0B8A6C | Primary accent |
| --color-sky | #3E8DF5 | Secondary accent |
| --color-grape | #A26BFF | Tertiary accent |
| --color-pink | #F062B0 | Holographic accent |

### Spacing
| Level | Value | Usage |
|-------|-------|-------|
| Minimum (space-1) | 4px | Tight spacing |
| Standard (space-4) | 16px | Normal padding |
| Large (space-8) | 32px | Section gaps |
| XL (space-16) | 64px | Major sections |
| XXL (space-20) | 80px | Full-page sections |

### Component Dimensions
| Component | Height | Padding | Border Radius |
|-----------|--------|---------|----------------|
| Button | 45px | 12px 20px | 12px |
| Input | 56px | 13px 16px | 12px |
| Header | 66px | 12px 40px | 0px |
| Card | auto | 20px+ | 20px |

---

## Critical Implementation Notes

1. **Fonts Must Load Correctly**
   - Bricolage Grotesque: Display/headings only
   - Figtree: Body text
   - JetBrains Mono: Technical labels
   - Verify Google Fonts import in design-tokens.css

2. **Gradient Consistency**
   - Primary holographic: `linear-gradient(100deg, #10A37F 0%, #3E8DF5 34%, #A26BFF 66%, #F062B0 100%)`
   - Use consistently for accent borders, buttons, dividers
   - DO NOT substitute alternative gradients

3. **Shadow Precision**
   - Soft shadows for cards (0 1px 2px, 0 14px 36px)
   - DO NOT use harsh shadows
   - Inset shadows for card borders (1px inset)

4. **Whitespace Sacred**
   - MintGrade uses generous padding and margins
   - DO NOT compress sections
   - Minimum section padding: 20px top/bottom

5. **Color Palette Boundaries**
   - 85% of page should be white/lavender-gray (#F7F8FC)
   - Mint/cyan/grape accents for 10% (CTAs, highlights)
   - Navy (#0F1220) for text/footers only

---

## Git Checkpoint Log

| Phase | Commit | Message | Changes |
|-------|--------|---------|---------|
| Prep | — | Checkpoint: Before MintGrade visual replication redesign | — |
| 2 | 770fb91 | Phase 2: Replace design system with MintGrade specifications | +274, -376 |
| 3 | 8e88210 | Phase 3: Update component styles to use MintGrade design tokens | +137, -135 |

---

## Next Immediate Action

**Phase 4 Ready:** Audit and rebuild homepage HTML structure

1. Read index.html
2. Identify section order deviations from MintGrade
3. Reorganize into MintGrade sequence
4. Apply new CSS classes
5. Test visual output

**Blocker:** None currently
**Estimated Complexity:** Medium-High
**Risk Level:** Low (CSS-only, HTML structure preserved)

---

## Success Criteria

- [x] Design tokens extracted and implemented
- [x] Component library updated
- [ ] Homepage visually matches MintGrade
- [ ] Calculator pages match MintGrade
- [ ] Mobile responsive at 390px, 768px
- [ ] All original functionality preserved
- [ ] Visual regression testing complete
- [ ] Functional test suite passing

---

## Resources

- **MintGrade Reference:** https://mintgrade.app/
- **Extracted Specs:** design-reference/mintgrade/ (JSON files)
- **Design System:** design-reference/DESIGN_SYSTEM.md
- **Audit Tool:** mintgrade-ui-audit.py

