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
  delayed: "#8f6000"
  delayed-soft: "#fbf1dc"
  stale: "#b42318"
  stale-soft: "#fdecea"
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
    fontSize: 37.6px
    lineHeight: 1.2
    fontWeight: 600
    letterSpacing: -0.015em
  hero-figure:
    fontFamily: Source Serif 4 Variable
    fontSize: 57.6px
    lineHeight: 1
    fontWeight: 600
    letterSpacing: -0.02em
  landing-headline:
    fontFamily: Source Serif 4 Variable
    fontSize: 62.4px
    lineHeight: 1.04
    fontWeight: 500
    letterSpacing: -0.015em
  section-title:
    fontFamily: IBM Plex Sans Variable
    fontSize: 15px
    lineHeight: 1.2
    fontWeight: 600
  label:
    fontFamily: IBM Plex Sans Variable
    fontSize: 12px
    lineHeight: 1.33
    fontWeight: 500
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
- `faint` is for icons and rules; it fails text contrast, so never set text in it.
- The `night` family is used only by the landing hero. Application pages are always light.
- Chart series colours avoid amber, green and red so a line never implies a meaning it does not have; every chart line is solid except forecasts.

## Typography

- The serif (`page-title`, `hero-figure`, `landing-headline`) carries page titles, the landing headline and large price figures. Everything else is the sans.
- All prices and dates use tabular lining figures (`.num`, `.figure`), so columns line up.
- Urdu names always sit in their own span with `lang="ur"`, `dir="rtl"` and the `urdu` scale; never set paragraphs in Nastaliq.
- Labels are sentence case. Do not use all caps, tracked-out eyebrows or a monospace face for data labels.

## Layout

- The application shell is a grouped sidebar (Prices, Outlook, System) on wide screens and a top bar with a Menu sheet on phones. The sidebar footer always shows the latest AMIS observation date and its freshness.
- Page content is left aligned, capped at about 76rem, and opens with a serif title and a one-sentence intro.
- The Dashboard must fit today's price, its provenance, the weekly change and the forecast strip on one 390 px phone screen.
- Groups of figures sit in a ledger grid (one outer border, hairlines between cells), not in separate cards.

## Elevation & Depth

- Surfaces are flat with a 1 px `border`. Only floating layers (menu sheet, tooltips, the assistant composer) and the price hero cast a shadow.
- The landing hero is the one place with depth: a lazy-loaded Three.js field in which each furrow is a real AMIS weekly series and forecast tips are dashed amber. It renders on demand, follows the pointer only when motion is allowed, and falls back to a static SVG of the same data when WebGL is unavailable. Do not add 3D elsewhere without a data reason.

## Shapes

- Radius follows hierarchy: `control` for inputs and buttons, `card` for panels, `hero` for the price card, `pill` only for status pills and example-question chips.
- Dashed borders mean forecast or "nothing here yet" (empty states); solid borders mean observed data.
- "Out of season" (a seasonal commodity AMIS does not publish now, ADR-0015) uses the neutral grey pill, never amber, and names the usual months. A horizon that is not forecast shows "—" with "not forecast" and the reason below the strip.

## Components

- `price-hero`: figure, then the provenance line, then the change; the forecast lives in a separate `forecast-zone` below a dashed rule. An old price is shown in `muted` with a delayed banner that says it is not today's rate.
- `button-primary`: at most one per view. Secondary actions use `button-secondary` or a text link.
- Segmented controls are radio groups: the selected option is a raised `surface` chip with `primary` text, and arrow keys move the selection.
- Every chart has a "Show as table" toggle and a footnote with its source and date.
- Empty states say what is missing and give one next action. Errors say what failed, keep old numbers off screen and offer "Try again".
- The assistant is named "Zariya Assistant" and forecasts are credited to the "Zariya forecast model" with its release date. Interface text never names the underlying AI models or providers; `frontend/src/lib/brand.ts` rewrites identifiers that arrive in server text.

## Do's and Don'ts

- Do show the source and observed date with every price; never present an old price as today's.
- Do keep motion to 150–200 ms ease-out feedback; the only orchestrated moment is the landing headline settling and the field rising once when its data arrives. `prefers-reduced-motion` turns all of it off.
- Don't use gradients, glow or glass as decoration. The hero's night sky and the legibility scrim behind its copy are the only gradients.
- Don't use purple, a loud agricultural green brand colour, or a dark theme for application pages.
