"""Source-specific parsed tables -> one common *interim* schema.

Interim = typed, provenance-tagged, not yet standardised. Rows where a source published
no price at all ('-' everywhere) are not observations and are dropped here, but counted.
"""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from pipelines.ingestion.sources import amis

INTERIM_COLUMNS = [
    "source", "raw_sha256", "fetched_at_utc", "price_date", "publication_date",
    "market_raw", "commodity_raw", "price_type", "unit_raw",
    "min_price", "max_price", "avg_price", "fqp_price", "quantity_raw",
]
PRICE_COLUMNS = ["min_price", "max_price", "avg_price", "fqp_price"]


def _finish(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    for c in INTERIM_COLUMNS:
        if c not in df.columns:
            df[c] = None
    df = df[INTERIM_COLUMNS]
    has_price = df[PRICE_COLUMNS].notna().any(axis=1)
    return df[has_price].reset_index(drop=True), int((~has_price).sum())


def amis_city_view_to_interim(grid: pd.DataFrame, *, price_date: date, market_raw: str,
                              raw_sha256: str, fetched_at: datetime) -> tuple[pd.DataFrame, int]:
    """AMIS city view (all commodities of one market) -> interim rows. Returns (rows, n_unpublished)."""
    df = pd.DataFrame({
        "source": amis.SOURCE_CODE,
        "raw_sha256": raw_sha256,
        "fetched_at_utc": pd.Timestamp(fetched_at),
        "price_date": price_date,
        "publication_date": None,
        "market_raw": market_raw,
        "commodity_raw": grid["name"].values,
        "price_type": "wholesale",
        "unit_raw": grid["name"].map(amis.unit_from_name).values,
        "min_price": grid["min_price"].values,
        "max_price": grid["max_price"].values,
        "avg_price": None,
        "fqp_price": grid["fqp"].values,
        "quantity_raw": grid["quantity_raw"].values,
    })
    return _finish(df)


def pbs_appendix_a_to_interim(table: pd.DataFrame, *, price_date: date, raw_sha256: str,
                              fetched_at: datetime, publication_date: date | None = None) -> tuple[pd.DataFrame, int]:
    """PBS SPI Appendix-A long table -> interim rows (retail). Returns (rows, n_unpublished)."""
    df = pd.DataFrame({
        "source": "pbs",
        "raw_sha256": raw_sha256,
        "fetched_at_utc": pd.Timestamp(fetched_at),
        "price_date": price_date,
        "publication_date": publication_date,
        "market_raw": table["city"].values,
        "commodity_raw": table["item"].values,
        "price_type": "retail",
        "unit_raw": table["unit"].values,
        "min_price": table["min_price"].values,
        "max_price": table["max_price"].values,
        "avg_price": table["avg_price"].values,
        "fqp_price": None,
        "quantity_raw": None,
    })
    return _finish(df)
