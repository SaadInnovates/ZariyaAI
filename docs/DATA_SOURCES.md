# Data Sources — Research & Verification

Status: **Sprint 1 — all five sources inspected on 2026-11-27 (PKT)**; the multi-year coverage profile in §4 is
verified from the owner's full run of `01_source_audit.ipynb` (run `20261127T093418Z`). Findings marked
*(smoke run)* came from Claude's earlier reduced test run and are superseded by §4.

## 1. Summary

| # | Source | Price type | Frequency (observed) | History (observed) | Access | Decision |
|---|---|---|---|---|---|---|
| S1 | **AMIS** (amis.pk) | **Wholesale** mandi: Min / Max / FQP (Rs per 100 kg by default) | Daily; cities submit during the day | Back to **2008-01-15** for Lahore & Faisalabad tomato (spot checks) | HTML form (ASP.NET), **HTTP only** | ✅ **Verified usable — MVP primary source** (with limits below) |
| S2 | **PBS** weekly SPI | **Retail** (consumer) Min / Avg / Max per city | Weekly (file for week ended 12-11-2026 was the latest on 27-11) | Only the latest week + latest month linked | Excel downloads | ✅ **Usable with limits — supplementary retail series; the only Punjab chicken source found** |
| S3 | Qeemat Punjab (DG Industries) | — | — | — | Mobile app only; web page has no price data | ❌ **Not usable** (web) |
| S4 | **KP FMIS** | Average wholesale **and** retail per KP district | Daily | Since **2025-06-05** | Public JSON endpoint behind the page's table | 🟡 **Usable, out of MVP scope** (KP expansion, P1/P2) |
| S5 | **Open-Meteo** archive | Weather | Daily | 2008 returned | REST API, no key (free tier) | ✅ **Used for weather features** under a documented exemption (ADR-0013, owner 2026-12-02): non-commercial, CC BY 4.0 attribution |

## 2. Audit checklist (applied to every source)

A1 data available · A2 price types · A3 units · A4 frequency · A5 history · A6 access method · A7 terms/robots ·
A8 restrictions · A9 stability · A10 quality notes · A11 decision · A12 freshness thresholds · A13 limitations.

Ethics guardrails (always): honour robots.txt and terms; descriptive User-Agent (`ZariyaBot/0.1 (research
prototype)`); ≥ 5 s between requests per host; no authentication bypass, CAPTCHA solving, IP rotation or
header spoofing; keep raw copies; attribute the source in the UI and API.

## 3. Findings

### S1 — AMIS (Agriculture Marketing Information Service, Directorate of Agriculture (E&M) Punjab)
- **Checked:** 2026-11-27 (PKT 00:30–01:20). **Evidence:** raw pages in `data/raw/amis/2026/11/26/`
  (UTC date folders) + scratch exploration; parser tests in `pipelines/tests/test_amis_parser.py`.
- **A1 Data:** 136 commodities (Grains, Vegetables, Fruits) × 143 cities/markets. **No chicken, eggs or meat.**
  Target names: `Tomato` (id 26), `Onion` (23), `Potato Fresh` (21) / `Potato Store` (22), `Wheat` (1),
  `Rice (IRRI)` (4), `Rice Basmati Super (New)` (3), `Sugar` (7). City ids: Lahore 1, Faisalabad 2, Multan 7
  (also Lahore (Singhpura) 110, MultanRoadLahore 109, KatchaLahore 111).
- **A2 Price types:** page title "Auction/Wholesale Price List of Agricultural Commodities … at Wholesale
  Market/Mandi". Columns **Min, Max, FQP, Quantity**. "FQP" is not expanded on the page (often read as "Fair
  Quality Price" — not verified). The meaning and unit of *Quantity* are not stated; it is mostly empty.
- **A3 Units:** page note "All Prices are in Rs/100Kg specified otherwise" and "1 Quintal = 100 Kg".
  Exceptions are written in the name: `Banana(DOZEN)`, `…(100Pcs)` (citrus etc.).
- **A4 Frequency:** daily grid per date. Rates are entered by market committees during the day
  (`RateStatistics.aspx` showed only Sheikhupura at 00:49 on 27-11). Both recent days probed (Wed 25, Thu 26 Nov)
  had data *(smoke run)*. The full weekday pattern (Fridays/holidays) comes from the 14-day cadence table in notebook 01.
- **A5 History:** the "Enter date to select old prices" form returns past dates. Spot checks of the commodity
  view for tomato: 2008-01-15 (42 markets incl. Lahore 1850, Faisalabad 2000 FQP), 2014-01-15 (53 markets,
  Multan present), 2020-01-15 (91), 2025-11-26 (96). Coverage differs by commodity and city: on the probes,
  **Lahore had no Wheat, Sugar or Rice (IRRI) values and Multan no Wheat** *(smoke run)*. The yearly profile
  comes from notebook 01.
- **A6 Access:** `http://www.amis.pk/ViewPrices.aspx?searchType=1&commodityId=<cityId>` (city view: all
  commodities for one city) or `searchType=0&commodityId=<commodityId>` (commodity view: all markets). A past
  date = form POST with `DateTextBox=MM/DD/YYYY` + "Show prices", the same request a browser sends.
  **HTTPS does not work**: port 443 does not speak TLS (`WRONG_VERSION_NUMBER`). HTTP only. The chart page is an
  SSRS ReportViewer and is not needed.
- **A7 Terms / robots:** **no robots.txt** (HTTP 404 → no stated crawl rules). No terms-of-use page found.
  Footer: "Copyright © 2006-2026 Agriculture Marketing Information Service(AMIS) … All rights reserved."
- **A8 Restrictions:** none observed (no login, CAPTCHA or rate-limit responses). One malformed POST during
  exploration returned HTTP 500; no repeats.
- **A9 Stability:** legacy ASP.NET site; form field names are hard-coded in the adapter and covered by tests.
  A layout change would fail loudly (parse errors), not silently.
- **A10 Quality:** missing values are published as "-" and stay missing. Some rows have Min = Max = FQP
  (single quote). Late entries mean the same date can change during the day, so we need re-fetch and revision
  tracking.
- **A11 Decision:** **verified usable — primary MVP wholesale source**, collected politely (≥ 5 s spacing,
  off-peak, descriptive User-Agent) with clear attribution. **Open legal point:** "All rights reserved" with no
  stated reuse terms → recommend the project owner writes to AMIS / Directorate of Agriculture (E&M) Punjab
  before any public or commercial launch (see PROGRESS open decisions).
- **A12 Freshness (proposed, confirm from cadence table):** expected interval 1 day; *Delayed* if no new date
  after 2 days; *Stale* after 4 days; *Source unavailable* after 3 consecutive failed fetches.
- **A13 Limitations:** HTTP only (no transport security; integrity via stored SHA-256); one request per
  city × date (backfill volume below); intraday updates; patchy coverage for some commodity × city pairs; no
  poultry.
- **Backfill volume estimate:** city view, 3 cities × ~6,900 days (2008-01-01 → today) ≈ 20,700 requests ≈ 29 h
  at 5 s spacing; ≈ 30 KB per page gzip-compressed ≈ 0.6 GB raw. Plan in SPRINT_PLAN (Sprint 2).

### S2 — PBS (Pakistan Bureau of Statistics), Sensitive Price Indicator
- **Checked:** 2026-11-27. **Evidence:** `data/raw/pbs/…` (price page, `Annex_12.11.2026.xlsx`,
  `SPI-Monthly-Prices-Annex-10.xlsx`); parser tests in `pipelines/tests/test_pbs_parser.py`.
- **A1/A2:** weekly Annex "Appendix-A — CONSUMER PRICES" (**retail**) for 17 cities incl. Lahore (05),
  Faisalabad (06), Multan (08), with MIN/AVG/MAX. Items include Tomatoes, Onions, Potatoes, Wheat Flour Bag,
  Rice Basmati Broken, Rice IRRI-6/9, Sugar Refined, **Chicken Farm Broiler (Live)**. A monthly-average
  file is also linked.
- **A3 Units:** per item ("1 Kg", "20 Kg" wheat-flour bag, "1 Dozen" eggs).
- **A4 Frequency:** weekly (Thursday "PRICES ON" date; file Last-Modified Fri 13-11-2026 07:47 GMT). On 27-11 the
  latest linked week was still 12-11 → publication can lag about two weeks.
- **A5 History:** only the latest weekly and monthly files are linked; no archive found on the page. The
  `dssi.data.gov.pk` portal is a JavaScript app (not explored). We do not guess old file URLs.
- **A6 Access:** direct Excel downloads. **A7:** robots.txt allows all (`Disallow:` empty).
- **A10 Quality:** zeros appear where an item isn't available (e.g. Lahore Rice IRRI 0/0/0) → treat as missing in
  validation, flagged, never as a price.
- **A11 Decision:** **usable with limits** — supplementary **retail** series (never merged with AMIS
  wholesale), and the only Punjab **chicken** source found. History starts accumulating from now on, so chicken
  forecasting is **not feasible within the MVP** (only a few weekly points by Day 18) unless an official
  archive is found.
- **A12 Freshness (proposed):** expected 7 days; *Delayed* after 14 days; *Stale* after 21 days.

### S3 — Qeemat Punjab (Directorate General of Industries, Punjab)
- **Checked:** 2026-11-27. `https://doi.punjab.gov.pk/prices` is an information page (Drupal) describing the
  Price Magistrate and **Qeemat Punjab mobile app**; no price tables on the web page. robots.txt returns 403
  (treated as "no rules"; irrelevant since there is no data).
- **A11 Decision:** **not usable** via the web. Reverse-engineering the mobile app is out of bounds.

### S4 — KP Food Management Information System
- **Checked:** 2026-11-27. The page's table loads from `POST https://fmis.kp.gov.pk/datatable_kp_prices`
  (DataTables JSON; filters district, item, date range). Fields: district, item, **avg_wholesale**,
  **avg_retail**, entry_date. 16 items incl. Chicken Live Broiler, Tomato, Onion, Red Potato, Sugar, Wheat 40Kg.
- **History:** earliest entry 2025-06-05; ~11.8k tomato records. Daily. robots.txt 404 (no rules).
- **A11 Decision:** **usable, out of MVP scope** (Khyber Pakhtunkhwa). Good candidate for regional expansion.

### S5 — Open-Meteo Historical Weather API
- **Checked:** 2026-11-27. A manual exploratory call returned daily weather for Lahore 2008-01-01..03 (no key).
- **Terms:** free API **non-commercial only**, < 10,000 calls/day (5,000/hour, 600/minute), data **CC BY 4.0**
  (attribution required); commercial use needs a paid plan.
- **robots.txt:** `archive-api.open-meteo.com` and `api.open-meteo.com` both serve `User-agent: * / Disallow: /`
  (the main site allows all). The notebook therefore **skips** Open-Meteo.
- **A11 Decision (2026-12-02, owner): use it** under a documented per-source exemption — the API's own terms offer it
  for programmatic non-commercial use, and Zariya is a non-commercial semester project (ADR-0013). Conditions:
  attribution "Weather data by Open-Meteo.com (CC BY 4.0)"; non-commercial only (paid plan or removal if that
  changes); ≤ ~60 requests for the 2008→today backfill and 3 per daily update; robots check disabled for this source
  only (`open_meteo.weather_http_client()`).
- **Live check 2026-12-02:** Lahore, 18 Nov → 2 Dec 2026: HTTP 200, JSON, `daily.time` + one list per variable,
  units °C / mm, timezone Asia/Karachi; values present through the current day (today's is incomplete, so ingestion
  stores up to yesterday and re-checks the last 14 days daily).

## 4. Coverage profile (from `01_source_audit.ipynb`, full run by owner — VERIFIED)

Run `20261127T093418Z` (status success, 894 s, 174 requests all HTTP 200, 147 new raw files, 0 AMIS page errors,
all 7 AMIS target names found). Outputs: `artifacts/notebook_runs/01_source_audit/20261127T093418Z/`.
Probe design: 15 Jan + 15 Jul of every year 2008–2026 (38 dates) + every day 2026-11-13 → 2026-11-26.

**Share of probe dates with a published AMIS wholesale price**

| Commodity | Faisalabad | Lahore | Multan | Notes |
|---|---|---|---|---|
| Tomato | 1.00 | 1.00 | 1.00 | every year since 2008 |
| Onion | 1.00 | 0.97 | 1.00 | |
| Potato Fresh | 0.88 | 0.94 | 0.87 | seasonal gaps (e.g. 2023 probes) |
| Rice Basmati Super (New) | 0.81 | 0.97 | 0.77 | |
| Sugar | 0.81 | 0.76 | 0.77 | **Lahore: no values on any probe 2023–2026** |
| Rice (IRRI) | 0.81 | **0.00** | 0.74 | not published for Lahore |
| Wheat | 0.81 | **0.09** | 0.58 | Lahore only on 2 probes (2016, 2020) |

- **2012:** both probe dates returned an *empty* grid (correct "Dated" header, zero rows) for all three cities →
  possible archive gap; the backfill will measure its extent. Not treated as an error, never filled in.
- Multan's earliest probe with data is 2008-07-15 (Jan 2008 empty).
- **Cadence (last 14 days):** data on **every day including Fridays and Sundays** for all three cities.
  Multan published far fewer rows on Fridays (43–46 vs ~80) → partial Friday reporting. Confirms the AMIS
  thresholds: expected 1 day, delayed after 2, stale after 4.
- **PBS** (prices on 2026-11-12): all 8 target items present for the 3 cities; Lahore Rice IRRI = 0 (not available).
- Open-Meteo skipped (robots.txt `Disallow: /`); KP FMIS and Qeemat Punjab as in §3.

**Proposed MVP forecast candidates** (final choice after backfill phase A, Sprint 3): tomato, onion, potato and
basmati super for all three cities; sugar and rice IRRI for Faisalabad and Multan; wheat for Faisalabad (Multan
if the backfill shows enough seasonal continuity). Lahore wheat, Lahore rice IRRI and recent Lahore sugar are
history-only/unavailable. Chicken: PBS retail display only.

### 4b. Coverage after the full backfill (notebooks 02/03, runs `20261130T150003Z` / `20261130T150047Z`)

- **Loaded:** 10,407 AMIS city-view pages (0 failed) → **50,846 observations, 43 series**. Every calendar day
  2019-01-01 → 2026-11-30; **weekly samples (Wednesdays) for 2008–2018** (ADR-0011), so coverage ratios measured
  from 2008 (~0.29–0.44 of calendar days) understate the daily coverage since 2019.
- **Empty pages:** 1,082 pages had no target prices — mostly **Sundays (661)** and **Eid** periods; 291 dates are empty
  for all three cities. **2012 is empty** in the archive (confirms the probe finding). Gaps are kept as gaps.
- **Series limits:** Lahore wheat only 258 points (2015–2020) → history only; Lahore sugar ends **2022-07-20**; no
  Lahore rice IRRI; Multan basmati ends 2026-08-08 and Multan wheat 2026-08-02 (likely seasonal — re-check in Sprint 3).
- **Quality (notebook 03):** 0 duplicates on the natural key; 50,820 valid, 3 suspect; 1,650 large day-to-day jumps
  flagged (not removed) — many coincide with gaps (weekly→daily switch in 2019, Sundays, Eid); reviewed in Sprint 3.
  231 source names unmapped = AMIS/PBS items outside the 11-commodity catalog (expected).

## 5. MVP source decision

**Proposed in ADR-0008** — AMIS = primary wholesale source; PBS SPI = supplementary retail source including
chicken; KP FMIS and Open-Meteo = P1; Qeemat Punjab = not usable. Final after the full notebook run.
