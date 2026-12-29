---
name: PR-Lens
description: Architectural redline check-set for autonomous, hunk-verified GitHub PR code reviews.
colors:
  redline: "#b91c22"
  redline-hover: "#99171c"
  redline-tint: "#f8e9ea"
  redline-dark: "#ea666b"
  on-redline: "#ffffff"
  emerald-seal: "#0f6e4b"
  emerald-tint: "#e3f1eb"
  emerald-dark: "#4fc494"
  amber-mark: "#945208"
  amber-tint: "#f7eedf"
  amber-dark: "#e2a54b"
  blueline: "#1d4e82"
  blueline-tint: "#e5edf5"
  blueline-dark: "#73a8e0"
  vellum-canvas: "#eef0ee"
  vellum-surface: "#f7f8f6"
  vellum-elevated: "#ffffff"
  rule-subtle: "#bfc5c9"
  rule-strong: "#232a2f"
  ink-primary: "#14181b"
  ink-secondary: "#30383e"
  ink-muted: "#525d66"
  diazo-canvas: "#111519"
  diazo-surface: "#171c22"
  diazo-elevated: "#1e252d"
  diazo-rule-subtle: "#313b46"
  diazo-rule-strong: "#677685"
  diazo-ink: "#e8ecef"
  diff-add-bg: "#e2f1ea"
  diff-add-text: "#0b4f36"
  diff-del-bg: "#fae6e7"
  diff-del-text: "#8c161b"
typography:
  display:
    fontFamily: "Barlow Condensed, Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "3.375rem"
    fontWeight: 700
    lineHeight: 1.02
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Barlow Condensed, Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "2.125rem"
    fontWeight: 700
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Barlow Condensed, Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Public Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0em"
  code:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "0em"
  stamp:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
    fontSize: "0.625rem"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "0.08em"
rounded:
  none: "0px"
  stamp: "1px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
components:
  button-primary:
    backgroundColor: "{colors.redline}"
    textColor: "{colors.on-redline}"
    rounded: "{rounded.stamp}"
    padding: "12px 24px"
  button-primary-hover:
    backgroundColor: "{colors.redline-hover}"
  button-ghost:
    backgroundColor: "{colors.vellum-surface}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.none}"
    padding: "8px 16px"
  input-url:
    backgroundColor: "{colors.vellum-elevated}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.stamp}"
    padding: "12px 14px"
  stamp-security:
    backgroundColor: "{colors.redline-tint}"
    textColor: "{colors.redline}"
    rounded: "{rounded.stamp}"
    padding: "2px 8px"
  stamp-review:
    backgroundColor: "{colors.emerald-tint}"
    textColor: "{colors.emerald-seal}"
    rounded: "{rounded.stamp}"
    padding: "2px 8px"
  sheet-card:
    backgroundColor: "{colors.vellum-surface}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.none}"
    padding: "20px"
---

# Design System: PR-Lens

## Overview

**Creative North Star: "Blueprint Check-Set"**

PR-Lens treats autonomous code review as an architectural redline check-set rather than a chat feed or glowing dark-mode AI utility. Every finding behaves like a falsifiable, line-numbered drafting mark-up pinned directly beneath the diff hunk it corrects. Cool drafting vellum (`#eef0ee`, `#f7f8f6`, `#ffffff`) anchors the default light experience for daylight reading and portfolio evaluation, while a switchable deep diazo night table (`#111519`, `#171c22`, `#1e252d`) supports extended late-night diff inspection without shifting geometry or contrast discipline.

The system explicitly rejects near-black neon AI dashboards, blurred glass cards, optical-grid sky-cyan reticles, SVG radial score rings, and decorative kickers above headings. Structure comes from crisp single-pixel graphite rules, square corner `+` registration marks, rectangular printed severity stamps, and disciplined typographic contrast between condensed display headlines, neutral sans-serif prose, and strict tabular monospace code coordinates.

**Key Characteristics:**
- Cool architectural drafting vellum light default paired with deep diazo slate dark mode.
- Flat single-pixel structural rules and zero drop shadows across cards, inputs, headers, and stamps.
- Carmine redline stamps reserved for critical defects, blocking verdicts, and the primary `Run Review` action.
- Muted emerald seals reserved for approvals, ready-engine status, and verified copyable patches.
- Full-border rectangular finding cards decoupled from horizontal code-table scrolling on narrow viewports.

## Colors

Restrained vellum/diazo neutrals carry 90% of every viewport so carmine redlines, emerald patch seals, amber warnings, and blueline hunk coordinates stay immediately scannable.

### Primary
- **Carmine Redline** (`#b91c22` light / `#ea666b` dark, hover `#99171c` / `#f08084`): Primary `Run Review` button, `REQUEST_CHANGES` verdict stamp, critical findings, redline leader connector, and deleted diff counts.
- **Redline Tint** (`#f8e9ea` light / `#2e181b` dark): Wash fill inside critical finding cards, security stamps, and active `Cancel` state.
- **On-Redline Ink** (`#ffffff` light / `#140809` dark): High-contrast label ink inside solid redline stamps and primary buttons.

### Secondary
- **Emerald Seal** (`#0f6e4b` light / `#4fc494` dark): `Engine ready` status square, `APPROVE` verdict stamp, `REVIEW` sample stamps, completed pipeline ticks, and `Suggested patch` actions.
- **Emerald Tint** (`#e3f1eb` light / `#122921` dark): Subtle header wash on suggested patch blocks and review stamps.

### Tertiary
- **Amber Warning** (`#945208` light / `#e2a54b` dark, tint `#f7eedf` / `#2b2113`): High/medium severity stamps, `COMMENT` verdicts, waking sandbox pulse, and skipped-files icon.
- **Blueline Coordinate** (`#1d4e82` light / `#73a8e0` dark, tint `#e5edf5` / `#182534`): Hunk headers (`@@ -x,y +a,b @@`), active file/finding focus states, keyboard focus outlines, grounding percentages, and `SAMPLE PR` / `LangSmith` links.

### Neutral
- **Drafting Vellum Ground** (`#eef0ee` light / `#111519` dark): Outer viewport backdrop beneath subtle `96px × 96px` drafting margin lines (`rgba(35, 42, 47, 0.06)` light / `rgba(232, 236, 239, 0.06)` dark).
- **Sheet Surface** (`#f7f8f6` light / `#171c22` dark): Title-block headers, side rails, sample check-sheet cells, and diff headers.
- **Elevated Sheet** (`#ffffff` light / `#1e252d` dark): URL input field, diff code tables, patch blocks, risk ledger box, and hovered sample cells.
- **Rule Lines** (`#bfc5c9` subtle, `#232a2f` strong in light; `#313b46` subtle, `#677685` strong in dark): Hairline inner dividers versus structural outer frames.
- **Ink Hierarchy** (`#14181b` primary, `#30383e` secondary, `#525d66` muted in light; `#e8ecef`, `#c0c9d1`, `#8e9ba6` in dark): Tuned for `>=4.5:1` body contrast in both themes.
- **Diff Line Washes** (`#e2f1ea` / `#0b4f36` additions, `#fae6e7` / `#8c161b` deletions in light; `#122b22` / `#8ce0ba`, `#31191d` / `#f5a0a4` in dark).

### Named Rules
**The Two-Seal Accent Rule.** Redline (`#b91c22`) means defect, block, or commit-to-run; Emerald (`#0f6e4b`) means verified, passing, or suggested fix. Never use redline or emerald as decorative trim.

**The Dual-Theme Parity Rule.** Every surface, rule, stamp, diff wash, and `shiki/bundle/web` code theme (`github-light-default` / `github-dark-default`) flips cleanly through `:root` and `html.dark` tokens with zero hardcoded hex utilities in components.

## Typography

**Display / Body / Code Fonts:** `Barlow Condensed` (600, 700) provides monumental, tight architectural title-block headlines; `Public Sans` (400, 500, 600) delivers crisp, neutral UI labels and explanation copy; `JetBrains Mono` (400, 500, 600) is strictly reserved for URLs, diff code, line coordinates, hunk headers, stamp codes, and tabular numeric metrics. All three families are self-hosted via `next/font/google` in `layout.tsx`.

### Hierarchy
- **Display** (`Barlow Condensed`, 700, `54px` desktop / `44px` mobile, `1.02` line-height, `-0.025em` tracking): Launchpad hero thesis (`h1`), capped at two balanced lines on desktop (`max-w-xl`).
- **Headline** (`Barlow Condensed`, 700, `34px` desktop / `30px` mobile, `1.08` line-height): Workbench PR title and Risk Index numeral (`36px`).
- **Title** (`Barlow Condensed`, 700, `24px` sample sheets / `20px` finding cards, `1.2` line-height): Indexed check-sheet titles and inline finding headings.
- **Body** (`Public Sans`, 400–600, `13px`, `1.6` line-height, `65–70ch` max measure): Explanations, executive summary notes, header controls, and inline validation helper text.
- **Code & Coordinates** (`JetBrains Mono`, 400–600, `12px` diffs/URLs, `11px` hunk headers/metadata, `tabular-nums`): Diff lines, old/new line numbers, elapsed timers, token counts, and `+/–` counts.
- **Stamp** (`JetBrains Mono`, 600, `10px`, `0.08em` tracking, uppercase): Printed rectangular tags (`SECURITY`, `REVIEW`, `CRITICAL`, `RISK 87`, `SAMPLE PR`, `EXAMPLE OUTPUT`).

### Named Rules
**The Earned Mono Rule.** Never dress marketing copy or paragraph prose in monospace; reserve `JetBrains Mono` strictly for source code, URLs, coordinates, stamps, and fixed-width tabular numbers.

## Layout

- **Launchpad (`/`):** Centered outer drafting sheet (`max-w-[1360px]`, `px-4 sm:px-6`, `py-5`) with continuous `1px` outer strong border and corner `+` registration marks. Stacks four ruled bands into a single `900px`-tall desktop viewport: (1) architectural title-block header, (2) 12-column split hero (`6/6` at `lg:`) pairing headline, concise descriptor, and `PrInputBar` left with the animated colored ASCII **Diff Scanner** window (`AsciiDiffSheets`) right, (3) ruled `Sample sandbox PRs` band header above the 4-column indexed check-sheet row (`1` col mobile, `2` col `sm:`, `4` col `lg:`), and (4) compact single-row ruled colophon footer.
- **Review Workbench (`/review`):** Full-viewport sticky title-block command bar (`top-0 z-20`), collapsing into two crisp full-width ruled rows below `md:` (`Launchpad | PR-Lens` above `Dark | Re-run | Export | Engine ready ■`). Below sits a 12-column 3-pane cockpit at `lg:`: sticky left rail (`lg:col-span-3 xl:col-span-2`, Sheet Index + Excluded + Dispatch Log), scrolling center diff pane (`lg:col-span-6 xl:col-span-7`), and sticky right sign-off rail (`lg:col-span-3`, Risk Index meter + verdict stamp + summary + finding jump list).
- **Spacing Rhythm:** Tight `4–8px` intra-group gaps, `16–24px` pane padding, `32–48px` hero breath, more vertical space above section headings than below them.

## Elevation & Depth

**Flat Printed Surface Hierarchy (Zero Drop Shadows).** Depth is conveyed purely through stepped surface fills (`canvas` → `surface` → `surface-raised`) and rule weight (`rule-subtle` `#bfc5c9` inside panes, `rule-strong` `#232a2f` around sheet perimeters). No blur glass, no colored glow halos, no hard offset shadows.

**Shadow Vocabulary:** None — `box-shadow: none` across all shipping UI components. Focus uses crisp `2px solid var(--c-blueline)` outlines with `2px` offset (`:focus-visible`).

## Shapes

- **Corner Radius:** Sharp right angles (`0px`) on sheets, header cells, rails, diff containers, risk blocks, and finding cards; micro-bevel (`1px`) strictly on printed inputs, primary buttons, and `.check-stamp` tags.
- **Borders:** Complete 4-sided `1px` borders on every card, finding, stamp, and patch container — never one-sided left accent stripes on rounded boxes.
- **Registration Marks:** `13px × 13px` crisp SVG `+` crosshairs (`RegistrationMark`) anchored at major drafting sheet corner intersections.
- **Browser Surfaces:** Themed `::selection` (22% redline mix), `2px` blueline `:focus-visible` ring, thin `8px` rule-colored scrollbars, and `tabular-nums` throughout.

## Components

- **Title-Block Header (`/` and `/review`):** Continuous horizontal strip subdivided by `1px` vertical rules. Contains `BrandLogo` (square drafting frame SVG with redline + emerald bars), `PR-Lens` condensed wordmark, version/read-only cells (desktop), `ThemeToggle` (`Moon`/`Sun` + `Dark`/`Light`), action buttons (`Re-run`/`Cancel`, `Export`), and `BackendStatusBadge` (`Engine ready` + `10px` square status indicator).
- **PR URL Bar & Primary Button (`PrInputBar`):** Sharp `1px`-radius URL input (`13px` mono, strong rule border, blueline focus border, redline error border) paired horizontally with solid carmine `Run Review` stamp (`12px 24px`, hover darkens to `#99171c`, disabled opacity `0.65`).
- **Animated Colored ASCII Diff Scanner (`AsciiDiffSheets`):** Pure procedural HTML5 `<canvas>` engine (`92×30` cells, zero raster assets) rendered in `devicePixelRatio`-scaled `JetBrains Mono` inside a theme-matched viewport (`#f2f4f2` cool drafting vellum in light mode, `#0b1016` deep diazo obsidian in dark mode, driven via `useTheme()`). Draws a framed `PR-DIFF // SCAN` terminal window with red/amber/emerald indicators, live progress bar, line-number gutter, scrolling context/redline `-`/emerald `+` stylized diff blocks using dense tonal ASCII ramps (deepening ink on light paper, brightening glow on dark), a sweeping horizontal optical scan beam with trailing glow and `[!]`/`[+]` line tags, drifting ambient sparks, and a pointer spotlight loupe; exposes a `Pause`/`Play` toggle, pauses automatically for `prefers-reduced-motion`, hidden tabs, or offscreen scroll, and carries a concise `role="img"` `aria-label`.
- **Sample Check-Sheet Row (`SamplePrPicker`):** 4-column ruled binder strip directly under the `Sample sandbox PRs` band header (`01`–`04` sheet index, estimated duration, `Barlow Condensed` title, repo `#number`, proper-cased language tag such as `Python` / `TSX`, tabular `+add / -del`, and `SECURITY` / `REVIEW` stamp).
- **Diff Sheet (`DiffViewer`):** Contiguous code-line chunks live inside their own `overflow-x-auto` tables with dual right-aligned line numbers and `shiki/bundle/web` syntax tokens; anchored `FindingCard` blocks render as full-width sibling containers outside table overflow so narrow mobile screens never clip text or patch buttons.
- **Finding Card (`FindingCard`):** Full `1px` severity-colored border over subtle severity tint wash, printed stamp badge, category + line coordinate, grounding percentage, `20px` condensed title, `70ch` explanation measure, optional evidence code box, and collapsible `PatchBlock`.
- **Suggested Patch Block (`PatchBlock`):** Strong-bordered elevated box with emerald-tinted header bar, `Copy patch` (neutral) and `GitHub suggestion` (emerald-bordered) buttons, extracted `-` original lines in diff-del wash, and `+` replacement lines in diff-add wash.
- **Dispatch Log (`PipelineStepper`):** Bordered progress ledger showing status indicator + elapsed timer (`0.1s` resolution), sequential `01 Validate` → `06 Patch` checklist, horizontal `4px` progress rule (`.animate-rule-advance` respecting `prefers-reduced-motion`), token count or sheet count, and optional `LangSmith ↗` link.
- **Sign-Off Rail (`WorkbenchRightRail`):** Elevated Risk Index ledger featuring `36px` condensed score (`95/100`), flat 10-cell drafting bar meter (zero radial SVG rings), full-width verdict stamp, `Copy review Markdown` button, summary note with blockers, and clickable finding jump list.

## Do's and Don'ts

### Do:
- **Do** use cool drafting vellum (`#eef0ee` / `#f7f8f6` / `#ffffff`) as the default theme and preserve full parity with deep diazo dark (`#111519` / `#171c22` / `#1e252d`).
- **Do** decouple anchored `FindingCard` components from horizontally scrollable diff code `<table>` elements so `390px` mobile viewports stay completely unclipped.
- **Do** frame severity callouts and stamps with full 4-sided `1px` borders and tinted fills (`#f8e9ea`, `#f7eedf`, `#e5edf5`, `#e3f1eb`).
- **Do** keep `Barlow Condensed` for display headings/scores, `Public Sans` for UI prose, and `JetBrains Mono` strictly for code, coordinates, URLs, stamps, and `tabular-nums` data.
- **Do** format language badges with accurate casing (`TSX`, `JSX`, `TypeScript`, `JavaScript`, `Python`).
- **Do** apply `whitespace-nowrap` to all header controls (`ThemeToggle`, `Export`, `Re-run`, `Cancel`, `BackendStatusBadge`).

### Don't:
- **Don't** place kickers or eyebrows above headings (`<h1>`, `<h2>`, or panel titles).
- **Don't** draw one-sided left border bars on rounded boxes, drop-shadow halos, blurred glass cards, or SVG radial progress rings.
- **Don't** reintroduce Google Stitch's optical-grid sky-cyan theme, Inter-as-display, or glowing near-black neon accents.
- **Don't** use `box-shadow` elevation; rely strictly on stepped vellum/diazo fills and `1px` graphite rule weights.
- **Don't** wrap `FindingCard` or `PatchBlock` buttons inside wide `whitespace-pre` table cells.
- **Don't** invent fictional customer claims, metrics, or GitHub write controls inside the read-only sandbox.
