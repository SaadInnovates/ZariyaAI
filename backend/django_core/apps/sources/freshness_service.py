"""Freshness from the database: per source and per series (commodity x market x price type)."""

from __future__ import annotations

from datetime import date

from django.db.models import Max

from apps.ingestion.models import IngestionRun
from apps.prices.models import PriceObservation, QualityStatus
from apps.sources.freshness import Freshness, compute_freshness
from apps.sources.models import DataSource
from zariya_common.utilities.timeutils import today_pkt


def consecutive_failed_runs(source: DataSource, limit: int = 10) -> int:
    n = 0
    for status in IngestionRun.objects.filter(source=source).exclude(status=IngestionRun.Status.RUNNING) \
            .order_by("-started_at").values_list("status", flat=True)[:limit]:
        if status != IngestionRun.Status.FAILED:
            break
        n += 1
    return n


def latest_observation_date(source: DataSource) -> date | None:
    """Latest valid price date, or for a weather source (no prices) the latest weather day."""
    latest = PriceObservation.objects.filter(source=source).exclude(quality_status=QualityStatus.INVALID) \
        .aggregate(m=Max("price_date"))["m"]
    if latest is None:
        from apps.weather.models import WeatherDaily  # local import: weather depends on sources
        latest = WeatherDaily.objects.filter(source=source).aggregate(m=Max("weather_date"))["m"]
    return latest


def source_freshness(source: DataSource, today: date | None = None) -> Freshness:
    latest = latest_observation_date(source)
    return compute_freshness(latest_observation_date=latest, today=today or today_pkt(),
                             delayed_after_days=source.delayed_after_days, stale_after_days=source.stale_after_days,
                             consecutive_failures=consecutive_failed_runs(source),
                             unavailable_after_failures=source.unavailable_after_failures)


def series_freshness(today: date | None = None) -> list[dict]:
    today = today or today_pkt()
    rows = (PriceObservation.objects.exclude(quality_status=QualityStatus.INVALID)
            .values("source__code", "source__delayed_after_days", "source__stale_after_days",
                    "commodity__code", "market__code", "price_type")
            .annotate(latest=Max("price_date")).order_by("source__code", "commodity__code", "market__code"))
    out = []
    for r in rows:
        f = compute_freshness(latest_observation_date=r["latest"], today=today,
                              delayed_after_days=r["source__delayed_after_days"],
                              stale_after_days=r["source__stale_after_days"])
        out.append({"source": r["source__code"], "commodity": r["commodity__code"], "market": r["market__code"],
                    "price_type": r["price_type"], "latest_observation_date": r["latest"],
                    "age_days": f.age_days, "status": f.status})
    return out
