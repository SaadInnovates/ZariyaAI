"""KP Food Management Information System - essential commodity prices (P1 / future KP scope).

Verified (Sprint 1 audit, 2026-11-27): the public page
https://fmis.kp.gov.pk/kp_essential_commodities_price loads its table from the JSON endpoint
below (DataTables server-side protocol, POST) with filters district_id, item_id, date_from,
date_to. Rows: district_name, item_name, avg_wholesale, avg_retail, entry_date.
Earliest observed entry_date: 2025-06-05.
"""

from __future__ import annotations

from datetime import date

from pipelines.ingestion.http import HttpResult, PoliteHttpClient

ADAPTER_VERSION = "kp_fmis-0.1.0"
SOURCE_CODE = "kp_fmis"
PAGE_URL = "https://fmis.kp.gov.pk/kp_essential_commodities_price"
DATA_URL = "https://fmis.kp.gov.pk/datatable_kp_prices"


def query(http: PoliteHttpClient, *, item_id: str = "", district_id: str = "", date_from: date,
          date_to: date, start: int = 0, length: int = 100, newest_first: bool = True) -> HttpResult:
    """One page of results, exactly as the public page requests it."""
    data = {
        "draw": "1", "start": str(start), "length": str(length),
        "order[0][column]": "5", "order[0][dir]": "desc" if newest_first else "asc",
        "search[value]": "", "district_id": district_id, "item_id": item_id,
        "date_from": date_from.isoformat(), "date_to": date_to.isoformat(),
    }
    return http.post(DATA_URL, data=data, headers={"X-Requested-With": "XMLHttpRequest", "Referer": PAGE_URL})
