---
version: alpha
name: Zariya
description: Mandi price intelligence for Punjab. Every number carries its source, observation date and freshness; forecasts are always visibly apart from observed prices.
colors:
  primary: "#1d5fae"
  primary-strong: "#174c8b"
  primary-soft: "#e9f0f9"
  primary-line: "#b9cde8"
  bg: "#f3f5f8"
  surface: "#ffffff"
  sunken: "#eceff3"
  border: "#dde3ea"
  border-strong: "#c3ccd7"
  text: "#142030"
  muted: "#536173"
  faint: "#8794a5"
  night: "#0c1828"
  night-raised: "#13233a"
  night-rule: "#263954"
  night-text: "#e7eef7"
  night-muted: "#9fb2c9"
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
  series-1: "#1d5fae"
  series-2: "#0b7a8f"
  series-3: "#3d4a5c"
  series-4: "#8794a5"
  series-5: "#2f7fb3"
  series-6: "#5f7323"
  heat-up-1: "#eef3fa"
  heat-up-2: "#d3e1f3"
  heat-up-3: "#a9c3e6"
  heat-up-4: "#5d8dca"
  heat-up-5: "#1d5fae"
  heat-down-1: "#f6f7f9"
  heat-down-2: "#e6eaef"
  heat-down-3: "#d2d9e1"
  heat-down-4: "#b3bdc9"
  scrim: "rgb(20 32 48 / 0.32)"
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

Zariya shows Punjab's official wholesale mandi prices to traders who check them on a phone before the mandi opens, and to analysts on a desktop. The design language is a quiet, exact ledger: one muted blue for action and the observed price, cool paper surfaces, a serif for headings and price figures, and provenance (source, observed date, freshness) printed under every number. `DESIGN-BRIEF.md` holds the owner's decisions; this file turns them into implementation rules. The tokens live in `frontend/src/index.css` (`@theme`).

## Colors

- `primary` is reserved for actions, links, the selected state and the observed-price line in charts. Never use it as decoration or as a section background.
- `forecast` (dashed lines, dashed borders) and `forecast-text` (figures and labels) mean "estimate" everywhere, including the 3D field, where `forecast-bright` is used on the night background. Never colour anything amber that is not a forecast.
- `fresh`, `delayed` and `stale` carry status only and always appear with a word ("Fresh · 1 day old"). Price up/down uses `fresh`/`stale` together with an arrow and a sign.
- `delayed` is rust (`#a4440f`, changed 2026-12-13 with the owner's approval) so "Delayed" never reads as a forecast.
- `faint` is for icons and rules; it fails text contrast, so never set text in it.
- The `night` family is used only by the landing hero. Application pages are always light.
- Chart series colours avoid amber, green and red so a line never implies a meaning it does not have; every chart line is solid except forecasts. Non-forecast series use `series-1` to `series-4` (at most four; `series-4` at least 2 px wide). Compare alone may add `series-5` (sky) and `series-6` (a dark olive, the one green-leaning series, kept well apart from `fresh`), and there every line is named at its end.
- Heat grids use `heat-up-1..5` (ink text on 1–4, white on 5) and `heat-down-1..4` (ink text).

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

- The application shell is a grouped sidebar (Prices, Outlook, System) from 1024 px and a sticky top bar with a Menu sheet below that. The sidebar is sticky and full height and sits in the same place on every page. The selected page is shown three ways: `primary-soft` fill, `primary` text and a 3 px `primary` bar on the left.
- The Menu sheet is a modal dialog from the right over the `scrim`: focus is trapped inside it, Esc or a tap on the scrim closes it, and focus returns to the Menu button. It lists every page.
- The sidebar foot and the Menu sheet foot always show the latest AMIS observation date and its freshness.
- App pages end with one line of source credits and "Forecasts are estimates, not observed prices. Not financial advice." The full footer is on the landing page only.
- Page content is left aligned, capped at about 76rem, and opens with a serif title and a one-sentence intro.
- The Dashboard must fit today's price, its provenance, the weekly change and the forecast strip on one 390 px phone screen.
- Groups of figures sit in a ledger grid (one outer border, hairlines between cells), not in separate cards.

## Elevation & Depth

- Surfaces are flat with a 1 px `border`. Only floating layers (menu sheet, tooltips, the assistant composer) and the price hero cast a shadow.
- The landing hero is the one place with depth: a lazy-loaded Three.js field in which each furrow is a real AMIS weekly series and forecast tips are dashed amber. It renders on demand, follows the pointer only when motion is allowed, and falls back to a static SVG of the same data when WebGL is unavailable. Do not add 3D elsewhere without a data reason. Furrow labels sit just past the end of their line (the last forecast dot), at least 20 px apart, flip to the left of the line's end near the right edge and are never cut off; on wide screens a solid-night scrim keeps every field line off the headline, intro and buttons. The hero is at most 86 % of the window tall so the next section shows. The data sources are listed once on the landing page; its footer keeps only the credit line.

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
- Segmented controls are radio groups: the selected option is a raised `surface` chip with `primary` text, and arrow keys move the selection.
- Every chart has a "Show as table" toggle and a footnote with its source and date. Its legend sits top left under the title; each swatch draws its mark (a band is a filled rectangle, bars a square, a dashed line dashed).
- Axes (`frontend/src/lib/chartAxis.ts`): 4–6 round value ticks (1, 2, 2.5, 5 × 10ⁿ), date ticks on the first week of a month ("Mar", "Jan 2026"), gridlines in `border`, 12 px `muted` labels, no rotated axis titles (the unit goes in the chart title, e.g. "Weekly average (Rs/kg)"). Zero lines are solid; a dashed line is always a forecast.
- Series: observed solid 2 px; forecast dashed (6 4) 2 px without point markers; at most four coloured series (`series-1..4`) per chart, except Compare, which takes up to six (`series-5` sky `#2f7fb3`, `series-6` olive `#5f7323`; owner decision 2026-12-13). Lines that are compared are named at their right end on wide screens. Compare offers only series that can be drawn: a commodity is listed for a city only if that AMIS series has a price in the compared period (from the Data health series list), a city without the commodity is shown disabled with the reason, and a commodity in another unit (banana, per dozen) is disabled once a per-kg pick exists. Titles and footnotes name the real unit.
- The forecast chart opens on the last 12 weeks plus the forecast on phones, with a button for the whole history, and labels the "Last observed week" rule.
- Tables: sticky header, numbers right aligned and tabular. Long tables show their first rows and "Show all" instead of a fixed-height box. Below 640 px, Movers, the Forecasts series table and Data health tables become stacked rows (title, then label–value pairs). Heatmaps and matrices keep their grid, scroll sideways with a sticky first column, and fade at the right edge while there is more. Heat cells use `heat-up-1..5` / `heat-down-1..4` in steps.
- Every heat grid has a `HeatLegend` above it: the grey and blue steps with each end named in words.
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
- Do keep motion to 150–200 ms ease-out feedback; the only orchestrated moment is the landing headline settling and the field rising once when its data arrives. `prefers-reduced-motion` turns all of it off.
- Don't use gradients, glow or glass as decoration. The hero's night sky and the legibility scrim behind its copy are the only gradients.
- Don't use purple, a loud agricultural green brand colour, or a dark theme for application pages.
