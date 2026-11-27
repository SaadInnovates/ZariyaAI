"""Open-Meteo Historical Weather API (P1 weather features).

Verified (Sprint 1 audit, 2026-11-27): no key needed for the free tier; terms state the free API
is for NON-COMMERCIAL use only (< 10,000 calls/day, 5,000/hour, 600/minute) and data are
licensed CC BY 4.0 (attribution required). Commercial use needs a paid plan.
"""

from __future__ import annotations

from datetime import date

from pipelines.ingestion.http import HttpResult, PoliteHttpClient

ADAPTER_VERSION = "open_meteo-0.1.0"
SOURCE_CODE = "open_meteo"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DEFAULT_DAILY = ("temperature_2m_max", "temperature_2m_min", "precipitation_sum")

# City-centre coordinates (approximate; refined to mandi locations later if needed)
CITY_COORDS = {
    "Lahore": (31.5497, 74.3436),
    "Faisalabad": (31.4504, 73.1350),
    "Multan": (30.1575, 71.5249),
}


def fetch_daily(http: PoliteHttpClient, lat: float, lon: float, start: date, end: date,
                variables: tuple[str, ...] = DEFAULT_DAILY) -> HttpResult:
    return http.get(ARCHIVE_URL, params={
        "latitude": lat, "longitude": lon, "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": ",".join(variables), "timezone": "Asia/Karachi",
    })
