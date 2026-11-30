"""Database access for notebooks, through Django's ORM (one schema, no duplicated SQL).

Usage in a notebook:
    from zariya_common.utilities.notebook_db import django_setup, observations_frame
    django_setup()
    obs = observations_frame()
"""

from __future__ import annotations

import os
import sys

import pandas as pd

from zariya_common.config.settings import REPO_ROOT

_READY = False


def django_setup() -> None:
    """Configure Django once. Jupyter runs an asyncio loop, so Django's async-safety guard is relaxed
    for this (single-user, synchronous) notebook process only."""
    global _READY
    if _READY:
        return
    path = str(REPO_ROOT / "backend" / "django_core")
    if path not in sys.path:
        sys.path.insert(0, path)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    import django

    django.setup()
    _READY = True


OBS_FIELDS = {
    "id": "id", "source__code": "source", "commodity__code": "commodity", "market__code": "market",
    "market__city__code": "city", "price_type": "price_type", "price_date": "price_date",
    "unit_original": "unit_original", "unit_std__code": "unit_std",
    "min_price": "min_price", "max_price": "max_price", "avg_price": "avg_price", "fqp_price": "fqp_price",
    "min_price_std": "min_price_std", "max_price_std": "max_price_std", "avg_price_std": "avg_price_std",
    "fqp_price_std": "fqp_price_std", "quality_status": "quality_status", "quality_flags": "quality_flags",
    "revision": "revision", "fetched_at": "fetched_at", "raw_fetch__sha256": "raw_sha256",
}
CHUNK_SIZE = 5000
PRICE_COLS = ["min_price", "max_price", "avg_price", "fqp_price",
              "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]


def observations_frame(**filters) -> pd.DataFrame:
    """All PriceObservation rows (optionally filtered, e.g. source__code='amis') as a typed DataFrame."""
    django_setup()
    from apps.prices.models import PriceObservation

    # Streamed in chunks (server-side cursor): one long transfer over a slow link to the cloud DB was
    # observed to be cut off by the server (2026-11-30); chunks keep each round trip short.
    rows = PriceObservation.objects.filter(**filters).values(*OBS_FIELDS).iterator(chunk_size=CHUNK_SIZE)
    df = pd.DataFrame.from_records(list(rows), columns=list(OBS_FIELDS)).rename(columns=OBS_FIELDS)
    for c in PRICE_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    df["price_date"] = pd.to_datetime(df["price_date"])
    return df


def frame(queryset, *fields: str) -> pd.DataFrame:
    """Any queryset -> DataFrame with the given field lookups as columns."""
    rows = queryset.values(*fields).iterator(chunk_size=CHUNK_SIZE)
    return pd.DataFrame.from_records(list(rows), columns=list(fields))
