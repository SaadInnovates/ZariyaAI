---
version: alpha
name: Zariya
description: Mandi price intelligence for Punjab. Every number carries its source, observation date and freshness; forecasts are always visibly apart from observed prices.
colors:
  navy: "#0f183d"
  pink: "#ff3d8b"
  pink-hover: "#e73983"
  accent: "#ff3d8b"
  accent-ink: "#0f183d"
  primary: "#0f183d"
  primary-strong: "#0f183d"
  primary-soft: "#ffeef5"
  primary-line: "#ffbbd6"
  bg: "#f7f7f8"
  surface: "#ffffff"
  sunken: "#eff0f2"
  border: "#e2e3e8"
  border-strong: "#c5c8d0"
  text: "#0f183d"
  muted: "#525973"
  faint: "#9397a8"
  night: "#0f183d"
  night-raised: "#1d2649"
  night-rule: "#3a4260"
  night-text: "#ffffff"
  night-muted: "#bcbec9"
  forecast: "#b7791f"
  forecast-bright: "#e2a64b"
  forecast-text: "#8a5a12"
  forecast-soft: "#fcf5e8"
  fresh: "#1f7a4d"
  fresh-soft: "#e6f3ec"
  delayed: "#a4440f"
  delayed-soft: "#fdf0e7"
  stale: "#b42318"
  stale-soft: "#fdecea"
  series-1: "#ff3d8b"
  series-2: "#0f183d"
  series-3: "#7b8094"
  series-4: "#ff87b7"
  series-5: "#444b68"
  series-6: "#ffa8cb"
  heat-up-1: "#ffeff6"
  heat-up-2: "#ffd8e8"
  heat-up-3: "#ffb1d1"
  heat-up-4: "#ff7bb0"
  heat-up-5: "#ff3d8b"
  heat-down-1: "#f8f8f9"
  heat-down-2: "#ecedef"
  heat-down-3: "#dbdce2"
  heat-down-4: "#c1c3cd"
  scrim: "rgb(15 24 61 / 0.45)"
typography:
  sans:
    fontFamily: IBM Plex Sans Variable
    fontSize: 16px
    lineHeight: 1.55
    fontWeight: 400
  serif:
    fontFamily: Source Serif 4 Variable
  urdu:
    fontFamily: Noto Nastaliq Urdu
    lineHeight: 1.9
  page-title:
    fontFamily: Source Serif 4 Variable
    fontSize: 38px            # 30px on phones
    lineHeight: 1.2
    fontWeight: 600
    letterSpacing: -0.015em
  hero-figure:
    fontFamily: Source Serif 4 Variable
    fontSize: 58px            # 48px on phones
    lineHeight: 1
    fontWeight: 600
    letterSpacing: -0.02em
  landing-headline:
    fontFamily: Source Serif 4 Variable
    fontSize: 62px            # 40px on phones
    lineHeight: 1.04
    fontWeight: 500
    letterSpacing: -0.015em
  section-heading:
    fontFamily: Source Serif 4 Variable
    fontSize: 24px            # 21px on phones
    lineHeight: 1.25
    fontWeight: 600
  card-title:
    fontFamily: IBM Plex Sans Variable
    fontSize: 15px
    lineHeight: 1.2
    fontWeight: 600
  figure-m:
    fontFamily: Source Serif 4 Variable
    fontSize: 24px            # 22px on phones; tabular figures
    fontWeight: 600
  table-price:
    fontFamily: IBM Plex Sans Variable
    fontSize: 15px            # tabular figures
    fontWeight: 600
  body-s:
    fontFamily: IBM Plex Sans Variable
    fontSize: 14px
  label:
    fontFamily: IBM Plex Sans Variable
    fontSize: 12px            # 13px on phones (nothing below 13px on phones)
    lineHeight: 1.33
    fontWeight: 500
  footnote:
    fontFamily: IBM Plex Sans Variable
    fontSize: 12px            # 13px on phones
spacing:                    # 4px grid
  scale: [4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80]
  card-padding: 24px        # 16px on phones
  card-gap: 20px            # 12px on phones
  section-gap: 40px         # 32px on phones
  sidebar: 248px
  content-max: 76rem
  intro-measure: 36rem
breakpoints:
  phone: "< 640px"          # top bar + menu sheet
  tablet: "640-1023px"      # top bar + menu sheet, two-column grids
  desktop: ">= 1024px"      # sticky full-height sidebar
layers: { sticky: 20, shell: 30, popover: 40, scrim: 50, sheet: 60 }
motion: { fast: 120ms, base: 160ms, panel: 200ms, ease: "cubic-bezier(0.22, 0.61, 0.36, 1)" }
rounded:
  control: 6px
  card: 10px
  hero: 14px
  pill: 9999px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
  panel:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
  price-hero:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.hero}"
  forecast-zone:
    backgroundColor: "{colors.forecast-soft}"
    textColor: "{colors.forecast-text}"
  hero-night:
    backgroundColor: "{colors.night}"
    textColor: "{colors.night-text}"
---

## Overview

Zariya shows Punjab's official wholesale mandi prices to traders who check them on a phone before the mandi opens, and to analysts on a desktop. The design language is an exact ledger in the owner's three colours (2026-12-13): navy `#0F183D`, white and hot pink `#FF3D8B`; navy surfaces frame the app, white paper carries the data, pink marks action and the observed price, a serif for headings and price figures, and provenance (source, observed date, freshness) printed under every number. `DESIGN-BRIEF.md` holds the owner's decisions; this file turns them into implementation rules. The tokens live in `frontend/src/index.css` (`@theme`).

## Colors

- Palette (owner decision 2026-12-13): navy, white and hot pink only; every neutral is navy or pink mixed into white (or white into navy), never a new hue. The meaning colours below (forecast amber, fresh/delayed/stale, price up/down) are the only exceptions.
- Pink on white is 3.3:1, so small text is never pink on white. Pink carries primary buttons (`accent` with `accent-ink` navy text, 5.2:1), the selected-page bar, the title rule, chart lines (`series-1`) and big figures; pink text is allowed on navy (5.2:1). Links and selected text are navy (`primary`).
- `forecast` (dashed lines, dashed borders) and `forecast-text` (figures and labels) mean "estimate" everywhere, including the 3D field, where `forecast-bright` is used on the night background. Never colour anything amber that is not a forecast.
- `fresh`, `delayed` and `stale` carry status only and always appear with a word ("Fresh · 1 day old"). Price up/down uses `fresh`/`stale` together with an arrow and a sign.
- `delayed` is rust (`#a4440f`, changed 2026-12-13 with the owner's approval) so "Delayed" never reads as a forecast.
- `faint` is for icons and rules; it fails text contrast, so never set text in it.
- The `night` (navy) family is the landing hero, the app sidebar, the phone top bar and Menu sheet, and the band behind each page title. Data always sits on white or `bg` paper.
- Chart series colours avoid amber, green and red so a line never implies a meaning it does not have; every chart line is solid except forecasts. Non-forecast series are pink and navy and their tints: `series-1` pink, `series-2` navy, `series-3` slate, `series-4` light pink (at most four; `series-4` at least 2 px wide). Compare alone may add `series-5` (dark slate) and `series-6` (pale pink), and there every line is named at its end.
- Heat grids use `heat-up-1..5` (pink steps) and `heat-down-1..4` (navy-grey steps), with navy text on every step (5.2:1 even on full pink). The theme is `@theme static`, so tokens read only from JS (`var(--color-heat-…)`) are always emitted.

## Numbers and dates

All numbers and dates are rendered through `frontend/src/lib/format.ts` (display rounding only):
- observed price as published, two decimals: `Rs 70.00`, with "per kg" in heroes and cells ("Rs/kg" only in axis titles and table headers);
- a forecast in whole rupees: `Rs 82`, `likely Rs 66–103`; never decimals on an estimate;
- percent with one decimal, a thin space and a true minus: `−17.6 %`; a flat change is `0.0 %`, muted, without an arrow;
- dates `13 Dec 2026`, ranges `16–23 Dec 2026`; ages "N days old" (< 60 days), "N months old" (< 2 years), "N years old", with the exact date alongside;
- a missing value is an em dash with its reason nearby, never "n/a" or "null".

## Typography

- The serif (`page-title`, `hero-figure`, `landing-headline`) carries page titles, the landing headline and large price figures. Everything else is the sans.
- All prices and dates use tabular lining figures (`.num`, `.figure`), so columns line up.
- Urdu names always sit in their own span with `lang="ur"`, `dir="rtl"` and the `urdu` scale; never set paragraphs in Nastaliq.
- Labels are sentence case. Do not use all caps, tracked-out eyebrows or a monospace face for data labels.

## Layout

- The application shell is a grouped sidebar (Prices, Outlook, System) from 1024 px and a sticky top bar with a Menu sheet below that. The sidebar is sticky and full height and sits in the same place on every page. The sidebar is navy; the selected page is shown three ways: a `night-raised` fill, white text and a 3 px pink bar on the left (its icon pink).
- The Menu sheet is a modal dialog from the right over the `scrim`: focus is trapped inside it, Esc or a tap on the scrim closes it, and focus returns to the Menu button. It lists every page.
- The sidebar foot and the Menu sheet foot always show the latest AMIS observation date and its freshness.
- App pages end with one line of source credits and "Forecasts are estimates, not observed prices. Not financial advice." The full footer is on the landing page only.
- Page content is left aligned, capped at about 76rem, and opens with a serif title in white, a short pink rule and a one-sentence intro on a navy band; the band's height follows the `PageHeader` (`--band-h`), so it always ends just under the intro.
- The Dashboard must fit today's price, its provenance, the weekly change and the forecast strip on one 390 px phone screen.
- Groups of figures sit in a ledger grid (one outer border, hairlines between cells), not in separate cards.

## Elevation & Depth

- Surfaces are flat with a 1 px `border`. Only floating layers (menu sheet, tooltips, the assistant composer) and the price hero cast a shadow.
- The landing hero is the one place with depth: a lazy-loaded Three.js field in which each furrow is a real AMIS weekly series and forecast tips are dashed amber. It renders on demand, follows the pointer only when motion is allowed, and falls back to a static SVG of the same data when WebGL is unavailable. In the owner palette the soil is navy, crests glow pink, the line in focus is white, a pink light runs along each furrow's observed weeks (never past them), and pink and white motes drift in the air; the ambient motion runs only with motion allowed, on capable devices, while the hero is in view. The only other 3D is `AmbientWave`: a decorative sheet of points behind the page-title band, loaded lazily only from 768 px, with motion allowed and on a capable device (phones get the plain band), at ~30 fps and paused off screen. No other 3D. Furrow labels sit just past the end of their line (the last forecast dot), at least 20 px apart, flip to the left of the line's end near the right edge and are never cut off; on wide screens a solid-night scrim keeps every field line off the headline, intro and buttons. The hero is at most 86 % of the window tall so the next section shows. The data sources are listed once on the landing page; its footer keeps only the credit line.

## Shapes

- Radius follows hierarchy: `control` for inputs and buttons, `card` for panels, `hero` for the price card, `pill` only for status pills and example-question chips.
- Dashed borders mean forecast or "nothing here yet" (empty states); solid borders mean observed data.
- "Out of season" (a seasonal commodity AMIS does not publish now, ADR-0015) uses the neutral grey pill, never amber, and names the usual months. A horizon that is not forecast shows "—" with "not forecast" and the reason below the strip.

## Components

- `price-hero`: figure, then the provenance line, then the change; the forecast lives in a separate `forecast-zone` below a dashed rule. An old price is shown in `muted` with a delayed banner that says it is not today's rate.
- `PriceFigure`: the digits in the serif with "Rs" at 0.55 em in `muted`, joined by a no-break space. Observed prices keep two decimals; forecasts are whole rupees in `forecast-text`; an observation that is not fresh is set in `muted`.
- `forecast-zone`: one `ForecastCell` per horizon (when, figure, "likely Rs a–b", week). Under the cells is one visible provenance line; what "likely" means is inside a `Disclosure`.
- `Disclosure` (native details with a turning chevron) holds secondary detail: exact figures, data used, explanations.
- `Tooltip` opens on hover, keyboard focus and tap, and closes on Esc; it never holds the only copy of important information.
- `CheckboxChip` is the one checkbox style for filters. `RangeDot` places today's price on a line between a low and a high written in rupees.
- Status pills (`FreshnessPill`, `StatusPill`) have a compact variant (dot and word, no fill) for dense lists.
- Ledger cells (`Stat` in `StatGrid`) let their notes wrap; nothing is cut off with an ellipsis.
- `button-primary`: at most one per view. Secondary actions use `button-secondary` or a text link. On phones every button and field is at least 44 px tall.
- Segmented controls are radio groups: the selected option is a raised `surface` chip with navy text, and arrow keys move the selection.
- Every chart has a "Show as table" toggle and a footnote with its source and date. Its legend sits top left under the title; each swatch draws its mark (a band is a filled rectangle, bars a square, a dashed line dashed).
- Axes (`frontend/src/lib/chartAxis.ts`): 4–6 round value ticks (1, 2, 2.5, 5 × 10ⁿ), date ticks on the first week of a month ("Mar", "Jan 2026"), gridlines in `border`, 12 px `muted` labels, no rotated axis titles (the unit goes in the chart title, e.g. "Weekly average (Rs/kg)"). Zero lines are solid; a dashed line is always a forecast.
- Series: observed solid 2 px; forecast dashed (6 4) 2 px without point markers; at most four coloured series (`series-1..4`) per chart, except Compare, which takes up to six (`series-5` dark slate, `series-6` pale pink; owner decisions 2026-12-13). Lines that are compared are named at their right end on wide screens. Compare offers only series that can be drawn: a commodity is listed for a city only if that AMIS series has a price in the compared period (from the Data health series list), a city without the commodity is shown disabled with the reason, and a commodity in another unit (banana, per dozen) is disabled once a per-kg pick exists. Titles and footnotes name the real unit.
- The forecast chart opens on the last 12 weeks plus the forecast on phones, with a button for the whole history, and labels the "Last observed week" rule.
- Tables: sticky header, numbers right aligned and tabular. Long tables show their first rows and "Show all" instead of a fixed-height box. Below 640 px, Movers, the Forecasts series table and Data health tables become stacked rows (title, then label–value pairs). Heatmaps and matrices keep their grid, scroll sideways with a sticky first column, and fade at the right edge while there is more. Heat cells use `heat-up-1..5` / `heat-down-1..4` in steps.
- Every heat grid has a `HeatLegend` above it: the grey and pink steps with each end named in words.
- Scope controls (commodity, city, period) sit in a `ScopeBar` under the page title, not inside the header. Long pages (Analytics, Market report) add a sticky `SectionIndex` ("On this page") with one link per section; sections carry `sectionAnchor` so their heading is not hidden under it.
- Lists split current from old: "Published recently" first, then "Not currently published" in `muted`, each old row with its date and age. Explorer's latest price is the `price-hero` without the forecast zone.
- Footnotes and notes use plain words (`plainNote`): "weeks ending Wednesday", "empty periods stay empty"; no library names. Weather is two small charts on one week axis, never a dual-axis chart.
- Assistant: the question sits on `sunken` in ink, left-aligned answers ≤ 48 rem; observed figures carry their provenance line; forecast facts use `ForecastCell`. On phones the composer is docked to the bottom above the safe area.
- Units come from the data, never from the copy: a series names its own unit ("per dozen", "Rs/dozen") via `unitWord`; mixed lists mark only the exception with `UnitMark` ("/dozen"), and general copy says "per kg unless marked". Where a response reports the wrong unit, the commodity catalog's `default_unit` wins.
- Nothing below 13 px on phones: the small text size grows to 13 px below 640 px.
- Empty states say what is missing and give one next action. Errors say what failed, keep old numbers off screen and offer "Try again".
- The assistant is named "Zariya Assistant" and forecasts are credited to the "Zariya forecast model" with its release date. Interface text never names the underlying AI models or providers; `frontend/src/lib/brand.ts` rewrites identifiers that arrive in server text.

## Do's and Don'ts

- Do show the source and observed date with every price; never present an old price as today's.
- Do keep motion to 150–200 ms ease-out feedback; the orchestrated moments are the landing headline settling, the field rising once when its data arrives, and the quiet ambient loops of the two 3D scenes. `prefers-reduced-motion` turns all of it off.
- Don't use gradients, glow or glass as decoration. The legibility scrims (behind the hero copy, the fade of the title-band wave) and the pink glow of the 3D scenes are the only ones.
- Don't add any colour outside navy, white, pink and the meaning colours; don't use a dark theme for the data area of application pages.
