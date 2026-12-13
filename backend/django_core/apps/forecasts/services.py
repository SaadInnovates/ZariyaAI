"""Forecast service layer: registry sync, forecast regeneration (Django -> FastAPI -> store) and the read side the
API (and later the AI assistant) uses. Pages read stored rows only, so they work while FastAPI is down."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.analytics import services as S
from apps.catalog.models import Commodity, Market
from apps.forecasts.ml_client import MLClient, MLServiceUnavailable
from apps.forecasts.models import ForecastPoint, ForecastRun, ModelVersion, SeriesForecastStatus
from apps.prices.models import PriceObservation, QualityStatus
from pipelines.forecasting import config as C
from pipelines.forecasting import registry
from pipelines.forecasting.data import scope_series
from zariya_common.config.settings import REPO_ROOT, get_settings
from zariya_common.utilities.timeutils import today_pkt

ACTUAL_WEEKS = 26


def model_root() -> Path:
    raw = settings.ZARIYA_MODEL_DIR
    if not raw:
        return get_settings().artifacts_dir / "models"
    p = Path(raw)
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()


# ------------------------------------------------------------------ registry mirror

def sync_model_registry(root: Path | None = None) -> dict:
    """Mirror every metadata.json into ModelVersion. PRODUCTION is set only for the model named in production.json
    (written by `registry.promote`, which applies the gate); the previous production model becomes ARCHIVED."""
    root = Path(root or model_root())
    pointer = registry.production_pointer(root)
    seen = []
    for meta_path in sorted(root.glob("*/*/metadata.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sm_path = meta_path.parent / "series_metrics.json"       # per-series check (ADR-0015), shown per series
        if sm_path.exists():
            meta["series_metrics"] = json.loads(sm_path.read_text(encoding="utf-8"))
        ic_path = meta_path.parent / "interval_coverage.json"    # how often the 80 % range held in the walk-forward
        if ic_path.exists():
            meta["interval_coverage"] = json.loads(ic_path.read_text(encoding="utf-8"))
        is_prod = bool(pointer and pointer["name"] == meta["name"] and pointer["version"] == meta["version"])
        mv, _ = ModelVersion.objects.update_or_create(name=meta["name"], version=meta["version"], defaults=dict(
            family=meta.get("family", ""), horizons=meta.get("horizons", []),
            metrics_by_horizon=meta.get("metrics_by_horizon", {}), data_snapshot=meta.get("data_snapshot_id", ""),
            trained_until=meta.get("trained_until") or None, code_commit=meta.get("code_commit", ""), metadata=meta))
        if is_prod:
            mv.stage = ModelVersion.Stage.PRODUCTION
            mv.promoted_at = datetime.fromisoformat(pointer["promoted_at_utc"])
            mv.promoted_by = pointer.get("promoted_by", "")
        elif mv.stage == ModelVersion.Stage.PRODUCTION:
            mv.stage = ModelVersion.Stage.ARCHIVED
        mv.save()
        seen.append(mv)
    # a production row whose files are gone, or that is no longer the pointer, is archived
    stale = ModelVersion.objects.filter(stage=ModelVersion.Stage.PRODUCTION).exclude(pk__in=[m.pk for m in seen if m.stage == "production"])
    archived = stale.update(stage=ModelVersion.Stage.ARCHIVED)
    return {"models": len(seen), "production": f"{pointer['name']}/{pointer['version']}" if pointer else None,
            "archived": archived}


# ------------------------------------------------------------------ scope (ADR-0015)

def forecast_commodities() -> dict[str, Commodity]:
    """The forecast scope from the catalog: active commodities with `forecast_enabled` (ADR-0015, rule 6)."""
    return {c.code: c for c in Commodity.objects.filter(forecast_enabled=True, is_active=True)}


def scope_ids(commodities: dict[str, Commodity] | None = None) -> list[str]:
    """Series ids of the scope: core commodities first (ADR-0012 order), then the others by code; x the 3 cities."""
    codes = list(commodities if commodities is not None else forecast_commodities())
    ordered = [c for c in C.CORE_COMMODITIES if c in codes] + sorted(c for c in codes if c not in C.CORE_COMMODITIES)
    return scope_series(commodities=ordered)


# ------------------------------------------------------------------ regeneration

def regenerate_forecasts(client: MLClient | None = None, horizons=C.SERVED_HORIZONS) -> ForecastRun:
    """One forecast run over every series in scope. Never raises for ML/data problems: the run records them, and
    the last good forecasts stay served."""
    client = client or MLClient()
    run = ForecastRun.objects.create()
    errors: list[str] = []
    commodities = forecast_commodities()
    markets = {m.code: m for m in Market.objects.filter(code__in=[f"{c}{C.MARKET_SUFFIX}" for c in C.CITIES])}
    aborted = None
    for sid in scope_ids(commodities):
        code_c, code_m = C.split_series_id(sid)
        commodity, market = commodities.get(code_c), markets.get(code_m)
        if commodity is None or market is None:
            run.n_failed += 1
            errors.append(f"{sid}: not in the catalog")
            continue
        try:
            result = client.forecast(code_c, code_m, horizons)
        except MLServiceUnavailable as exc:
            aborted = str(exc)
            break
        if result.ok:
            f = result.ok
            if not run.model_name:
                run.model_name, run.model_version_label = f.model.name, f.model.version
                run.model_version = ModelVersion.objects.filter(name=f.model.name, version=f.model.version).first()
            with transaction.atomic():
                ForecastPoint.objects.bulk_create([ForecastPoint(
                    run=run, commodity=commodity, market=market, origin_week=f.origin_week,
                    based_on_last_observation_date=f.based_on_last_observation_date, horizon=p.horizon,
                    target_week=p.target_week, yhat=round(p.yhat, 2),
                    yhat_lower=None if p.lower is None else round(p.lower, 2),
                    yhat_upper=None if p.upper is None else round(p.upper, 2), warnings=f.warnings) for p in f.points])
                _set_status(commodity, market, run, SeriesForecastStatus.Status.SERVED, "",
                            f.based_on_last_observation_date, success=True)
            run.n_served += 1
            continue
        e = result.error
        if e.code == "no_production_model":
            aborted = "no production model: nothing has passed the promotion gate yet"
            break
        if e.code == "out_of_season":
            _set_status(commodity, market, run, SeriesForecastStatus.Status.OUT_OF_SEASON, e.detail, e.last_observation_date)
            run.n_unavailable += 1
        elif e.code in ("series_not_served", "unknown_series"):
            _set_status(commodity, market, run, SeriesForecastStatus.Status.UNAVAILABLE, e.detail, e.last_observation_date)
            run.n_unavailable += 1
        else:
            _set_status(commodity, market, run, SeriesForecastStatus.Status.FAILED, f"{e.code}: {e.detail}",
                        e.last_observation_date)
            run.n_failed += 1
            errors.append(f"{sid}: {e.code}: {e.detail}")
    if aborted:
        run.status = ForecastRun.Status.FAILED
        errors.insert(0, aborted)
    else:
        run.status = ForecastRun.Status.PARTIAL if run.n_failed else ForecastRun.Status.SUCCESS
    run.error_summary = "\n".join(errors)[:5000]
    run.finished_at = timezone.now()
    run.save()
    return run


def _set_status(commodity, market, run, status, reason, last_obs, success=False):
    defaults = dict(status=status, reason=reason[:2000], last_observation_date=last_obs, last_run=run)
    if success:
        defaults["last_success_run"] = run
    SeriesForecastStatus.objects.update_or_create(commodity=commodity, market=market, defaults=defaults)


# ------------------------------------------------------------------ read side

def _model_out(run: ForecastRun | None, series: str | None = None) -> dict | None:
    """Model facts for a forecast. `metrics_by_horizon` is pooled over every evaluated series; `series_metrics` is the
    walk-forward check of THIS series ({h: {mase, n}}, None when the model has no per-series file)."""
    if run is None:
        return None
    mv = run.model_version
    per_series = (mv.metadata or {}).get("series_metrics") if mv else None
    return {"name": run.model_name, "version": run.model_version_label, "family": mv.family if mv else None,
            "trained_until": mv.trained_until if mv else None,
            "metrics_by_horizon": mv.metrics_by_horizon if mv else None,
            "series_metrics": per_series.get(series) if per_series and series else None,
            "series_evaluated": len(per_series) if per_series else None,
            "interval_coverage": (mv.metadata or {}).get("interval_coverage") if mv else None,
            "series_min_checks": C.SERIES_MIN_PAIRS}


def _latest_obs(commodity: str, market: str) -> date | None:
    return (PriceObservation.objects.filter(commodity__code=commodity, market__code=market, price_type="wholesale",
                                            source__code="amis").exclude(quality_status=QualityStatus.INVALID)
            .aggregate(m=Max("price_date"))["m"])


def _week_end(d: date) -> date:
    """The W-WED week (ending Wednesday) that contains `d`. Prices of the running week are not used by the model."""
    return d + timedelta(days=(2 - d.weekday()) % 7)


def _forecast_block(status: SeriesForecastStatus, points: list | None = None, latest=...) -> dict | None:
    """The stored forecast of a series. `points` / `latest` can be passed in when many series are read at once
    (overview: two queries in total instead of two per series)."""
    run = status.last_success_run
    if run is None:
        return None
    pts = points if points is not None else list(
        ForecastPoint.objects.filter(run=run, commodity=status.commodity, market=status.market).order_by("horizon"))
    if not pts:
        return None
    warnings = list(pts[0].warnings)
    if latest is ...:
        latest = _latest_obs(status.commodity.code, status.market.code)
    if latest and pts[0].origin_week < _week_end(latest) <= today_pkt():
        warnings.append("stale_forecast")       # a newer COMPLETE week of prices exists than the forecast's origin week
    if status.status == SeriesForecastStatus.Status.FAILED:
        warnings.append("last_run_failed")
    sid = C.series_id(status.commodity.code, status.market.code)
    return {"generated_at": run.finished_at or run.started_at, "model": _model_out(run, sid),
            "origin_week": pts[0].origin_week, "based_on_last_observation_date": pts[0].based_on_last_observation_date,
            "points": [{"horizon": p.horizon, "target_week": p.target_week, "yhat": float(p.yhat),
                        "lower": None if p.yhat_lower is None else float(p.yhat_lower),
                        "upper": None if p.yhat_upper is None else float(p.yhat_upper)} for p in pts],
            "warnings": warnings}


def _batch_points(statuses) -> dict:
    """(run id, commodity id, market id) -> points, for the last successful run of each status (one query)."""
    runs = {st.last_success_run_id for st in statuses if st.last_success_run_id}
    out: dict = {}
    for p in ForecastPoint.objects.filter(run_id__in=runs).order_by("horizon"):
        out.setdefault((p.run_id, p.commodity_id, p.market_id), []).append(p)
    return out


def _batch_latest(commodities, markets) -> dict:
    """(commodity code, market code) -> latest AMIS wholesale observation date (one grouped query)."""
    rows = (PriceObservation.objects.filter(commodity__code__in=commodities, market__code__in=markets,
                                            price_type="wholesale", source__code="amis")
            .exclude(quality_status=QualityStatus.INVALID)
            .values("commodity__code", "market__code").annotate(m=Max("price_date")))
    return {(r["commodity__code"], r["market__code"]): r["m"] for r in rows}


def _no_run_reason() -> str:
    last = ForecastRun.objects.first()
    if last is None:
        return "no forecast has been generated yet"
    if last.status == ForecastRun.Status.FAILED:
        return f"the last forecast run failed: {last.error_summary.splitlines()[0] if last.error_summary else 'unknown'}"
    return "no forecast for this series yet"


NO_FORECAST_BLOCK = (SeriesForecastStatus.Status.UNAVAILABLE, SeriesForecastStatus.Status.OUT_OF_SEASON)


def series_forecast(commodity: str, market: str, today: date | None = None) -> dict:
    sid = C.series_id(commodity, market)
    if sid not in scope_ids():
        raise S.AnalyticsError(f"{commodity} @ {market} is not in the forecasting scope (commodities with forecasting "
                               "enabled in the catalog x Lahore/Faisalabad/Multan AMIS, ADR-0015)", status=404)
    status = (SeriesForecastStatus.objects.select_related("commodity", "market", "last_success_run__model_version")
              .filter(commodity__code=commodity, market__code=market).first())
    today = today or today_pkt()
    # the unit of the observed prices (bananas are sold per dozen); without recent prices, the catalog's default unit
    unit = (Commodity.objects.filter(code=commodity).values_list("default_unit__code", flat=True).first()
            or "pkr_per_kg")
    try:
        hist = S.history(S.SeriesKey(commodity, market, "wholesale", "amis"), "W",
                         date_from=today - timedelta(weeks=ACTUAL_WEEKS))
        unit = hist["unit"]
        # complete weeks only: the running week holds a few days at most and would sit next to the forecast for the
        # same week as if it were a finished weekly price (the model also sees complete weeks only)
        actual = [{"week_end": p["period_end"], "price": p["price"], "n_obs": p["n_obs"]} for p in hist["points"]
                  if p["period_end"] <= today]
    except S.AnalyticsError:
        actual = []
    out = {"commodity": commodity, "market": market, "price_type": "wholesale", "unit": unit, "source": "amis",
           "actual": actual, "actual_note": "weekly mean (W-WED) of observed days, complete weeks only; isolated spikes excluded"}
    if status is None:
        return {**out, "status": "no_forecast", "reason": _no_run_reason(),
                "last_observation_date": _latest_obs(commodity, market), "forecast": None}
    block = _forecast_block(status) if status.status not in NO_FORECAST_BLOCK else None
    return {**out, "status": status.status, "reason": status.reason, "last_observation_date": status.last_observation_date,
            "forecast": block}


def overview() -> dict:
    """Serving status of every series in scope (+ the forecast points when served), for the dashboard and the
    forecasts page. Each row names its commodity and group, so the page can filter ~120 rows."""
    statuses = {(s.commodity.code, s.market.code): s for s in
                SeriesForecastStatus.objects.select_related("commodity", "market", "last_success_run__model_version")}
    reason = _no_run_reason()
    commodities = forecast_commodities()
    ids = scope_ids(commodities)
    served = [st for st in statuses.values() if st.status not in NO_FORECAST_BLOCK]
    points = _batch_points(served)
    latest = _batch_latest(list(commodities), [f"{c}{C.MARKET_SUFFIX}" for c in C.CITIES]) if served else {}
    series = []
    for sid in ids:
        c, m = C.split_series_id(sid)
        com = commodities[c]
        about = {"commodity": c, "market": m, "name_en": com.name_en, "name_ur": com.name_ur,
                 "category": com.category, "group": C.group_of(c, com.category)}
        st = statuses.get((c, m))
        if st is None:
            series.append({**about, "status": "no_forecast", "reason": reason, "last_observation_date": None,
                           "forecast": None})
            continue
        block = (_forecast_block(st, points.get((st.last_success_run_id, st.commodity_id, st.market_id), []),
                                 latest.get((c, m))) if st.status not in NO_FORECAST_BLOCK else None)
        series.append({**about, "status": st.status, "reason": st.reason,
                       "last_observation_date": st.last_observation_date, "forecast": block})
    last = ForecastRun.objects.first()
    prod = ModelVersion.objects.filter(stage=ModelVersion.Stage.PRODUCTION).first()
    return {"production_model": _model_row(prod) if prod else None,
            "last_run": _run_row(last) if last else None, "series": series}


def _model_row(m: ModelVersion) -> dict:
    return {"name": m.name, "version": m.version, "family": m.family, "stage": m.stage, "horizons": m.horizons,
            "metrics_by_horizon": m.metrics_by_horizon, "data_snapshot": m.data_snapshot,
            "trained_until": m.trained_until, "promoted_at": m.promoted_at, "code_commit": m.code_commit}


def _run_row(r: ForecastRun) -> dict:
    return {"id": r.pk, "started_at": r.started_at, "finished_at": r.finished_at, "status": r.status,
            "model": f"{r.model_name}/{r.model_version_label}" if r.model_name else None,
            "n_served": r.n_served, "n_unavailable": r.n_unavailable, "n_failed": r.n_failed,
            "error_summary": r.error_summary}


def models_list() -> list[dict]:
    order = {ModelVersion.Stage.PRODUCTION: 0, ModelVersion.Stage.CANDIDATE: 1, ModelVersion.Stage.ARCHIVED: 2}
    return [_model_row(m) for m in sorted(ModelVersion.objects.all(), key=lambda m: (order[m.stage], m.name, m.version))]
