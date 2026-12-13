"""The forecasting problem, fixed BEFORE modelling (ADR-0012) so results cannot steer it.

These are problem-definition constants (like seed config), not application lists: the catalog, markets and
sources stay database-driven. Changing anything here needs an ADR update.
"""

from __future__ import annotations

import json
import zlib
from functools import lru_cache
from pathlib import Path

# ADR-0012 §8 (owner, 2026-12-02): the first 7 forecast commodities ("core"). ADR-0015 (owner, 2026-12-12): the
# forecast scope is every commodity with `Commodity.forecast_enabled` in the catalog (database-driven, rule 6); the
# core list stays for the dashboard, for stable model ids and for models whose files predate ADR-0015.
CORE_COMMODITIES = ("onion", "tomato", "potato", "rice_basmati_super", "rice_irri", "sugar", "wheat")
COMMODITIES = CORE_COMMODITIES                # pre-ADR-0015 name, kept for generated notebooks and old model files
CITIES = ("lahore", "faisalabad", "multan")
MARKET_SUFFIX = "_amis"                       # AMIS city market per city, e.g. lahore_amis
PERISHABLES = frozenset({"onion", "tomato", "potato"})   # metrics are reported per group (ADR-0012 §5)
PERISHABLE_CATEGORIES = frozenset({"vegetable", "fruit"})  # catalog categories reported as "perishable" (ADR-0015)

# ADR-0012 §1-2: weekly (W-WED) mean of the AMIS FQP in PKR/kg; horizons in weeks.
SERVED_HORIZONS = (1, 2, 4, 8, 12)   # 8 and 12 added by the owner 2026-12-13 (ADR-0012 note)
# The promotion gate (ADR-0012 §6) still decides on 1 / 2 / 4 weeks; 8 and 12 weeks are shown only for series that
# pass their own per-series check (MASE < 1 over at least SERIES_MIN_PAIRS past forecasts, ADR-0015).
GATE_HORIZONS = (1, 2, 4)
EVALUATED_HORIZONS = (1, 2, 4, 8, 12)

# ADR-0012 §4-5: training data and walk-forward evaluation.
TRAIN_FROM = "2019-01-02"                     # first W-WED week of 2019 (2008-2018 = ablation only)
FIRST_ORIGIN = "2023-01-04"                   # first walk-forward origin (a Wednesday)
REFIT_EVERY_WEEKS = 4                         # models are refitted every 4 weeks; the origins in between use the last fit

# Forecast anchor = last observed weekly value at or before the origin; older than this -> no forecast from it.
MAX_ANCHOR_AGE_WEEKS = 4

# ADR-0012 §8 serving gate (also applied at serving time).
GATE_MAX_AGE_DAYS = 14
GATE_MIN_WEEKS = 300
GATE_RECENT_WEEKS = 104
GATE_MIN_RECENT_SHARE = 0.80

# ADR-0015 seasons, fixed before looking at results: a week-of-year is "in season" when AMIS published a price in it
# in >= SEASON_MIN_SHARE of the last SEASON_YEARS complete years (years with any price; at least SEASON_MIN_YEARS);
# a series with <= SEASONAL_MAX_WEEKS in-season weeks is seasonal. For seasonal series the 80 % coverage rule counts
# in-season weeks only, and only horizons whose target week is in season are served.
SEASON_YEARS = 8
SEASON_MIN_YEARS = 3
SEASON_MIN_SHARE = 0.5
SEASONAL_MAX_WEEKS = 44

# ADR-0015 per-series accuracy check: a horizon of a series is served only if the production model's walk-forward
# MASE on that series and horizon is < 1 over at least SERIES_MIN_PAIRS scored forecasts.
SERIES_MIN_PAIRS = 20

# ADR-0012 §6 promotion gate: naive-scaled MASE < 1 at every served horizon, and not worse than the current
# production model by more than this share of MAE on the same folds.
PROMOTION_TOLERANCE = 0.02


def series_id(commodity: str, market: str) -> str:
    return f"{commodity}|{market}"


def split_series_id(sid: str) -> tuple[str, str]:
    commodity, market = sid.split("|", 1)
    return commodity, market


@lru_cache(maxsize=1)
def _seed_categories() -> dict[str, str]:
    """commodity code -> catalog category, from the catalog seed (config in the repo, so Colab has it too)."""
    seed = Path(__file__).resolve().parents[2] / "packages" / "zariya_common" / "config" / "catalog_seed.json"
    try:
        return {c["code"]: c["category"] for c in json.loads(seed.read_text(encoding="utf-8"))["commodities"]}
    except (OSError, KeyError, ValueError):
        return {}


def group_of(commodity: str, category: str | None = None) -> str:
    """perishable (vegetables, fruits) or staple (grains, pulses, sugar, ...). Core commodities keep their ADR-0012
    groups; others follow their catalog category."""
    if commodity in CORE_COMMODITIES:
        return "perishable" if commodity in PERISHABLES else "staple"
    category = category or _seed_categories().get(commodity, "")
    return "perishable" if category in PERISHABLE_CATEGORIES else "staple"


def commodity_index(commodity: str) -> int:
    """Stable numeric id for model features: core commodities keep 0-6 (what existing models were trained with);
    any other commodity gets a deterministic id >= 7 that does not depend on which other commodities are in scope."""
    if commodity in CORE_COMMODITIES:
        return CORE_COMMODITIES.index(commodity)
    return len(CORE_COMMODITIES) + zlib.crc32(commodity.encode("utf-8")) % 997
