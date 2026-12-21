---
name: MusicAlive
description: Archival Jacket Workspace — an uncoated-paper, Prussian-blue-accented single-viewport workspace uniting lossless music management, built-in OpenSubsonic streaming, optional acquisition, and iPod Classic / FiiO X5 III USB hardware synchronization. (注：当前演进架构请以 README.md 与 doc/PRODUCT_DESIGN_AND_ROADMAP.md 为准)
colors:
  accent: "#1F4E79"
  accent-hover: "#173D60"
  accent-soft: "#EAF1F8"
  accent-border: "#B5CBE0"
  bg-canvas: "#F3F2EE"
  bg-rail: "#EBE9E2"
  bg-surface: "#FFFFFF"
  bg-subtle: "#F8F7F4"
  bg-hover: "#F1EFE9"
  border-hairline: "#DDDAD1"
  border-strong: "#C9C5B9"
  ink-primary: "#181A1D"
  ink-secondary: "#565C65"
  ink-muted: "#6C727B"
  state-ok: "#1B6E43"
  state-ok-bg: "#E7F4EC"
  state-warn: "#9A5506"
  state-warn-bg: "#FDF3E3"
  state-err: "#B42E24"
  state-err-bg: "#FCECEB"
typography:
  headline:
    fontFamily: "\"Inter\", \"PingFang SC\", \"Microsoft YaHei UI\", \"Segoe UI\", system-ui, -apple-system, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.015em"
  title:
    fontFamily: "\"Inter\", \"PingFang SC\", \"Microsoft YaHei UI\", \"Segoe UI\", system-ui, -apple-system, sans-serif"
    fontSize: "16px"
    fontWeight: 700
    lineHeight: 1.35
    letterSpacing: "0.06em"
  body:
    fontFamily: "\"Inter\", \"PingFang SC\", \"Microsoft YaHei UI\", \"Segoe UI\", system-ui, -apple-system, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "0em"
  ui:
    fontFamily: "\"Inter\", \"PingFang SC\", \"Microsoft YaHei UI\", \"Segoe UI\", system-ui, -apple-system, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.45
    letterSpacing: "0em"
  label:
    fontFamily: "\"Inter\", \"PingFang SC\", \"Microsoft YaHei UI\", \"Segoe UI\", system-ui, -apple-system, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.35
    letterSpacing: "0.06em"
  mono:
    fontFamily: "\"JetBrains Mono\", \"Cascadia Mono\", Consolas, ui-monospace, monospace"
    fontSize: "11px"
    fontWeight: 400
    lineHeight: 1.4
    letterSpacing: "0em"
    fontFeature: "\"tnum\""
rounded:
  sm: "4px"
  md: "6px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  2xl: "24px"
  topbar-h: "60px"
  player-h: "78px"
  rail-w: "232px"
  dock-w: "344px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.bg-surface}"
    typography: "{typography.ui}"
    rounded: "{rounded.md}"
    padding: "0 13px"
    height: "34px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
    textColor: "{colors.bg-surface}"
  button-secondary:
    backgroundColor: "{colors.bg-surface}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.ui}"
    rounded: "{rounded.md}"
    padding: "0 13px"
    height: "34px"
  button-secondary-hover:
    backgroundColor: "{colors.bg-hover}"
    textColor: "{colors.ink-primary}"
  button-danger:
    backgroundColor: "{colors.state-err-bg}"
    textColor: "{colors.state-err}"
    typography: "{typography.ui}"
    rounded: "{rounded.md}"
    padding: "0 10px"
    height: "28px"
  input-command:
    backgroundColor: "{colors.bg-subtle}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.ui}"
    rounded: "{rounded.md}"
    padding: "0 12px 0 34px"
    height: "36px"
  capsule-device:
    backgroundColor: "{colors.bg-canvas}"
    textColor: "{colors.ink-secondary}"
    rounded: "{rounded.pill}"
    padding: "0 12px"
    height: "34px"
  capsule-device-ready:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent}"
    rounded: "{rounded.pill}"
    padding: "0 12px"
    height: "34px"
  capsule-device-warn:
    backgroundColor: "{colors.state-warn-bg}"
    textColor: "{colors.state-warn}"
    rounded: "{rounded.pill}"
    padding: "0 12px"
    height: "34px"
  mobile-device-btn:
    backgroundColor: "{colors.bg-canvas}"
    textColor: "{colors.ink-secondary}"
    rounded: "{rounded.pill}"
    padding: "0 9px"
    height: "34px"
  nav-item:
    backgroundColor: "transparent"
    textColor: "{colors.ink-primary}"
    typography: "{typography.ui}"
    rounded: "{rounded.md}"
    padding: "8px 10px"
  nav-item-active:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.bg-surface}"
    typography: "{typography.ui}"
    rounded: "{rounded.md}"
    padding: "8px 10px"
  sheet-surface:
    backgroundColor: "{colors.bg-surface}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.md}"
  album-card:
    backgroundColor: "{colors.bg-surface}"
    textColor: "{colors.ink-primary}"
    rounded: "{rounded.md}"
    padding: "9px"
  spec-badge:
    backgroundColor: "{colors.bg-canvas}"
    textColor: "{colors.ink-primary}"
    typography: "{typography.mono}"
    rounded: "{rounded.sm}"
    padding: "2px 6px"
  spec-badge-hires:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent}"
    typography: "{typography.mono}"
    rounded: "{rounded.sm}"
    padding: "2px 6px"
  play-circle:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.bg-surface}"
    rounded: "{rounded.pill}"
    size: "36px"
---

# Design System: MusicAlive

## Overview

**Creative North Star: "Archival Jacket Workspace"**

MusicAlive treats a home lossless music archive like a physical ECM and Blue Note catalog desk rather than a neon dark-mode streaming feed. Uncoated alabaster paper, warm linen rails, and crisp white index sheets hold dense track metadata, album jackets, download queues, and live USB hardware diagnostics in calm, high-contrast order. Every visual decision serves long-session listening and reliable operation: you can search a QQ or Netease playlist URL, inspect bit-depths and `.lrc` availability, and verify an iPod Classic `Hash58` diff without ever switching tabs or interrupting audio playback.

The system refuses both dark generic streaming clones and fragmented multi-tab NAS utility dashboards. Hierarchy comes from subtle paper-tone stepping, crisp 1px archival hairline rules, and a single Prussian catalog blue reserved strictly for active state, primary actions, live hardware readiness, and playback progress. Where hardware state matters—such as an unmounted iPod Code 10 error, available SSD gigabytes, or a 24-bit Hi-Res FLAC badge—the interface surfaces plain, honest telemetry in tabular monospace rather than optimistic decoration.

**Key Characteristics:**
- Daylight archival paper surfaces (`#F3F2EE` ground, `#EBE9E2` linen rail, `#FFFFFF` working sheets) parted by 1px hairline seams.
- Single-voice Prussian catalog blue (`#1F4E79`) reserved exclusively for active navigation, primary CTAs, pulsing ready hardware links, and playback transport.
- Full-viewport `100vh` four-zone operating shell with sticky-header scrollable sheets and a pre-cued bottom lossless deck keeping audio playback uninterrupted across every view.
- Self-hosted variable `Inter` and `JetBrains Mono` (`woff2`) paired with native CJK sans fallbacks and strict tabular monospace for sample rates, bitrates, timings, byte counts, paths, and USB GUIDs.
- Honest hardware feedback with dedicated green, amber, and crimson semantic washes for live service and device telemetry.

## Colors

A daylight print-inspired neutral stack—warm uncoated paper grounds paired with cool graphite inks—governed by a single Prussian blue accent and a crisp three-tone hardware status triad.

### Primary
- **Prussian Catalog Blue** (`#1F4E79`, `--accent`): Primary actions, active navigation item fill, active dock tab underline, playing track title, active lyric line, ready hardware capsule border/text/pulsing dot, playback play circle, progress fill, native range `accent-color`, text caret, and keyboard focus rings.
- **Deep Prussian** (`#173D60`, `--accent-hover`): Hover state for primary buttons and the circular transport play/pause button.
- **Ice Wash** (`#EAF1F8`, `--accent-soft`): Soft tonal highlight for the currently playing table row, active lyric line, ready USB hardware capsule, Hi-Res audio spec badge, active playlist row, brief dock-focus acknowledgment flash (`.dock-flash`), and browser `::selection` highlight.
- **Catalog Blue Hairline** (`#B5CBE0`, `--accent-border`): Dedicated 1px border framing Hi-Res (`>16-bit` or `>48kHz`) audio specification badges.

### Neutral
- **Alabaster Ground** (`#F3F2EE`, `--bg-canvas`): Main workspace backdrop behind sheets and jacket strips; also fills standard spec badges, disconnected hardware capsules, and the compact mobile hardware pill.
- **Warm Linen** (`#EBE9E2`, `--bg-rail`): Left directory navigation rail surface, providing a quiet tonal step between the topbar and central canvas.
- **Archival Sheet White** (`#FFFFFF`, `--bg-surface`): Working data sheets, top command bar, right context dock, persistent bottom player bar, album jacket cards, secondary buttons, and form inputs.
- **Unbleached Paper** (`#F8F7F4`, `--bg-subtle`): Sticky table headers, dock tab bar, resting command search input, info blocks, code blocks, and subtle table row hover background.
- **Stone Hover** (`#F1EFE9`, `--bg-hover`): Resting hover tint for secondary buttons, icon buttons, and neutral hardware capsules.
- **Hairline Rule** (`#DDDAD1`, `--border-hairline`): Primary 1px structural divider for shell panes, sheets, album cards, info blocks, spec badges, cover frames, and progress track background.
- **Strong Rule** (`#C9C5B9`, `--border-strong`): Higher-contrast 1px stroke reserved for interactive control boundaries (buttons, inputs, selects, capsules), the bottom player bar top seam, and custom scrollbar thumbs.
- **Deep Graphite** (`#181A1D`, `--ink-primary`): Primary text, page titles, track names, active control labels, and default toast notification surface; also serves at `28%` alpha for the responsive overlay `.dock-backdrop`.
- **Slate Secondary** (`#565C65`, `--ink-secondary`): Directory rail group headers (darkened for contrast on Warm Linen), artist/album secondary lines, album spec captions, sticky table headers, inactive dock tabs, muted player info, rail footer metrics, and neutral capsule text.
- **Ash Muted** (`#6C727B`, `--ink-muted`): Input placeholders, inactive status dots, track row numbers, offline service labels, helper footnotes, and hovered scrollbar thumbs.

### Semantic Status
- **Archive Green** (`#1B6E43`, `--state-ok`) & **Archive Green Wash** (`#E7F4EC`, `--state-ok-bg`): Online services (`OpenSubsonic`, optional acquisition engine), mounted ready hardware, verified `Hash58` sync completion, deduplication keep-markers, and available `.lrc` lyrics.
- **Ochre Amber** (`#9A5506`, `--state-warn`) & **Amber Parchment** (`#FDF3E3`, `--state-warn-bg`): Hardware driver warnings (e.g. iPod Classic Code 10), offline Windows sync bridge callouts, pending queue states, and deduplication removal candidates.
- **Crimson Error** (`#B42E24`, `--state-err`) & **Rose Error Wash** (`#FCECEB`, `--state-err-bg`): Destructive cleanup actions, failed download tasks, insufficient device storage alerts, and error toast notifications.

### Named Rules
**The Prussian Singularity Rule.** Prussian Catalog Blue (`#1F4E79`) and its Ice Wash (`#EAF1F8`) are the only brand accent on screen—reserved strictly for active selection, primary action, live playback, and ready hardware link. Never introduce secondary marketing accents or decorative gradients.

**The Honest Hardware Semantics Rule.** Green (`#1B6E43`), amber (`#9A5506`), and crimson (`#B42E24`) communicate real system, queue, or USB device state only. Never tint a disconnected or errored device blue or green.

## Typography

**Body & UI Font:** Self-hosted variable `"Inter"` (`/fonts/inter-latin.woff2`, `/fonts/inter-latin-ext.woff2`, weight `100 900`, `font-display: swap`) paired with `"PingFang SC", "Microsoft YaHei UI", "Segoe UI", system-ui, -apple-system, sans-serif` (`--font-sans`)
**Technical / Telemetry Font:** Self-hosted variable `"JetBrains Mono"` (`/fonts/jetbrains-mono-latin.woff2`, `/fonts/jetbrains-mono-latin-ext.woff2`, weight `100 800`, `font-display: swap`) with `"Cascadia Mono", Consolas, ui-monospace, monospace` fallback (`--font-mono`)

**Character:** Offline-safe, self-hosted variable Latin grotesques and monospaces tuned to blend cleanly with native Chinese UI fonts for high-density track tables and control bars. There is no marketing hero display scale; hierarchy is compact, utilitarian, and strictly aligned with tabular numerals so columns of durations, bitrates, and gigabytes scan cleanly down the page.

### Hierarchy
- **Headline** (`700`, `20px`, line-height `1.3`, letter-spacing `-0.015em`): View-level `<h1 className="page-title">` headers anchoring each workspace screen.
- **Title** (`700`, `16px`, line-height `1.35`, letter-spacing `0.06em` on brand wordmark / `0em` on device cards): Topbar `MUSICALIVE` brand button (`16px`, uppercase) and primary hardware card headers (`15px–16px`).
- **Body** (`400`, `14px`, line-height `1.5`): Root document default for prose guidance and empty states; long explanatory copy caps around `68ch`.
- **UI Control** (`500`, `13px`, line-height `1.45`; `600` when active or primary): Dense workspace standard across nav items, buttons, inputs, table rows, album titles, dock tabs, player track title, and synced lyric lines (`line-height: 1.65`).
- **Label** (`600`, `11px`–`12px`, line-height `1.35`, letter-spacing `0.06em` on rail group headers): Darkened `--ink-secondary` directory rail group headings (`11px`), sticky table column headers (`11px`), hardware capsules (`12px`), compact mobile device pill (`11px`), status tags (`11px`), and album secondary captions (`11px`).
- **Mono / Spec** (`400`, `10.5px`–`12px`, line-height `1.4`, `font-variant-numeric: tabular-nums`; `600` on Hi-Res spec badges): Exclusively for audio formats (`FLAC 24/96`, including `.album-spec` at `10.5px` beneath jacket cards), track indices, durations, file sizes, free storage, nav counts, filesystem paths, and USB/Firewire GUIDs.

### Named Rules
**The Tabular Monospace Contract.** Every sample rate, bit depth, track duration, byte size, storage readout, count badge, filesystem path, and USB identifier uses `--font-mono` with `font-variant-numeric: tabular-nums` (or `.tabular` for inline Chinese counts). Never set prose labels in monospace or technical telemetry in proportional numerals.

**The No-Kicker Rule.** Workspace views open directly on the `20px` page title with compact metadata underneath. Never stack uppercase eyebrow or kicker text above section or page headings.

## Layout

MusicAlive operates inside a full-bleed `100vh × 100vw` non-scrolling root CSS Grid (`overflow: hidden` on `.app-shell`) divided into four persistent zones with independent vertical scrolling per pane:

1. **Top Command Bar (`60px` height, full width, `z-index: 20`):** Hosts the left-aligned brand button (`calc(232px - 20px)` width), centered command search/URL form (`max-width: 620px`), and right-aligned USB device status capsules (or compact `.mobile-device-btn` on mobile). Horizontal padding `20px`, item gap `14px`.
2. **Left Directory Rail (`232px` width):** Warm linen vertical navigation grouped into three sections (`无损曲库`, `SqMusic 采集`, `便携设备`) with `14px 12px` padding, `16px` inter-group gap, and a bottom-pinned storage/service health footer (`margin-top: auto`).
3. **Central Working Canvas (`minmax(0, 1fr)`):** Full-height (`height: 100%; min-height: 0`) Alabaster Ground workspace with `20px 24px` padding and `16px` vertical rhythm. Houses the page header, optional 5-column album jacket strip (`repeat(5, minmax(0, 1fr))`, `12px` gap) or responsive albums catalog grid (`repeat(auto-fill, minmax(148px, 1fr))`, `12px` gap), and full-width white `.sheet` tables. In Library view, `.sheet-scroll-fill` (`flex: 1; min-height: 200px; overflow-y: auto`) keeps the header and jacket strip visible while scrolling the tracklist under sticky `.data-table th` headers (`position: sticky; top: 0; z-index: 2`).
4. **Right Context Dock (`344px` width):** White split-tab pane (`设备同步` / `实时歌词`) with `42px` tabs and a `16px`-padded scrollable body (`14px` vertical gap), plus a bottom-pinned current-master info card (`margin-top: auto`) on the Sync tab.
5. **Persistent Bottom Lossless Player Bar (`78px` height, full width, `z-index: 30`):** 3-column grid (`300px minmax(0, 1fr) 240px`, `20px` horizontal padding, `16px` gap) anchoring pre-cued track metadata, transport + `520px`-max seek slider, and volume/lyrics tools.

### Responsive Breakpoints
- **Compact Desktop / Tablet (`<= 1240px`):** Left rail narrows to `204px`. The right context dock leaves the static grid (`display: none`) and opens on demand as a fixed right-side overlay (`344px` width, `max-width: 92vw`, pinned between `60px` topbar and `78px` player bar, `z-index: 40`, floating shadow), backed by a dismissible `.dock-backdrop.visible` scrim (`rgba(24, 26, 29, 0.28)`, `z-index: 39`) and an explicit `.dock-close-btn` inside `.dock-tabs`.
- **Narrow / Mobile (`<= 820px`):** Collapses to a strict `100vh` single-column vertical grid (`60px` topbar / `44px` horizontal scrolling nav strip / fluid non-overflowing workspace with internal `.sheet-scroll-fill` scroll / `76px` player bar). Topbar wordmark text, full hardware capsules, rail group labels/footer, player seek row & right tools, and `.col-hide-sm` table columns hide; compact `.mobile-device-btn` appears in the topbar and `.mobile-lyrics-btn` appears beside transport controls; workspace padding tightens to `12px 12px 10px` (`10px` gap); the Library album strip switches to a horizontal-scrolling flex row of `116px` cards (`padding: 7px`, `10px` gap) keeping all 5 recent jackets accessible.

### Browser-Surface Rules
- **Scrollbars:** Custom `8px × 8px` transparent-track scrollbars with `4px`-radius `--border-strong` thumbs inset by a `2px` transparent border (`background-clip: padding-box`), darkening to `--ink-muted` on hover.
- **Selection & Caret:** Text selection uses `--accent-soft` background with `--accent` ink; input carets use `--accent`.
- **Keyboard Focus:** Global `:focus-visible` displays a `2px solid var(--accent)` outline with `2px` offset.

### Named Rules
**The Zero-Redirect Canvas Rule.** Every workflow—library curation, SqMusic search/URL parsing, download queue monitoring, deduplication, and USB hardware sync—mounts inside the central workspace or right dock while the `<audio>` engine and bottom player bar stay live. Never open external management pages or interrupt playback on view switch.

## Elevation & Depth

Surfaces are flat by default and separated by tonal paper steps (`#F3F2EE` → `#EBE9E2` → `#FFFFFF`) and 1px hairline borders (`#DDDAD1`, `#C9C5B9`). Shadows never decorate resting cards, sheets, or rails; they appear strictly to clarify transient lift or layered overlays above the grid.

### Shadow Vocabulary
- **Subtle Lift** (`box-shadow: 0 2px 8px rgba(24, 26, 29, 0.06)`, `--shadow-subtle`): Applied solely on interactive album jacket cards on `:hover` alongside a `-1px` vertical shift and Prussian blue border.
- **Floating Overlay** (`box-shadow: 0 8px 24px rgba(24, 26, 29, 0.11)`, `--shadow-float`): Reserved for fixed overlays sitting outside the base grid—namely floating toast notifications (`z-index: 60`) and the responsive slide-over context dock (`<= 1240px`, `z-index: 40`, paired with `.dock-backdrop` at `z-index: 39`).

### Named Rules
**The Hairline-First Rule.** Resting panels and cards establish boundaries through 1px `--border-hairline` rules and paper tone contrast, never drop shadows. Elevation is earned only by hover lift (`--shadow-subtle`) or floating overlay planes (`--shadow-float`).

## Shapes

The form language mirrors crisp printed record sleeves and technical index cards—restrained corner radii paired with 1px strokes and zero decorative one-sided border bars.

- **Small Radius (`4px`, `--radius-sm`):** Inline micro-elements and square media frames—icon buttons (`30px × 30px`), audio spec badges, semantic status tags, lyric rows, skeleton bars, and `1:1` `CoverArt` sleeves (`34px`, `46px`, `56px`, or full-width card square).
- **Medium Radius (`6px`, `--radius-md`):** Primary structural containers and interactive controls—working `.sheet` panels, `.album-card` tiles, buttons, text inputs, selects, rail nav items, dock `.info-block` panels, and toasts.
- **Full Pill (`999px`, `--radius-pill`) & True Circle (`50%`):** Pill rounding is reserved exclusively for topbar USB hardware status capsules (`34px` height) and their mobile `.mobile-device-btn` counterpart; `50%` circles belong only to the `36px` transport play button and `7px` hardware status dots.
- **Motion Grammar:** Short, mechanical `ease-out` transitions (`120ms` table row hover and play button `:active:not(:disabled)` press `scale(0.96)`, `140ms` icon button tint, `150ms` controls/nav/album-card hover `translateY(-1px)`, `200ms` sync progress fill), a `200ms cubic-bezier(0.16, 1, 0.3, 1)` background acknowledgment flash on `.context-dock.dock-flash` (`320ms` hold), a `2.2s cubic-bezier(0.16, 1, 0.3, 1) infinite` Prussian blue halo pulse (`@keyframes prussian-pulse`, expanding `0` → `6px` `rgba(31, 78, 121, 0.45)` → `0`) on `.capsule.ready .status-dot`, and a `1.3s ease-in-out` luminance wave on loading skeletons.

## Components

Every interactive component relies on crisp Lucide SVG icons (`13px–20px`, stroke `1.6–2.0`), explicit 1px borders, and immediate Prussian-blue or paper-stone state feedback.

### Buttons
Tactile, compact `34px`-tall controls (`28px` for `.btn-sm` toolbar actions) built for dense desktop tables and command bars.
- **Shape:** Gently squared (`6px` radius, `--radius-md`), `1px` border, `0 13px` horizontal padding (`0 10px` for small), `6px` icon-to-label gap.
- **Primary (`.btn-primary`):** Solid Prussian Catalog Blue (`#1F4E79`) fill and border with `#FFFFFF` `600`-weight label. Hover shifts to Deep Prussian (`#173D60`).
- **Secondary (`.btn`):** Archival Sheet White (`#FFFFFF`) fill, Strong Rule (`#C9C5B9`) border, Deep Graphite (`#181A1D`) `500`-weight label. Hover fills Stone Hover (`#F1EFE9`).
- **Danger (`.btn-danger`):** Rose Error Wash (`#FCECEB`) fill, `#E5B2AD` border, Crimson Error (`#B42E24`) label; hover deepens to `#F8D9D6`. Used for destructive deduplication cleanup.
- **Icon Button (`.icon-btn`):** `30px × 30px` transparent `4px`-radius square with `--ink-secondary` icon, transitioning (`140ms`) to `--bg-hover` and `--ink-primary`.
- **Disabled:** `0.48` opacity (`0.42` on `.play-circle`) with `not-allowed` cursor across disabled button variants.

### Chips, Capsules & Badges
High-signal metadata pills and technical stamps distinguishing hardware status from audio specifications.
- **Hardware Status Capsules (`.capsule`) & Mobile Hardware Pill (`.mobile-device-btn`):** Topbar `34px` full-pill buttons (`0 12px` padding, `12px` `600`-weight text, `7px` status dot; compact `0 9px` icon + dot pill on `<= 820px`). Three honest states: Neutral/Offline (`#F3F2EE` bg, `#C9C5B9` border, `#565C65` text, muted dot), Ready (`.ready`: `#EAF1F8` bg, `#1F4E79` border/text/dot with `prussian-pulse` halo on desktop capsule), and Driver Warning (`.warn`: `#FDF3E3` bg, `#D99B4E` border, `#9A5506` text/dot).
- **Audio Spec Badges (`.spec-badge`):** Monospace `11px` `4px`-radius stamps (`2px 6px` padding). Standard lossless uses `#F3F2EE` bg + `#DDDAD1` border; Hi-Res (`.hires`, `>16-bit` or `>48kHz`) elevates to `#EAF1F8` bg, `#B5CBE0` border, `#1F4E79` `600`-weight text.
- **Status Tags (`.tag-ok`, `.tag-warn`, `.tag-err`):** Borderless `4px`-radius semantic badges (`2px 7px` padding, `11px` `600`-weight) pairing each status ink with its pastel wash.

### Cards & Containers
Flat white archival surfaces framed by 1px hairlines.
- **Archival Sheet (`.sheet` & `.sheet-scroll-fill`):** `#FFFFFF` background, `1px solid #DDDAD1`, `6px` radius, `overflow: auto; min-height: 0`. Wraps track tables, search/URL parser forms, device detail panels, and empty states; `.sheet-scroll-fill` flex-fills remaining workspace height for internal sticky-header table scrolling.
- **Album Jacket Card (`.album-card`):** `#FFFFFF` button tile with `1px solid #DDDAD1`, `6px` radius, and `9px` internal padding (`7px` on mobile) framing a `1:1` `CoverArt` sleeve (`4px` radius, `#E6E4DD` fallback or deterministic muted archival sleeve tone + `Disc3` SVG when artwork is absent), title, artist, and a dedicated `10.5px` monospace `.album-spec` row. Hover turns border Prussian blue (`#1F4E79`), lifts `-1px`, and adds `--shadow-subtle`.
- **Info Block (`.info-block`):** `#F8F7F4` inset card inside the context dock (`12px` padding, `1px solid #DDDAD1`, `6px` radius, `12px` text). Warning variant (`.warn-block`) switches to `#FDF3E3` bg, `#E6C18D` border, and `#5C3405` ink.

### Inputs & Fields
Crisp hairline-stroked inputs that snap to Prussian blue on focus.
- **Command Input (`.command-input`):** `36px` height (`34px` on `<= 820px`), `#F8F7F4` resting fill, `1px solid #C9C5B9`, `6px` radius, left-embedded `15px` Lucide search icon (`34px` left padding). Focus transitions (`150ms`) to `#FFFFFF` fill and `#1F4E79` border.
- **Standard Fields (`.field-input`, `.field-select`):** `34px` height, `0 10px` padding, `#FFFFFF` fill, `1px solid #C9C5B9`, `6px` radius; focus border shifts to `#1F4E79`.
- **Range Sliders (`.range-slider`):** Native `4px`-tall `<input type="range">` styled via `accent-color: var(--accent)` for playback seek (`max-width: 520px`) and volume (`max-width: 96px`).

### Navigation
Quiet, always-visible structural wayfinding with zero page reloads.
- **Left Directory Rail (`.nav-rail`):** Warm Linen (`#EBE9E2`) pane with `11px` `--ink-secondary` group headers and full-width `13px` `.nav-item` buttons (`8px 10px` padding, `6px` radius, `15px` Lucide icon + right-aligned monospace `.nav-count`). Hover tints `rgba(24, 26, 29, 0.06)`; active item fills solid Prussian blue (`#1F4E79`) with `#FFFFFF` text and `rgba(255, 255, 255, 0.85)` count.
- **Context Dock Tabs (`.dock-tabs`):** Equal-width `42px` tabs on `#F8F7F4` strip; active tab highlights in `#1F4E79` with a `2px solid #1F4E79` bottom rule, accompanied by a right-aligned `.dock-close-btn` when rendered as an overlay (`<= 1240px`).

### Persistent Lossless Player & Hardware Sync Flow
The signature operating loop connecting archive, playback, and portable hardware:
- **Tracklist Table (`.data-table`):** Fixed-layout dense table with sticky `#F8F7F4` `11px` headers (`position: sticky; top: 0; z-index: 2`), `9px 10px` cells divided by `1px solid #EFECE5`, `#F8F7F4` hover, and `#EAF1F8` `.is-playing` highlight with Prussian-blue bold track title.
- **Pre-cued Bottom Player Bar (`.player-bar`):** Anchored `78px` (`76px` on mobile) white deck with a `1px solid #C9C5B9` top seam, automatically pre-cued with the first library track on load (`46px` album sleeve, title, artist + spec label, active `36px` Prussian-blue `.play-circle` transport that lazy-loads the audio stream on first play), tabular seek timestamps, and direct lyrics dock toggle (`.mobile-lyrics-btn` on mobile).
- **Context Dock Sync & Lyrics:** Clicking a topbar hardware capsule or `.mobile-device-btn` selects the device, flashes `.context-dock.dock-flash` (`--accent-soft`, `320ms`), and opens/focuses the right-hand sync dock (static at `> 1240px`, slide-over overlay with `.dock-backdrop` and `.dock-close-btn` at `<= 1240px`), presenting real drive status, codec selection (`16-bit/44.1kHz ALAC` vs `AAC 256k`), incremental diff preview, `6px` Prussian-blue `.progress-track`/`.progress-fill` bar, a bottom-pinned current-master `.info-block`, and clickable `.lrc` `.lyric-line` seeking without disturbing playback.

## Do's and Don'ts

### Do:
- **Do** keep the workspace in the daylight archival paper palette (`#F3F2EE` ground, `#EBE9E2` rail, `#FFFFFF` sheets) with `1px` hairline borders (`#DDDAD1` / `#C9C5B9`).
- **Do** reserve Prussian Catalog Blue (`#1F4E79`) strictly for active state, primary buttons, live playback, focus rings, and ready hardware links (including the `prussian-pulse` dot and `dock-flash` acknowledgment).
- **Do** load self-hosted `Inter` and `JetBrains Mono` (`web/public/fonts/*.woff2`) and set every audio specification, duration, file size, track index, count, filesystem path, and USB/Firewire GUID in `--font-mono` with tabular numerals.
- **Do** use Lucide SVG icons (`13px–20px`) consistently across navigation, tables, controls, and hardware diagnostics.
- **Do** preserve continuous `<audio>` playback, sticky table scrolling inside `.sheet-scroll-fill`, and in-place dock/overlay transitions inside the single `100vh` shell.
- **Do** pair warning, error, and ready states with real hardware telemetry and matching semantic washes (`--state-ok`, `--state-warn`, `--state-err`).

### Don't:
- **Don't** introduce dark-mode themes, neon gradients, or secondary brand accent colors that compete with Prussian Catalog Blue.
- **Don't** place shadows on resting `.sheet` tables, `.album-card` tiles, or `.info-block` containers; keep shadows strictly for card hover lift (`--shadow-subtle`) and overlays (`--shadow-float`).
- **Don't** add eyebrow or kicker labels above `page-title` headings or decorative one-sided accent bars on rounded containers.
- **Don't** use Unicode emojis or raw text glyphs in place of Lucide SVG icons.
- **Don't** redirect users to separate external backend web UIs or break playback when switching views.
- **Don't** fake optimistic hardware readiness—an unmounted or Code 10 device must display `.warn` amber diagnostics and keep destructive or write sync actions disabled.
