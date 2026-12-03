"""The forecasting problem, fixed BEFORE modelling (ADR-0012) so results cannot steer it.

These are problem-definition constants (like seed config), not application lists: the catalog, markets and
sources stay database-driven. Changing anything here needs an ADR update.
"""

from __future__ import annotations

# ADR-0012 §8 (owner, 2026-12-02): 7 commodities x all three cities = 21 series in scope.
COMMODITIES = ("onion", "tomato", "potato", "rice_basmati_super", "rice_irri", "sugar", "wheat")
CITIES = ("lahore", "faisalabad", "multan")
MARKET_SUFFIX = "_amis"                       # AMIS city market per city, e.g. lahore_amis
PERISHABLES = frozenset({"onion", "tomato", "potato"})   # metrics are reported per group (ADR-0012 §5)

# ADR-0012 §1-2: weekly (W-WED) mean of the AMIS FQP in PKR/kg; horizons in weeks.
SERVED_HORIZONS = (1, 2, 4)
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

# ADR-0012 §6 promotion gate: naive-scaled MASE < 1 at every served horizon, and not worse than the current
# production model by more than this share of MAE on the same folds.
PROMOTION_TOLERANCE = 0.02


def series_id(commodity: str, market: str) -> str:
    return f"{commodity}|{market}"


def split_series_id(sid: str) -> tuple[str, str]:
    commodity, market = sid.split("|", 1)
    return commodity, market


def group_of(commodity: str) -> str:
    return "perishable" if commodity in PERISHABLES else "staple"
