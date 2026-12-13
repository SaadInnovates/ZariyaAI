"""Operational read models for the dashboard, Data Health and Admin overview pages: service health, ingestion runs,
weather summary, catalog counts, and the per-city dashboard (latest price + change + freshness + forecast)."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Count, Max
from django.utils import timezone

from apps.analytics import services as S
from apps.catalog.models import City, Commodity, Market
from apps.forecasts import services as F
from apps.forecasts.ml_client import MLClient
from apps.forecasts.models import ForecastRun, ModelVersion
from apps.ingestion.models import IngestionRun
from apps.prices.models import PriceObservation
from apps.sources.models import DataSource
from apps.weather.models import WeatherDaily
from pipelines.forecasting import config as C
from pipelines.forecasting.data import fit_climatology, weekly_weather
from zariya_common.utilities.timeutils import today_pkt

WEATHER_CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0)"
DASHBOARD_CACHE_SECONDS = 300


def _run_out(r: IngestionRun) -> dict:
    return {"id": r.pk, "job_name": r.job_name, "source": r.source.code if r.source else None, "mode": r.mode,
            "status": r.status, "started_at": r.started_at, "finished_at": r.finished_at,
            "rows_fetched": r.rows_fetched, "rows_inserted": r.rows_inserted, "rows_updated": r.rows_updated,
            "rows_unchanged": r.rows_unchanged, "rows_rejected": r.rows_rejected,
            "error_summary": r.error_summary[:500]}


def ingestion_runs(job: str | None = None, limit: int = 20) -> list[dict]:
    qs = IngestionRun.objects.select_related("source").order_by("-started_at", "-id")
    if job:
        qs = qs.filter(job_name=job)
    return [_run_out(r) for r in qs[:limit]]


def health(ml_client: MLClient | None = None) -> dict:
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        db = "ok"
    except Exception:  # noqa: BLE001 — health must report, not raise
        db = "unavailable"
    deployed = bool(ml_client or settings.ML_SERVICE_URL)
    ml = (ml_client or MLClient()).health() if deployed else None
    last_runs = {}
    if db == "ok":
        # order_by() clears the model ordering; with it DISTINCT runs per row (177 queries, ~45 s on Vercel 2026-12-13)
        for job in IngestionRun.objects.order_by().values_list("job_name", flat=True).distinct():
            r = IngestionRun.objects.filter(job_name=job).order_by("-started_at", "-id").first()
            last_runs[job] = {"status": r.status, "started_at": r.started_at, "finished_at": r.finished_at}
    last_fc = ForecastRun.objects.first() if db == "ok" else None
    if not deployed:     # serverless deployment: forecasts come from the weekly job, not a live service
        ml_out = {"status": "not_deployed", "model_loaded": None, "model": None}
    elif ml is None:
        ml_out = {"status": "unavailable", "model_loaded": None, "model": None}
    else:
        ml_out = {"status": ml.get("status"), "model_loaded": ml.get("model_loaded"), "model": ml.get("model"),
                  "database": ml.get("database")}
    ml_ok = ml_out["status"] in ("ok", "not_deployed")
    return {"status": "ok" if db == "ok" and ml_ok else "degraded",
            "checked_at": timezone.now(), "database": db, "ml_service": ml_out, "ingestion_last_runs": last_runs,
            "forecast_last_run": F._run_row(last_fc) if last_fc else None}


def weather_summary(city: str, today: date | None = None, days: int = 30, weeks: int = 12) -> dict:
    today = today or today_pkt()
    try:
        c = City.objects.get(code=city)
    except City.DoesNotExist:
        raise S.AnalyticsError(f"unknown city {city!r}", status=404)
    rows = list(WeatherDaily.objects.filter(city=c, source__code="open_meteo").order_by("weather_date")
                .values("weather_date", "temp_max_c", "temp_min_c", "temp_mean_c", "precipitation_mm"))
    base = {"city": city, "source": "open_meteo", "credit": WEATHER_CREDIT}
    if not rows:
        return {**base, "latest_date": None, "daily": [], "weekly": [],
                "note": "no weather data for this city yet"}
    df = pd.DataFrame(rows)
    for col in ("temp_max_c", "temp_min_c", "temp_mean_c", "precipitation_mm"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    df["weather_date"] = pd.to_datetime(df["weather_date"])
    recent = df[df.weather_date > pd.Timestamp(today) - pd.Timedelta(days=days)]
    ww = weekly_weather(df.assign(city=city))
    window_start = ww.index[-1] - pd.Timedelta(weeks=weeks - 1)
    clim = fit_climatology(ww, window_start - pd.Timedelta(weeks=1))          # normal = years BEFORE the shown window
    shown = ww.loc[window_start:]
    woy = shown.index.isocalendar().week.to_numpy().clip(max=52)
    weekly = []
    for i, (wk, r) in enumerate(shown.iterrows()):
        normal = clim.reindex([woy[i]]).iloc[0] if woy[i] in clim.index else None
        t, p = r[(city, "temp_mean_c")], r[(city, "precip_mm")]
        tn = None if normal is None else normal[(city, "temp_mean_c")]
        pn = None if normal is None else normal[(city, "precip_mm")]
        weekly.append({"week_end": wk.date(), "temp_mean_c": S._num(t, 1), "temp_normal_c": S._num(tn, 1),
                       "temp_anomaly_c": S._num(t - tn, 1) if tn is not None else None,
                       "precip_mm": S._num(p, 1), "precip_normal_mm": S._num(pn, 1)})
    return {**base, "latest_date": df.weather_date.max().date(),
            "normal_period": f"{df.weather_date.min().year}–{(window_start - pd.Timedelta(weeks=1)).year}",
            "daily": [{"date": r.weather_date.date(), "temp_max_c": S._num(r.temp_max_c, 1),
                       "temp_min_c": S._num(r.temp_min_c, 1), "temp_mean_c": S._num(r.temp_mean_c, 1),
                       "precipitation_mm": S._num(r.precipitation_mm, 1)} for r in recent.itertuples()],
            "weekly": weekly,
            "note": "weekly = W-WED mean temperature and total rainfall; normal = same week of year averaged over "
                    "the normal period"}


def catalog_overview() -> dict:
    latest = {r["source__code"]: r["m"] for r in PriceObservation.objects.values("source__code").annotate(m=Max("price_date"))}
    return {
        "commodities": {"active": Commodity.objects.filter(is_active=True).count(), "total": Commodity.objects.count()},
        "markets": {"active": Market.objects.filter(is_active=True).count(), "total": Market.objects.count()},
        "cities": City.objects.count(),
        "sources": [{"code": s.code, "name": s.name, "is_active": s.is_active, "latest_observation_date": latest.get(s.code)}
                    for s in DataSource.objects.order_by("code")],
        "price_observations": {r["price_type"]: r["n"] for r in
                               PriceObservation.objects.values("price_type").annotate(n=Count("id")).order_by("price_type")},
        "weather_days": WeatherDaily.objects.count(),
        "models": {r["stage"]: r["n"] for r in ModelVersion.objects.values("stage").annotate(n=Count("id")).order_by("stage")},
        "forecast_runs": ForecastRun.objects.count(),
        "admin_url": "/admin/",
    }


def dashboard(city: str, today: date | None = None) -> dict:
    """Every in-scope commodity at the city's AMIS market: latest price, change vs ~1 week before, freshness, and the
    stored forecast (or why there is none). Cached for 5 minutes (the data changes twice a day)."""
    if city not in C.CITIES:
        raise S.AnalyticsError(f"city must be one of {', '.join(C.CITIES)}", status=400)
    key = f"dashboard:{city}:{today or today_pkt()}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    market = f"{city}{C.MARKET_SUFFIX}"
    names = {c.code: c for c in Commodity.objects.select_related("default_unit").filter(code__in=C.CORE_COMMODITIES)}
    fc = {(s["commodity"], s["market"]): s for s in F.overview()["series"]}
    items = []
    for code in C.CORE_COMMODITIES:                          # the dashboard lists the core 7 (ADR-0015 keeps them)
        c = names.get(code)
        item = {"commodity": code, "name_en": c.name_en if c else code, "name_ur": c.name_ur if c else "",
                "market": market, "unit": c.default_unit.code if c else "pkr_per_kg", "latest": None, "change_7d": None, "freshness": None}
        try:
            s = S.summary(S.SeriesKey(code, market, "wholesale", "amis"), today)
            ch = s["changes"]["7d"]
            item.update(latest=s["latest"], freshness=s["freshness"], unit=s["unit"],
                        change_7d={"from_date": ch["from_date"], "abs_change": ch["abs_change"], "pct_change": ch["pct_change"]})
        except S.AnalyticsError:
            pass                                                  # no AMIS data for this commodity here: latest stays null
        f = fc.get((code, market))
        item["forecast"] = {"status": f["status"], "reason": f["reason"], "forecast": f["forecast"]} if f else None
        items.append(item)
    city_obj = City.objects.filter(code=city).first()
    out = {"city": city, "city_name_en": city_obj.name_en if city_obj else city,
           "city_name_ur": city_obj.name_ur if city_obj else "", "market": market, "items": items,
           "generated_at": timezone.now()}
    cache.set(key, out, DASHBOARD_CACHE_SECONDS)
    return out
