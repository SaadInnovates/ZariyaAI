"""Open-Meteo Historical Weather API (weather features, ADR-0013).

Terms (checked 2026-11-27, Sprint 1 audit): no key needed; the free API is for NON-COMMERCIAL use only
(< 10,000 calls/day, 5,000/hour, 600/minute); data licensed CC BY 4.0 - attribution required
("Weather data by Open-Meteo.com (CC BY 4.0)"). Commercial use needs a paid plan.

robots.txt on the API hosts says `Disallow: /` while the terms offer the API for programmatic use. The owner
approved a documented per-source exemption for this non-commercial semester project (ADR-0013, 2026-12-02):
`weather_http_client()` is the ONLY place in the code base that turns the robots check off, and only for this
source. Every other politeness rule still applies (User-Agent, >= 5 s between requests, retries with backoff).

Response format verified live on 2026-12-02 (Lahore, 15 days): JSON with `daily.time` (ISO dates, local
time zone) plus one list per variable; `daily_units` gives °C / mm. Values for days not yet available are null.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

import pandas as pd

from pipelines.ingestion.http import HttpResult, PoliteHttpClient

ADAPTER_VERSION = "open_meteo-0.2.0"
SOURCE_CODE = "open_meteo"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0)"
TIMEZONE = "Asia/Karachi"

# Open-Meteo variable -> our column name, and the unit the response must declare for it.
VARIABLES: dict[str, tuple[str, str]] = {
    "temperature_2m_max": ("temp_max_c", "°C"),
    "temperature_2m_min": ("temp_min_c", "°C"),
    "temperature_2m_mean": ("temp_mean_c", "°C"),
    "precipitation_sum": ("precipitation_mm", "mm"),
}
DEFAULT_DAILY = tuple(VARIABLES)
COLUMNS = ["weather_date", *(col for col, _ in VARIABLES.values())]

# Sprint 1 audit only (notebook 01). Ingestion reads coordinates from the City table (database-driven).
CITY_COORDS = {
    "Lahore": (31.5497, 74.3436),
    "Faisalabad": (31.4504, 73.1350),
    "Multan": (30.1575, 71.5249),
}


class OpenMeteoParseError(ValueError):
    """The payload is not the documented daily-archive JSON (or declares unexpected units)."""


@dataclass(frozen=True)
class ParsedDaily:
    rows: pd.DataFrame          # one row per date with at least one value; columns = COLUMNS
    empty_days: int             # dates where every variable was null (not available yet)
    meta: dict                  # latitude/longitude/elevation/timezone the API actually used


def weather_http_client() -> PoliteHttpClient:
    """Polite client for Open-Meteo with the robots.txt exemption of ADR-0013 (this source only)."""
    return PoliteHttpClient(respect_robots=False)


def fetch_daily(http: PoliteHttpClient, lat: float, lon: float, start: date, end: date,
                variables: tuple[str, ...] = DEFAULT_DAILY) -> HttpResult:
    return http.get(ARCHIVE_URL, params={
        "latitude": lat, "longitude": lon, "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": ",".join(variables), "timezone": TIMEZONE,
    })


def parse_daily(content: bytes | str) -> ParsedDaily:
    """Parse a daily-archive response into one row per date (°C, mm). Nulls stay missing - never filled."""
    try:
        doc = json.loads(content)
    except (TypeError, ValueError) as exc:
        raise OpenMeteoParseError(f"not JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise OpenMeteoParseError("JSON root is not an object")
    if doc.get("error"):
        raise OpenMeteoParseError(f"API error: {doc.get('reason', doc)}")
    daily, units = doc.get("daily"), doc.get("daily_units") or {}
    if not isinstance(daily, dict) or "time" not in daily:
        raise OpenMeteoParseError("missing 'daily.time'")
    n = len(daily["time"])
    data: dict[str, list] = {"weather_date": [date.fromisoformat(t) for t in daily["time"]]}
    for var, (col, unit) in VARIABLES.items():
        if var not in daily:
            data[col] = [None] * n
            continue
        if len(daily[var]) != n:
            raise OpenMeteoParseError(f"'{var}' has {len(daily[var])} values for {n} dates")
        if units.get(var) not in (None, unit):
            raise OpenMeteoParseError(f"'{var}' unit is {units.get(var)!r}, expected {unit!r}")
        data[col] = daily[var]
    df = pd.DataFrame(data, columns=COLUMNS)
    values = df.drop(columns="weather_date")
    has_value = values.notna().any(axis=1)
    meta = {k: doc.get(k) for k in ("latitude", "longitude", "elevation", "timezone")}
    return ParsedDaily(rows=df[has_value].reset_index(drop=True), empty_days=int((~has_value).sum()), meta=meta)
