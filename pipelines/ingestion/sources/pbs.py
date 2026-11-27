"""PBS (Pakistan Bureau of Statistics) weekly SPI annex - parsing.

Verified (Sprint 1 audit, 2026-11-27): the price-statistics page links only the *latest*
weekly files, e.g. `Annex_12.11.2026.xlsx`. Sheet "Appendix-A" holds "CONSUMER PRICES"
(retail) for 17 cities, stacked in blocks of up to 7 cities. Each block has:
  - a header row with city labels like "Lahore (05)" (each spanning MIN/AVG/MAX columns),
  - a row of MIN / AVG / MAX labels,
  - a "PRICES ON DD-MM-YYYY" row,
  - item rows: serial number, description, unit, then three values per city.
Columns that are not numbered cities (e.g. "National Average") are ignored here.
Values are kept as published; zeros are NOT converted - data-quality rules decide later.
"""

from __future__ import annotations

import io
import re
from datetime import date

import pandas as pd

ADAPTER_VERSION = "pbs-0.1.1"
SOURCE_CODE = "pbs"
PRICE_PAGE_URL = "https://www.pbs.gov.pk/price-statistics/"

_DATE_RE = re.compile(r"PRICES ON\s*(\d{2})-(\d{2})-(\d{4})", re.I)
_CITY_RE = re.compile(r"^\s*([A-Za-z .\-]+?)\s*\((\d+)\)\s*$")
_COLUMNS = ["item", "unit", "city", "city_code", "min_price", "avg_price", "max_price"]


class PbsParseError(ValueError):
    pass


def _is_city_header(row: pd.Series) -> bool:
    return sum(bool(_CITY_RE.match(str(c))) for c in row.tolist() if pd.notna(c)) >= 1


def parse_spi_appendix_a(xlsx: bytes) -> tuple[date, pd.DataFrame]:
    """Return (price_date, long table with columns item, unit, city, city_code, min/avg/max_price)."""
    raw = pd.read_excel(io.BytesIO(xlsx), sheet_name="Appendix-A", header=None, dtype=object)
    header_rows = [i for i in range(len(raw)) if _is_city_header(raw.iloc[i])]
    if not header_rows:
        raise PbsParseError("no city header rows found in Appendix-A")

    dates: set[date] = set()
    for i in range(len(raw)):
        joined = " ".join(str(c) for c in raw.iloc[i].tolist() if pd.notna(c))
        m = _DATE_RE.search(joined)
        if m:
            dates.add(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
    if len(dates) != 1:
        raise PbsParseError(f"expected exactly one 'PRICES ON' date, found {sorted(dates)}")
    price_date = dates.pop()

    records: list[dict] = []
    for b, h in enumerate(header_rows):
        end = header_rows[b + 1] if b + 1 < len(header_rows) else len(raw)
        label_row = h + 1
        labels = [str(x).strip().upper() if pd.notna(x) else "" for x in raw.iloc[label_row].tolist()]
        col_map: dict[int, tuple[str, str, str]] = {}
        city: tuple[str, str] | None = None
        for j, label in enumerate(labels):
            above = raw.iat[h, j]
            if pd.notna(above):
                m = _CITY_RE.match(str(above))
                city = (m.group(1).strip(), m.group(2)) if m else None
            if city and label in ("MIN", "AVG", "MAX"):
                col_map[j] = (city[0], city[1], label)
        for i in range(label_row + 1, end):
            row = raw.iloc[i]
            sl, item, unit = row.iloc[0], row.iloc[1], row.iloc[2]
            if pd.isna(item) or not str(sl).strip().isdigit():
                continue
            per_city: dict[tuple[str, str], dict[str, float | None]] = {}
            for j, (name, code, kind) in col_map.items():
                val = pd.to_numeric(row.iloc[j], errors="coerce")
                per_city.setdefault((name, code), {})[kind] = None if pd.isna(val) else float(val)
            for (name, code), vals in per_city.items():
                records.append({
                    "item": re.sub(r"\s+", " ", str(item)).strip(),
                    "unit": None if pd.isna(unit) else str(unit).strip(),
                    "city": name,
                    "city_code": code,
                    "min_price": vals.get("MIN"),
                    "avg_price": vals.get("AVG"),
                    "max_price": vals.get("MAX"),
                })
    return price_date, pd.DataFrame(records, columns=_COLUMNS)
