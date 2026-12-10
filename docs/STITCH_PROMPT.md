# Google Stitch prompt — Zariya UI

How to use: Stitch works best one screen at a time. Paste **Part 1 (master context)** first to create the
Dashboard. Then paste each screen prompt from **Part 2** in the same project. Start each one with "Using the same
design system as the Dashboard…" so every screen keeps the same look. All numbers in the mockups are placeholders
for layout only, not real prices.

---

## Part 1 — Master context (paste first)

```
Design a web app called "Zariya" (Urdu wordmark: ذریعہ): agricultural commodity price intelligence and forecasting
for Pakistan. It shows wholesale mandi (market) prices for Lahore, Faisalabad and Multan in Punjab, published by
AMIS Punjab, plus retail prices from PBS. It also shows weekly price forecasts 1, 2 and 4 weeks ahead and has an
AI market analyst chat.

PRIMARY USER: a 30–45-year-old wholesale trader in Lahore or Multan. They check prices on a phone for 1–2 minutes
before going to the mandi in the morning, outdoors in daylight. They are not tech-savvy, read some English, and
recognise commodities by their Urdu names. Secondary users: analysts and evaluators on desktop.
→ PHONE-FIRST (390 px wide). Desktop (1280 px) is the second layout.

BRAND PERSONALITY: honest, grounded, precise, calm, local. The app should feel like a reliable mandi munshi
(market clerk): quiet, exact, no hype, no exclamation marks, no marketing gloss. The core feeling is trust: "I know
when this rate is from, where it came from, and how certain the forecast is."

THE ONE RULE: no price ever appears without its source and its date. Under every price and every chart there is a
small provenance line, for example: "AMIS · 2 Dec 2026 · Fresh". Forecasts always look visibly different from
observed prices (amber, dashed, labelled "Forecast").

VISUAL REFERENCES: Stripe Docs (number typography, quiet light surface, thin 1 px borders, calm hierarchy); Our
World in Data (source and date printed right under every chart); Google Weather card (one big number with small
context, then a strip of what's next).

AVOID: government sites with walls of tables; typical agri apps with loud saturated green, leaves, clip-art,
farmers, wheat illustrations, or a busy ad-like look; gradients; glassmorphism; glossy app-store style; stock
photos; emoji; dark theme.

COLOR (light theme only, cool, muted):
- Primary blue #1D5FAE (buttons, links, selected state, the actual-price chart line). Hover/pressed #174C8B.
  Selected-row tint: a very light blue (about #EAF1FA).
- Page background #F7F8FA, cards #FFFFFF, borders 1 px #E3E7EC.
- Text #18212B, muted labels/captions #5B6673.
- Forecast: amber #B7791F for the dashed line and the shaded uncertainty band; forecast text #8A5A12.
- Status colors carry meaning only, never decoration: Fresh / price up #1F7A4D (green), Delayed #9A6700
  (dark yellow), Stale / unavailable / price down #B42318 (red).
- Green is NOT a brand color. Price changes always show an arrow and a sign, never color alone: "▲ +3.2 %",
  "▼ −1.8 %".

TYPOGRAPHY:
- Inter for everything Latin, with tabular (monospaced) numerals so prices line up in columns.
- Urdu commodity names in Noto Nastaliq Urdu, right-to-left, with generous line height (about 1.9). Used only for
  names (e.g. ٹماٹر tomato, پیاز onion, آلو potato, لہسن garlic, ادرک ginger), never for paragraphs.
- Body 16 px, weight 400/500. Headings 600–700 on a tight scale. The hero price number is 44–48 px, weight 700.
- Currency format: "Rs 85.00" with "per kg" in smaller muted text.

COMPONENTS: 8 px corner radius on cards, inputs and buttons; fully rounded only for status pills. Flat: no shadows
except on floating menus/popovers (a soft one). 1 px light borders. Balanced density: spacious on phone, compact
tables on desktop. Segmented controls for small choices (city, frequency, period). Status pill: small rounded pill
with a dot and a word ("● Fresh", "● Delayed 3 days", "● Stale").

STATES (show where relevant): loading skeletons (grey bars, no spinners over old numbers), empty states with a
plain sentence ("AMIS publishes no garlic price for Multan. Pick another commodity or city."), error states with a
Retry button, and a yellow notice when data is not from today ("This is the latest price AMIS has published — from
28 Nov 2026, not today.").

NAVIGATION: top bar on desktop with the Zariya wordmark (Inter 700 "Zariya" + ذریعہ in Nastaliq, no logo icon) and
links: Dashboard, Explorer, Analytics, Compare, Forecasting, Assistant, Data health, Admin. On phone: wordmark plus
a menu button that opens a simple sheet with the same links. Footer: small data credits ("Wholesale prices: AMIS
Punjab · Retail prices: Pakistan Bureau of Statistics · Weather data by Open-Meteo.com (CC BY 4.0)").

FIRST SCREEN — DASHBOARD ("Today in the mandi"), PHONE 390 px. It must fit on one phone screen without scrolling,
like a Google Weather card:
1. Title "Today in the mandi" and a segmented control: Lahore | Faisalabad | Multan.
2. Hero card for the selected commodity:
   - top row: "Tomato" (600) with "Wholesale · Lahore AMIS mandi" in muted text below; on the right the Urdu name
     ٹماٹر large in Nastaliq.
   - the big price: "Rs 85.00" (48 px bold, tabular) + "per kg" small and muted.
   - provenance line right under it: "AMIS · 2 Dec 2026" + green pill "● Fresh".
   - change: "▲ +3.2 % since 25 Nov 2026" in green with the arrow.
   - divider, then "Next weeks (forecast)": a strip of 3 equal tiles in amber tones: "1 week · Rs 88", "2 weeks ·
     Rs 90", "4 weeks · Rs 84", each with a small range below ("Rs 80–96") and a tiny "Forecast" label. Under it a
     link "Forecast details →".
3. Below the hero (scroll is fine here): card "All commodities in Lahore" — a list of rows, each row: English name
   with the Urdu name under it on the left; price and "▲ +1.4 %" / "▼ −2.0 %" on the right. The selected row has a
   light blue tint. One row shows "No AMIS data" in muted text instead of a price. Small caption under the list:
   "Wholesale price per kg as published by AMIS Punjab. Change is against the price about a week earlier. How fresh
   is the data?" (last part is a link).
On desktop (1280 px): hero card on the left (60 %) and the commodity list on the right (40 %).
Also show a variant of the hero where the forecast is not available: the strip is replaced by a plain grey box
"Forecast not available — reason: the latest price is 12 days old, so no forecast is published."
```

---

## Part 2 — One prompt per screen (paste after the Dashboard)

### 2.1 Landing page

```
Using the same design system as the Dashboard, design the Zariya landing page (phone 390 px and desktop 1280 px).
Keep it small and honest: the data app is the product, not marketing.
- Hero: small label "Punjab wholesale prices", headline "Know today's wholesale rate — and where it is heading.",
  one-line subtext "Daily mandi prices for Lahore, Faisalabad and Multan, with the date and source on every number.",
  primary button "See today's prices" and a text link "How forecasts work".
- Beside the headline on desktop (below on phone): a static preview of the Dashboard price card (Tomato, Rs 85.00
  per kg, AMIS · 2 Dec 2026 · Fresh, forecast strip).
- Three plain feature cards in a row: "Every price has a date and a source" (Zariya never calls an old price
  today's price); "Forecasts, clearly marked" (expected weekly average 1, 2 and 4 weeks ahead, shown apart from
  real prices, with how wrong they have been before); "Lahore, Faisalabad, Multan" (vegetables, fruits, pulses and
  grains from the three mandis).
- Section "Where the data comes from": a simple table: Source | What | How often — AMIS Punjab | Wholesale mandi
  prices | Daily; Pakistan Bureau of Statistics (SPI) | Retail prices | Weekly; Open-Meteo | Weather (model input
  only) | Daily.
- Footer with the data credits. No illustrations, no photos, no testimonials, no pricing section.
```

### 2.2 Commodity Explorer

```
Using the same design system, design the "Commodity explorer" page (desktop 1280 px first, then phone 390 px).
Intro: "Price history of one commodity in one mandi: daily as published, or weekly and monthly averages."
- Controls row: a searchable commodity picker (shows English name + Urdu name in each option, grouped by
  Vegetables / Fruits / Pulses / Grains), a city segmented control (Lahore | Faisalabad | Multan).
- Header: "Onion · پیاز · Lahore", latest price "Rs 120.00 per kg", provenance line "AMIS · 2 Dec 2026 · ● Fresh".
- A grid of 8 small stat tiles (label on top, tabular number below, optional muted subline): Change 7 days
  "▲ +4.1 %", Change 30 days "▼ −6.3 %", Change 1 year "▲ +18.0 %", 30-day average "Rs 116.40", Lowest last year
  "Rs 62.00 · 14 Mar 2026", Highest last year "Rs 210.00 · 3 Oct 2026", Days with a price "87 %", Longest gap
  "9 days".
- Chart card: segmented controls "Daily | Weekly | Monthly" and "1 year | 3 years | All". A clean line chart in
  blue #1D5FAE with thin grey gridlines, y-axis in Rs/kg, gaps in the data shown as breaks in the line (never
  joined). Tooltip on hover with date, price and source. Under the chart, Our-World-in-Data style: "Source: AMIS
  Punjab, wholesale, Lahore. Last observation 2 Dec 2026. Gaps are days AMIS did not publish."
- Below: a compact table of recent observations: Date | Price (Rs/kg) | Min | Max | Source, tabular numbers,
  right-aligned.
- On phone the tiles become a 2-column grid and the chart is full width.
```

### 2.3 Price Analytics

```
Using the same design system, design the "Price analytics" page (desktop and phone).
Intro: "Trends with a moving average and year-on-year change, and the typical seasonal pattern."
- Same commodity picker and city segmented control as the Explorer.
- Segmented control "Trend frequency": Weekly (2 years) | Monthly (5 years).
- Chart card 1: "Trend with 4-week moving average": thin blue line for the period average and a thicker darker
  line for the moving average, legend above the chart, provenance caption under it.
- Card 2: "Year-on-year change": a small table or bar chart of the last 12 months, each value with an arrow and
  sign (▲ +12 %, ▼ −5 %).
- Chart card 3: "Seasonal pattern (100 = yearly average)": 12 vertical bars Jan–Dec around a dashed reference line
  at 100, bars above 100 in blue, below 100 in light grey-blue. Caption: "Based on 6 years of AMIS prices."
- Show the empty-state variant for card 3: "Not enough history for a seasonal pattern — needs at least 2 full
  years."
```

### 2.4 Market Comparison

```
Using the same design system, design the "Market comparison" page.
Intro: "Weekly wholesale averages side by side: one commodity across cities, or several commodities in one city."
- Segmented control "Compare": One commodity, several cities | One city, several commodities.
- Mode 1: a commodity picker and city checkboxes (Lahore, Faisalabad, Multan). Mode 2: a city picker and
  commodity checkboxes (with Urdu names).
- Chart card "Weekly average price, last 2 years": up to 3–5 lines, each a distinct muted color (blue, slate,
  teal-grey, plum) and a small direct label at the end of each line, not only a legend. Provenance caption.
- Below: a comparison table: City | Latest weekly avg | Week of | Change 4 weeks | Freshness pill.
- Empty state when fewer than two items are ticked: "Pick at least two to compare."
```

### 2.5 Forecasting

```
Using the same design system, design the "Forecasting" page (desktop and phone).
Intro: "Expected weekly average wholesale price 1, 2 and 4 weeks ahead, for each commodity and city."
- Commodity picker and city segmented control.
- Header: "Tomato · ٹماٹر · Lahore" and a line "Forecast made 2 Dec 2026 from prices up to 1 Dec 2026".
- Main chart card "Actual vs forecast (weekly average, Rs/kg)": the last 26 weeks of actual prices as a solid blue
  line; then the forecast for weeks +1, +2, +4 as a dashed amber line with a shaded amber band (the likely range)
  and amber dots. A thin vertical divider labelled "Today" separates actual from forecast. Legend: "Actual (AMIS)"
  and "Forecast (likely range)". Provenance caption below.
- Three forecast tiles in amber: "1 week ahead · Rs 88 · likely Rs 80–96", "2 weeks ahead · Rs 90 · likely
  Rs 79–101", "4 weeks ahead · Rs 84 · likely Rs 70–98".
- Card "How reliable is this forecast?": plain sentences, e.g. "Over the last 12 weeks this model was off by
  Rs 7 on average for 1 week ahead. A simple 'same as last week' guess was off by Rs 9." with a tiny two-bar
  comparison. Model name and version in muted small text ("Model: LightGBM v3, selected 5 Dec 2026").
- Card "All forecast series": compact table: Commodity (with Urdu) | City | 1 wk | 2 wk | 4 wk | Status. Status
  is a pill: "Available" (blue outline) or "Not published" with a reason in muted text ("latest price 12 days
  old").
- Show the unavailable state for the main area: grey box "Forecast not available — reason: …".
```

### 2.6 AI Market Analyst (chat)

```
Using the same design system, design the "AI market analyst" chat page (phone first, then desktop).
Intro: "Ask about prices, trends and forecasts in English or Urdu. Answers come only from Zariya's own data."
- Calm chat layout, no avatars with faces, no bubbly gradients. User messages: right-aligned, light blue tint
  #EAF1FA. Assistant messages: left-aligned white cards with a 1 px border.
- Starter suggestion chips when empty: "Tomato price in Lahore today", "Onion forecast for next 2 weeks in
  Multan", "Compare potato in all three cities", "لاہور میں پیاز کا ریٹ کیا ہے؟" (Urdu chip rendered in Nastaliq,
  right-to-left).
- Example assistant answer: a short paragraph, then a small embedded "price fact" box: "Tomato, Lahore — Rs 85.00
  per kg · AMIS · 2 Dec 2026 · ● Fresh", then a separate amber "Forecast" box for predicted values, so actual and
  predicted never look the same. At the bottom of the answer a muted "Sources used" row with small chips
  ("Latest price", "Forecast", "Data freshness").
- Example of an honest answer when data is old: a yellow notice inside the answer: "AMIS has not published a
  Multan garlic price since 20 Nov 2026, so this is not today's rate."
- Example Urdu answer rendered right-to-left in Nastaliq with numbers kept in tabular digits.
- Input bar fixed at the bottom: text field "Ask about a price, trend or forecast…", send button in primary
  blue, and a muted line under it: "The analyst can be wrong. Check the date and source on every number."
- Show a "thinking" state as a skeleton line with "Checking prices…", not a bouncing-dots animation.
```

### 2.7 Data Health

```
Using the same design system, design the "Data health" page (desktop first, compact and table-heavy but calm).
Intro: "How fresh each source is, what the collection jobs did recently, and which price series are behind."
- Section "Services": 3 small status cards in a row: Price database ● Up, Forecast service ● Up, AI analyst
  ● Down (red pill, with "Forecasts and chat fall back gracefully" muted text).
- Section "Sources": cards per source (AMIS Punjab, PBS SPI, Open-Meteo): last successful fetch "2 Dec 2026,
  07:41 PKT", publishing schedule "Daily", freshness pill (Fresh / Delayed / Stale / Source unavailable).
- Section "Price series": a filterable table with a toggle "Show only series that are behind": Commodity |
  Market | Price type (Wholesale/Retail) | Latest observation | Age (days) | Status pill. Sorted with stale first.
- Section "Recent collection runs": table: Started | Job | Status (Success / Partial / Failed pill) | Rows
  inserted | Rows rejected | Duration | Note (e.g. "time budget reached"). 
- Section "Weather": small card "Open-Meteo daily weather, last day loaded 1 Dec 2026, 3 cities", with the CC BY
  4.0 credit.
- Legend at the top explaining the pills in one line: Fresh = published within the expected time; Delayed = late;
  Stale = too old to call current.
```

### 2.8 Administration overview (read-only)

```
Using the same design system, design the read-only "Administration" overview page (desktop).
Intro: "A read-only overview. Catalog edits, source settings and user accounts are managed in Django Admin."
with a secondary button "Open Django Admin ↗".
- A row of 4 stat tiles: Commodities "45 · 43 active", Markets "3 · 3 cities", Wholesale prices "107,953 ·
  retail 12,400", Weather days "3,210 · 18 forecast runs".
- Card "Sources": table Source | Type | Base URL | Politeness delay | Active (yes/no pill) | Terms checked.
- Card "Model versions": table Model | Version | Trained on data up to | Error vs baseline | Status ("In
  production" blue pill, "Candidate", "Retired" grey). A note: "A model is promoted only when it beats the current
  one on the evaluation gate."
- Small "Signed in as staff" indicator in the top bar and a lock icon on the nav item. Show the anonymous variant:
  "Sign in as staff to see the administration overview."
```

### 2.9 Not found + shared states sheet

```
Using the same design system, design:
1. A 404 page: "This page does not exist" with a link "Go to today's prices". Plain, no illustration.
2. A component sheet on one canvas showing: buttons (primary, secondary, text link, disabled), segmented control,
   commodity picker open with English + Urdu options, status pills (Fresh, Delayed 3 days, Stale, Source
   unavailable, No data), change indicators (▲ +3.2 % green, ▼ −1.8 % red, — 0.0 % grey), price hero, forecast
   tile, provenance caption, yellow "not today" notice, grey "forecast not available" box, loading skeleton card,
   empty state, error state with Retry, and a "DEMO DATA" badge (outlined, used only where data is demo).
```

---

## After Stitch

Export the screens (or Figma/HTML) and share them; they will be mapped onto the existing React pages in
`frontend/src/pages/`, keeping the tokens in `DESIGN-BRIEF.md`.
