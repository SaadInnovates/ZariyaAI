"""Read-only access to price and weather history through the SQL views Django creates (ARCHITECTURE §4):
`v_price_observation`, `v_weather_daily` and `v_forecast_scope` (ADR-0015). The ML service never touches business
tables directly."""

from __future__ import annotations

from typing import Protocol

import logging
import time

import pandas as pd

log = logging.getLogger(__name__)

OBS_COLUMNS = ["commodity", "market", "city", "price_date", "quality_status",
               "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]
WEATHER_COLUMNS = ["city", "weather_date", "temp_mean_c", "precipitation_mm"]


class RepositoryError(Exception):
    pass


class HistoryRepository(Protocol):
    def forecast_scope(self) -> list[str]: ...
    def observations(self, commodities: list[str]) -> pd.DataFrame: ...
    def weather(self) -> pd.DataFrame: ...
    def ping(self) -> bool: ...


class PostgresRepository:
    def __init__(self, conninfo: dict):
        self.conninfo = conninfo

    def _query(self, sql: str, params: list, columns: list[str]) -> pd.DataFrame:
        import psycopg

        try:
            with psycopg.connect(**self.conninfo) as conn, conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise RepositoryError(f"database error: {exc.__class__.__name__}") from exc
        df = pd.DataFrame(rows, columns=columns)
        for c in columns:
            if c.endswith("_std") or c in ("temp_mean_c", "precipitation_mm"):
                df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
        return df

    def forecast_scope(self) -> list[str]:
        """Codes of the commodities the catalog marks as forecast-enabled (ADR-0015), sorted."""
        df = self._query("SELECT commodity FROM v_forecast_scope ORDER BY commodity", [], ["commodity"])
        return df["commodity"].tolist()

    # ~320k rows for 41 commodities: one query timed out over a slow link (the pooler closed the SSL connection after
    # ~300 s, 2026-12-13). Small batches finish quickly, and a batch that fails is retried on its own.
    OBS_BATCH = 4
    OBS_RETRIES = 2
    RETRY_WAIT_SECONDS = 2.0

    def observations(self, commodities: list[str]) -> pd.DataFrame:
        sql = (f"SELECT {', '.join(OBS_COLUMNS)} FROM v_price_observation "
               "WHERE source = 'amis' AND price_type = 'wholesale' AND quality_status <> 'invalid' "
               "AND commodity = ANY(%s)")
        codes = list(commodities)
        parts = []
        for i in range(0, len(codes), self.OBS_BATCH):
            batch = codes[i:i + self.OBS_BATCH]
            for attempt in range(self.OBS_RETRIES + 1):
                try:
                    parts.append(self._query(sql, [batch], OBS_COLUMNS))
                    break
                except RepositoryError:
                    if attempt == self.OBS_RETRIES:
                        raise
                    log.warning("observations batch %s failed, retrying (%d)", batch, attempt + 1)
                    time.sleep(self.RETRY_WAIT_SECONDS * 2 ** attempt)        # ride out a short network drop
        df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=OBS_COLUMNS)
        df["price_date"] = pd.to_datetime(df["price_date"])
        return df

    def weather(self) -> pd.DataFrame:
        df = self._query(f"SELECT {', '.join(WEATHER_COLUMNS)} FROM v_weather_daily WHERE source = 'open_meteo'",
                         [], WEATHER_COLUMNS)
        df["weather_date"] = pd.to_datetime(df["weather_date"])
        return df

    def ping(self) -> bool:
        try:
            self._query("SELECT 1 AS one", [], ["one"])
            return True
        except RepositoryError:
            return False
