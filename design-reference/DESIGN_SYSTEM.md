# GradeForge MintGrade Visual Replication — Design System

**Extracted from:** Live MintGrade.app inspection (2026-12-07)
**Reference:** design-reference/mintgrade/ (screenshots + JSON specifications)

---

## 1. Typography System

### Font Stack

**Display/Headings:**
```css
font-family: 'Bricolage Grotesque', 'Bricolage Fallback', 'Figtree', system-ui, -apple-system, 'Segoe UI', sans-serif;
```

**Body Text:**
```css
font-family: 'Figtree', 'Figtree Fallback', system-ui, -apple-system, 'Segoe UI', sans-serif;
```

**Monospace (Technical Labels):**
```css
font-family: 'JetBrains Mono', ui-monospace, 'SF Mono', Menlo, monospace;
```

**Numeric:**
```css
font-family: 'Unbounded', 'Bricolage Grotesque', system-ui, sans-serif;
```

### Heading Styles

**H1 (Page Title / Hero)**
- Font Size: 65.6px
- Font Weight: 800
- Line Height: 1.02 (66.9px)
- Letter Spacing: -2.296px
- Color: rgb(14, 19, 33) / #0E1321

**H2 (Section Heading)**
- Font Size: 40px
- Font Weight: 800
- Line Height: 1.12 (44.8px)
- Letter Spacing: -1.2px
- Color: rgb(14, 19, 33) / #0E1321

**H3 (Subsection Heading)**
- Font Size: 22.4px
- Font Weight: 700
- Line Height: 1.12 (25.088px)
- Letter Spacing: -0.448px
- Color: rgb(14, 19, 33) / #0E1321

### Body Text

**Paragraph**
- Font Size: 17px
- Font Weight: 400
- Line Height: 1.65 (28.05px)
- Letter Spacing: normal
- Color: rgb(14, 19, 33) / #0E1321

---

## 2. Color Palette

### Primary Colors

| Token | Value | RGB | Usage |
|-------|-------|-----|-------|
| `--ink` | #0E1321 | rgb(14, 19, 33) | Primary text, dark backgrounds |
| `--bg` | #F7F8FC | rgb(247, 248, 252) | Main background |
| `--panel` | #FFFFFF | rgb(255, 255, 255) | Cards, containers |
| `--mint` | #18C29C | rgb(24, 194, 156) | Primary accent, CTA |
| `--mint-deep` | #0B8A6C | rgb(11, 138, 108) | Hover states |
| `--mint-soft` | #DDF6EF | rgb(221, 246, 239) | Background highlight |

### Secondary Colors

| Token | Value | RGB | Usage |
|-------|-------|-----|-------|
| `--sky` | #3E8DF5 | rgb(62, 141, 245) | Secondary accent |
| `--sky-soft` | #E4EEFF | rgb(228, 238, 255) | Background |
| `--grape` | #A26BFF | rgb(162, 107, 255) | Tertiary accent |
| `--grape-soft` | #F1E9FF | rgb(241, 233, 255) | Background |
| `--sun` | #FFC93C | rgb(255, 201, 60) | Warning/Gold |
| `--sun-soft` | #FFF4D6 | rgb(255, 244, 214) | Background |
| `--coral` | #E4573D | rgb(228, 87, 61) | Error/Danger |
| `--coral-soft` | #FFEAE5 | rgb(255, 234, 229) | Background |

### UI Neutrals

| Token | Value | RGB | Usage |
|-------|-------|-----|-------|
| `--ink-2` | #3D4461 | rgb(61, 68, 97) | Secondary text |
| `--muted` | #676E8C | rgb(103, 110, 140) | Muted text |
| `--line` | #E3E6EF | rgb(227, 230, 239) | Light borders |
| `--line-2` | #D3D8E5 | rgb(211, 216, 229) | Medium borders |
| `--bg-2` | #EEF1F8 | rgb(238, 241, 248) | Secondary background |

### Gradients

**Holographic Primary Gradient:**
```css
background: linear-gradient(100deg, #10A37F 0%, #3E8DF5 34%, #A26BFF 66%, #F062B0 100%);
```
Transition: Green → Cyan → Violet → Pink

**Soft Holographic (20% opacity):**
```css
background: linear-gradient(100deg,
  rgba(24, 194, 156, .14),
  rgba(62, 141, 245, .14) 40%,
  rgba(162, 107, 255, .14) 70%,
  rgba(240, 98, 176, .14));
```

**Card Holographic (Pastel):**
```css
background: linear-gradient(135deg,
  rgb(230, 224, 255) 0%,
  rgb(207, 227, 255) 30%,
  rgb(216, 246, 236) 60%,
  rgb(252, 225, 240) 100%);
```

---

## 3. Spacing System

### Border Radius

| Token | Value | Usage |
|-------|-------|-------|
| `--radius` | 20px | Cards, buttons, containers |
| `--radius-sm` | 14px | Smaller components |
| Minimal | 12px | Input fields, secondary buttons |
| Minimal | 7px | Small UI elements |

### Shadows

**Small Shadow (subtle):**
```css
box-shadow: 0 1px 2px rgba(14, 19, 33, .05),
            0 14px 36px -14px rgba(14, 19, 33, .22);
```

**Small Minimal:**
```css
box-shadow: 0 1px 2px rgba(14, 19, 33, .06),
            0 2px 8px -2px rgba(14, 19, 33, .08);
```

**Large Shadow (prominent):**
```css
box-shadow: 0 2px 4px rgba(14, 19, 33, .05),
            0 30px 60px -24px rgba(20, 30, 70, .35);
```

**Inset Border (card):**
```css
box-shadow: rgba(14, 19, 33, 0.08) 0px 0px 0px 1px inset;
```

### Padding & Gaps

**Container (Max Width):**
```css
max-width: 1180px;
padding: 0 40px;
```

**Header:**
```css
height: 66px;
padding: 12px 40px;
```

**Input Fields:**
```css
padding: 13px 16px;
height: 56px;
```

**Buttons:**
```css
padding: 12px 20px;
height: 45px;
border-radius: 12px;

/* Large variant */
height: 56px;
```

---

## 4. Component Specifications

### Buttons

**Primary Button**
- Background: #0E1321 (ink)
- Text: #FFFFFF
- Padding: 12px 20px
- Height: 45px
- Border Radius: 12px
- Border: 1px solid #0E1321
- Font Weight: 700
- Font Size: 16px
- Box Shadow: Subtle shadow

**Secondary Button (White)**
- Background: #FFFFFF
- Text: #0E1321 (ink)
- Padding: 12px 20px
- Height: 45px
- Border Radius: 12px
- Border: 1px solid #D3D8E5 (line-2)
- Font Weight: 700
- Font Size: 16px

**Gradient Border Button**
- Background: #FFFFFF
- Text: #0E1321
- Border: Holographic gradient
- Padding: 12px 20px
- Height: 45px
- Border Radius: 12px
- Font Weight: 700
- Font Size: 16px

### Input Fields

- Background: #F7F8FC (bg)
- Border Color: #D3D8E5 (line-2)
- Border Radius: 12px
- Padding: 13px 16px
- Height: 56px
- Font Size: 17px
- Focus: Subtle shadow enhancement

### Cards

**Default Card**
- Background: #FFFFFF (panel)
- Border Radius: 20px
- Border: 1px solid #E3E6EF (line)
- Padding: Varies (typically 20-40px)
- Box Shadow: Subtle shadow
- Background Color: rgba(255, 255, 255, 0.85-0.95)

### Header

- Height: 66px
- Background: rgba(247, 248, 252, 0.86) (semi-transparent bg with blur)
- Border Bottom: 1px solid #E3E6EF (line)
- Position: Sticky
- Z-Index: 20
- Padding: 12px 40px
- Backdrop Filter: Supported (glassmorphism effect)

### Footer

- Background: #0E1321 (ink)
- Text Color: #D9DDEB (muted light)
- Border Top: 1px solid holographic gradient
- Padding: 60px 40px 40px
- Text Links: #DADDEA

---

## 5. Layout Grid

**Max Container Width:** 1180px
**Horizontal Padding:** 40px (each side)
**Usable Width:** 1100px

**Breakpoints:**
- Desktop: 1440px+
- Tablet: 768px
- Mobile: 390px

---

## 6. MintGrade-Specific Visual Traits

1. **Rounded, modern aesthetic** - All corners are generously rounded (20px minimum)
2. **Holographic accents** - Full-spectrum gradient used as highlights and borders
3. **Soft shadows** - Subtle depth without dark/dramatic shadows
4. **High contrast typography** - Bold, dense headings with generous line spacing
5. **Mint as primary** - Consistently used for key CTAs and accents
6. **Lavender-gray background** - Very light, cool-toned off-white (#F7F8FC)
7. **White card system** - Content always on white containers, never colored backgrounds
8. **Monospace technical labels** - Uppercase, spaced-out monospaced text for measurements
9. **Generous whitespace** - Breathing room between sections
10. **Premium materials** - Glass, holographic reflections, depth through shadows

---

## 7. Next Steps for Implementation

1. ✅ Extract design system (COMPLETE)
2. → Audit existing GradeForge styling for conflicts
3. → Create centralized CSS variables matching this spec
4. → Replace all legacy fonts with Bricolage Grotesque + Figtree
5. → Rebuild homepage following MintGrade section order
6. → Restyle all components to match measurements
7. → Implement mobile responsiveness (390px, 768px viewports)
8. → Visual regression testing
9. → Functional testing
10. → Deployment

