"""Idempotent loading of processed rows into PriceObservation.

Input rows come from the pipelines chain transform -> standardize -> validate -> deduplicate
(invalid rows must already be removed). For each row, keyed on the natural key:
- no existing observation           -> insert
- existing with identical values    -> unchanged (re-running a job never duplicates)
- existing, different values, row fetched later -> keep old values as a revision, update
- existing, row fetched earlier     -> unchanged (an old payload never overwrites a newer one)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Iterable

import pandas as pd
from django.db import transaction

from apps.catalog.models import Commodity, Market, Unit
from apps.prices.models import PriceObservation, PriceObservationRevision
from apps.sources.models import DataSource, RawFetch

VALUE_FIELDS = ["min_price", "max_price", "avg_price", "fqp_price",
                "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]


class LoadError(ValueError):
    pass


@dataclass
class UpsertResult:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0


def _dec(v: Any) -> Decimal | None:
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA:
        return None
    return Decimal(str(round(float(v), 4))).quantize(Decimal("0.0001"))


def _values(obj_or_row: Any) -> dict[str, Decimal | None]:
    get = (lambda k: getattr(obj_or_row, k)) if isinstance(obj_or_row, PriceObservation) else obj_or_row.get
    return {k: _dec(get(k)) for k in VALUE_FIELDS}


def upsert_observations(rows: pd.DataFrame | Iterable[dict], *, raw_fetches: dict[str, RawFetch]) -> UpsertResult:
    records = rows.to_dict("records") if isinstance(rows, pd.DataFrame) else list(rows)
    if any(r.get("quality_status") == "invalid" for r in records):
        raise LoadError("invalid rows must not be loaded as observations")
    sources = {s.code: s for s in DataSource.objects.all()}
    commodities = {c.code: c for c in Commodity.objects.all()}
    markets = {m.code: m for m in Market.objects.all()}
    units = {u.code: u for u in Unit.objects.all()}
    result = UpsertResult()

    with transaction.atomic():
        for r in records:
            try:
                key = dict(source=sources[r["source"]], commodity=commodities[r["commodity_code"]],
                           market=markets[r["market_code"]], price_type=r["price_type"],
                           price_date=pd.Timestamp(r["price_date"]).date(), unit_std=units[r["unit_std_code"]])
                raw_fetch = raw_fetches[r["raw_sha256"]]
            except KeyError as exc:
                raise LoadError(f"unknown reference {exc} in row {r}") from exc
            fetched_at = pd.Timestamp(r["fetched_at_utc"]).to_pydatetime()
            new_vals = _values(r)
            fields = dict(
                publication_date=r.get("publication_date") or None, raw_fetch=raw_fetch, fetched_at=fetched_at,
                unit_original=r.get("unit_raw") or "", quantity_raw=r.get("quantity_raw") or "",
                quality_status=r.get("quality_status", "valid"), quality_flags=list(r.get("quality_flags") or []),
                **new_vals,
            )
            existing = PriceObservation.objects.select_for_update().filter(**key).first()
            if existing is None:
                PriceObservation.objects.create(**key, **fields)
                result.inserted += 1
            elif _values(existing) == new_vals or fetched_at <= existing.fetched_at:
                result.unchanged += 1
            else:
                PriceObservationRevision.objects.create(
                    observation=existing, revision=existing.revision,
                    previous_values={k: (str(v) if v is not None else None) for k, v in _values(existing).items()},
                    previous_raw_fetch=existing.raw_fetch, replaced_by_raw_fetch=raw_fetch)
                for k, v in fields.items():
                    setattr(existing, k, v)
                existing.revision += 1
                existing.save()
                result.updated += 1
    return result
