"""Open-Meteo daily-archive parser. Payloads are SYNTHETIC (same structure as the live response checked 2026-12-02)."""

import json
from datetime import date

import pandas as pd
import pytest

from pipelines.ingestion.sources import open_meteo as om

UNITS = {"time": "iso8601", "temperature_2m_max": "°C", "temperature_2m_min": "°C",
         "temperature_2m_mean": "°C", "precipitation_sum": "mm"}


def payload(daily: dict, units: dict = UNITS, **extra) -> bytes:
    return json.dumps({"latitude": 31.53, "longitude": 74.39, "elevation": 222.0, "timezone": "Asia/Karachi",
                       "daily_units": units, "daily": daily, **extra}, ensure_ascii=False).encode("utf-8")


def test_parses_rows_and_keeps_nulls_missing():
    p = om.parse_daily(payload({
        "time": ["2026-01-01", "2026-01-02", "2026-01-03"],
        "temperature_2m_max": [20.1, None, None],
        "temperature_2m_min": [8.0, 7.5, None],
        "temperature_2m_mean": [13.2, None, None],
        "precipitation_sum": [0.0, 2.4, None],
    }))
    assert list(p.rows.columns) == om.COLUMNS
    assert list(p.rows.weather_date) == [date(2026, 1, 1), date(2026, 1, 2)]
    assert p.empty_days == 1                                   # 3 Jan: every value null -> not available yet
    assert pd.isna(p.rows.loc[1, "temp_max_c"])                # null stays missing, never filled
    assert p.rows.loc[1, "precipitation_mm"] == 2.4
    assert p.meta["timezone"] == "Asia/Karachi"


def test_missing_variable_becomes_empty_column():
    p = om.parse_daily(payload({"time": ["2026-01-01"], "temperature_2m_max": [20.0]},
                               units={"temperature_2m_max": "°C"}))
    assert p.rows.loc[0, "temp_max_c"] == 20.0
    assert p.rows[["temp_min_c", "temp_mean_c", "precipitation_mm"]].isna().all().all()


@pytest.mark.parametrize("content, message", [
    (b"<html>not json</html>", "not JSON"),
    (payload({"time": ["2026-01-01"]}, error=True, reason="Parameter 'x' invalid"), "API error"),
    (json.dumps({"daily_units": {}}).encode(), "missing 'daily.time'"),
    (payload({"time": ["2026-01-01", "2026-01-02"], "temperature_2m_max": [1.0]}), "values for 2 dates"),
    (payload({"time": ["2026-01-01"], "temperature_2m_max": [70.0]}, units={**UNITS, "temperature_2m_max": "°F"}),
     "expected '°C'"),
])
def test_rejects_unexpected_payloads(content, message):
    with pytest.raises(om.OpenMeteoParseError, match=message):
        om.parse_daily(content)


def test_only_open_meteo_client_skips_robots():
    assert om.weather_http_client().respect_robots is False
