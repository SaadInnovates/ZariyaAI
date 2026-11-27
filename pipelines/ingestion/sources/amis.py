"""AMIS (Agriculture Marketing Information Service, Punjab) - fetching and parsing.

Verified behaviour (Sprint 1 audit, 2026-11-27 - see docs/DATA_SOURCES.md):
- Site is ASP.NET WebForms served over plain HTTP (HTTPS port does not speak TLS).
- `ViewPrices.aspx?searchType=1&commodityId=<city_id>` lists every commodity for one city;
  `ViewPrices.aspx?searchType=0&commodityId=<commodity_id>` lists every market for one commodity.
  (The query parameter is called `commodityId` in both cases.)
- A past date is selected exactly like a browser does: fill the "Enter date to select old
  prices" box (MM/DD/YYYY) and press "Show prices" (a normal form POST).
- The grid header shows "Dated:DD-MM-YYYY"; columns Min, Max, FQP, Quantity.
- Page note: "All Prices are in Rs/100Kg specified otherwise"; "1 Quintal = 100 Kg".
  Exceptions are written in the commodity name, e.g. "Banana(DOZEN)", "Kinnow (100Pcs)".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd
from bs4 import BeautifulSoup

from pipelines.ingestion.http import HttpResult, PoliteHttpClient

ADAPTER_VERSION = "amis-0.1.0"
SOURCE_CODE = "amis"
BASE_URL = "http://www.amis.pk"
VIEW_URL = f"{BASE_URL}/ViewPrices.aspx"
BROWSE_URL = f"{BASE_URL}/BrowsePrices.aspx"

SEARCH_BY_COMMODITY = 0
SEARCH_BY_CITY = 1

GRID_ID = "ctl00_cphPage_Grd"
DATE_FIELD = "ctl00$cphPage$DateTextBox"
SUBMIT_FIELD = "ctl00$cphPage$ReminderButton"
SUBMIT_VALUE = "Show prices"
DEFAULT_UNIT_NOTE = "Rs/100Kg"

_DATED_RE = re.compile(r"Dated:\s*(\d{2})-(\d{2})-(\d{4})")
_ROW_NO_RE = re.compile(r"^\s*(\d+)\s*(?:&nbsp;?|\xa0)?\s*(.*)$")


class AmisParseError(ValueError):
    pass


class AmisDateMismatch(AmisParseError):
    """The page shows a different date than the one requested - never relabel it."""


@dataclass(frozen=True)
class AmisPage:
    result: HttpResult
    search_type: int
    entity_id: int
    requested_date: date | None


class AmisClient:
    """Fetches AMIS pages through the polite client. Two requests per new (view, id):
    one GET for the form state, then one POST per date (the form state is reused)."""

    def __init__(self, http: PoliteHttpClient) -> None:
        self.http = http
        self._form_state: dict[tuple[int, int], dict[str, str]] = {}

    @staticmethod
    def view_url(search_type: int, entity_id: int) -> str:
        return f"{VIEW_URL}?searchType={search_type}&commodityId={entity_id}"

    def fetch_listing(self, search_type: int) -> HttpResult:
        return self.http.get(BROWSE_URL, params={"searchType": search_type})

    def fetch_prices(self, search_type: int, entity_id: int, on_date: date | None = None) -> AmisPage:
        """Fetch the price grid for a city or commodity. `on_date=None` returns the site's current day."""
        url = self.view_url(search_type, entity_id)
        if on_date is None:
            return AmisPage(self.http.get(url), search_type, entity_id, None)
        state = self._form_state.get((search_type, entity_id))
        if state is None:
            first = self.http.get(url)
            state = extract_hidden_fields(first.text)
            self._form_state[(search_type, entity_id)] = state
        data = dict(state)
        data[DATE_FIELD] = on_date.strftime("%m/%d/%Y")
        data[SUBMIT_FIELD] = SUBMIT_VALUE
        result = self.http.post(url, data=data, headers={"Referer": url})
        if not result.ok:
            # form state may have expired - drop it so the next call refreshes it
            self._form_state.pop((search_type, entity_id), None)
        return AmisPage(result, search_type, entity_id, on_date)


# ---------------------------------------------------------------------- parsing
def extract_hidden_fields(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "lxml")
    return {i["name"]: i.get("value", "") for i in soup.find_all("input", type="hidden") if i.get("name")}


def _to_number(text: str) -> float | None:
    t = text.replace(",", "").strip()
    if t in ("", "-", "N.A.", "NA"):
        return None
    try:
        return float(t)
    except ValueError as exc:
        raise AmisParseError(f"unexpected numeric value {text!r}") from exc


def parse_price_grid(html: str, *, expected_date: date | None = None) -> tuple[date, pd.DataFrame]:
    """Parse the price grid of a ViewPrices page.

    Returns (dated, rows) where rows has columns:
    category, row_no, name, min_price, max_price, fqp, quantity_raw.
    Missing values published as '-' become None (never filled in).
    """
    soup = BeautifulSoup(html, "lxml")
    grid = soup.find(id=GRID_ID)
    if grid is None:
        raise AmisParseError("price grid not found")
    m = _DATED_RE.search(grid.get_text(" ", strip=True))
    if not m:
        raise AmisParseError("'Dated:' header not found in grid")
    dated = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    if expected_date is not None and dated != expected_date:
        raise AmisDateMismatch(f"requested {expected_date}, page shows {dated}")

    records = []
    category: str | None = None
    for tr in grid.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if not cells or cells[0].startswith("Dated:"):
            continue
        if len(cells) == 1:
            category = cells[0] or category
            continue
        if len(cells) < 6:
            raise AmisParseError(f"unexpected row shape: {cells}")
        rm = _ROW_NO_RE.match(cells[0].replace("&nbsp", " "))
        if not rm:
            raise AmisParseError(f"cannot parse row label {cells[0]!r}")
        records.append({
            "category": category,
            "row_no": int(rm.group(1)),
            "name": re.sub(r"\s+", " ", rm.group(2)).strip(),
            "min_price": _to_number(cells[2]),
            "max_price": _to_number(cells[3]),
            "fqp": _to_number(cells[4]),
            "quantity_raw": None if cells[5].strip() in ("", "-") else cells[5].strip(),
        })
    df = pd.DataFrame.from_records(
        records, columns=["category", "row_no", "name", "min_price", "max_price", "fqp", "quantity_raw"]
    )
    return dated, df


def parse_unit_note(html: str) -> str | None:
    """Return the page's unit statement (e.g. 'All Prices are in Rs/100Kg specified otherwise')."""
    text = BeautifulSoup(html, "lxml").get_text(" ", strip=True)
    m = re.search(r"All Prices are in [^\]]+", text)
    return m.group(0).strip() if m else None


def parse_listing(html: str) -> pd.DataFrame:
    """Parse BrowsePrices.aspx into (name, search_type, entity_id)."""
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for a in soup.find_all("a", href=True):
        m = re.search(r"ViewPrices\.aspx\?searchType=(\d+)&(?:amp;)?commodityId=(\d+)", a["href"])
        name = a.get_text(" ", strip=True)
        if m and name:
            rows.append({"name": re.sub(r"\s+", " ", name), "search_type": int(m.group(1)),
                         "entity_id": int(m.group(2))})
    return pd.DataFrame(rows, columns=["name", "search_type", "entity_id"]).drop_duplicates().reset_index(drop=True)


def unit_from_name(name: str) -> str:
    """Infer the published unit from a commodity name; default is Rs/100Kg (page note)."""
    n = name.lower().replace(" ", "")
    if "(dozen)" in n:
        return "Rs/dozen"
    if "(100pcs)" in n:
        return "Rs/100pcs"
    return DEFAULT_UNIT_NOTE


def raw_request_meta(page: AmisPage) -> dict:
    """Request description stored in the raw-zone sidecar (form state values are omitted)."""
    r = page.result
    return {
        "method": r.method,
        "url": r.request_url,
        "search_type": page.search_type,
        "entity_id": page.entity_id,
        "requested_date": page.requested_date.isoformat() if page.requested_date else None,
        "form_keys": r.form_keys,
    }


def raw_response_meta(result: HttpResult) -> dict:
    return {"status": result.status_code, "final_url": result.final_url, "headers": result.headers,
            "elapsed_seconds": result.elapsed_seconds, "attempts": result.attempts,
            "fetched_at_utc": result.fetched_at.isoformat()}


def parse_dated_header(text: str) -> date | None:
    m = _DATED_RE.search(text)
    return datetime.strptime("-".join(m.groups()), "%d-%m-%Y").date() if m else None
