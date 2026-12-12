"""ML dataset snapshot: everything the forecasting notebooks need, as files (Colab never touches the database).

    <out>/weekly.parquet          long weekly AMIS wholesale panel of the in-scope commodities (all AMIS markets)
    <out>/weather_daily.parquet   Open-Meteo daily weather per city (ADR-0013; credit: Open-Meteo.com, CC BY 4.0)
    <out>/scope.json              the forecast scope from the catalog (ADR-0015): commodity, name, category, group
    <out>/series.json             serving-gate status (ADR-0012 §8 + ADR-0015 seasons) of every in-scope series
    <out>/manifest.json           snapshot id, sha256 of every file, row counts, date ranges, code commit

The snapshot id is `<as_of>_<sha8 of weekly.parquet>`, so the same data always gets the same id and every model's
metadata can name exactly which data it was trained on.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pandas as pd

from apps.catalog.models import Commodity
from apps.prices.models import PriceObservation
from apps.weather.models import WeatherDaily
from pipelines.forecasting import config as C
from pipelines.forecasting.data import serving_gate, to_wide, weekly_from_observations
from zariya_common.config.settings import REPO_ROOT
from zariya_common.utilities.notebook_db import frame

OBS = ["commodity__code", "market__code", "market__city__code", "price_date", "quality_status",
       "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]
WEATHER = ["city__code", "weather_date", "temp_max_c", "temp_min_c", "temp_mean_c", "precipitation_mm"]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_commit() -> str:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:12]
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def build_snapshot(out_root: Path, as_of: date) -> Path:
    scope = [{"commodity": c.code, "name_en": c.name_en, "category": c.category, "group": C.group_of(c.code, c.category)}
             for c in Commodity.objects.filter(forecast_enabled=True, is_active=True).order_by("code")]
    if not scope:
        raise ValueError("no commodity has forecast_enabled in the catalog (ADR-0015) - run load_catalog_seed")
    codes = [c["commodity"] for c in scope]
    qs = (PriceObservation.objects.filter(source__code="amis", price_type="wholesale",
                                          commodity__code__in=codes).exclude(quality_status="invalid"))
    obs = frame(qs, *OBS).rename(columns={"commodity__code": "commodity", "market__code": "market",
                                          "market__city__code": "city"})
    if obs.empty:
        raise ValueError("no AMIS observations for the in-scope commodities")
    for c in ("min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"):
        obs[c] = pd.to_numeric(obs[c], errors="coerce").astype("float64")
    obs["price_date"] = pd.to_datetime(obs["price_date"])
    weekly = weekly_from_observations(obs)
    last_obs = {C.series_id(c, m): d.date() for (c, m), d in obs.groupby(["commodity", "market"]).price_date.max().items()}

    weather = frame(WeatherDaily.objects.filter(source__code="open_meteo"), *WEATHER).rename(columns={"city__code": "city"})
    for c in WEATHER[2:]:
        weather[c] = pd.to_numeric(weather[c], errors="coerce").astype("float64")
    weather["weather_date"] = pd.to_datetime(weather["weather_date"])

    gate = serving_gate(to_wide(weekly), last_obs, as_of, commodities=codes)

    tmp = out_root / "_building"
    tmp.mkdir(parents=True, exist_ok=True)
    weekly.to_parquet(tmp / "weekly.parquet", index=False)
    weather.to_parquet(tmp / "weather_daily.parquet", index=False)
    (tmp / "scope.json").write_text(json.dumps(scope, indent=2, ensure_ascii=False), encoding="utf-8")
    (tmp / "series.json").write_text(json.dumps([{**asdict(g), "last_obs_date": g.last_obs_date and g.last_obs_date.isoformat()}
                                                 for g in gate], indent=2), encoding="utf-8")
    snapshot_id = f"{as_of.isoformat()}_{_sha(tmp / 'weekly.parquet')[:8]}"
    files = {p.name: _sha(p) for p in sorted(tmp.iterdir())}
    manifest = {
        "snapshot_id": snapshot_id, "as_of": as_of.isoformat(), "code_commit": code_commit(), "files_sha256": files,
        "weekly": {"rows": len(weekly), "series": int(weekly.groupby(["commodity", "market"]).ngroups),
                   "observed_weeks": int(weekly.price.notna().sum()),
                   "from": weekly.week_end.min().date().isoformat(), "to": weekly.week_end.max().date().isoformat()},
        "weather": {"rows": len(weather), "cities": sorted(weather.city.unique().tolist()),
                    "from": weather.weather_date.min().date().isoformat() if len(weather) else None,
                    "to": weather.weather_date.max().date().isoformat() if len(weather) else None,
                    "credit": "Weather data by Open-Meteo.com (CC BY 4.0)"},
        "serving_gate_passes": sum(g.passes for g in gate), "scope_series": len(gate),
        "scope_commodities": len(codes),
        "out_of_season": sum(g.status == "out_of_season" for g in gate),
        "rules": "AMIS wholesale FQP PKR/kg; invalid rows excluded; isolated spikes excluded; W-WED weekly mean; "
                 "empty weeks NaN (ADR-0012)",
    }
    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    final = out_root / snapshot_id
    if final.exists():
        for p in final.iterdir():
            p.unlink()
        final.rmdir()
    tmp.rename(final)
    return final
