"""Deterministic fixture data for tests and offline evaluation — NOT real prices.

Every value here is invented test data and every result carries `"fixture": True`; this gateway is never used
by the running app (CLAUDE.md rule 11). The fixture "today" is 2 Dec 2026.

Scenarios switch individual behaviours so each evaluation case has a known expected outcome:
- `stale`: set of (commodity, city) whose latest price is 9 days old
- `amis_delayed`: the AMIS source as a whole is delayed
- `no_model`: no forecast model has passed the gate (forecasts unavailable)
- `fail`: every data call raises GatewayError (database down)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import mean
from typing import Any

from ai.tools.gateway import (CatalogCity, CatalogCommodity, CatalogMarket, CatalogView, GatewayError,
                              GatewayNotFound)

TODAY = date(2026, 12, 2)

COMMODITIES = [
    CatalogCommodity("tomato", "Tomato", "ٹماٹر", "vegetable", ("tamatar",)),
    CatalogCommodity("onion", "Onion", "پیاز", "vegetable", ("pyaz", "piyaz")),
    CatalogCommodity("potato", "Potato", "آلو", "vegetable", ("aloo", "alu")),
    CatalogCommodity("potato_store", "Potato (store)", "آلو اسٹور", "vegetable", ()),
    CatalogCommodity("wheat", "Wheat (grain)", "گندم", "grain", ("gandum",), has_data=False),
    CatalogCommodity("sugar", "Sugar", "چینی", "processed", ("cheeni",)),
    CatalogCommodity("rice_irri", "Rice IRRI", "چاول اری", "grain", ()),
    CatalogCommodity("rice_basmati_super", "Rice Basmati Super (new)", "باسمتی سپر", "grain", ()),
    CatalogCommodity("chicken_broiler_live", "Chicken (broiler, live)", "مرغی", "poultry", ("murghi",)),
    CatalogCommodity("cauliflower", "Cauliflower", "پھول گوبھی", "vegetable", ("gobhi", "phool gobhi")),
    CatalogCommodity("okra", "Okra (lady finger)", "بھنڈی توری", "vegetable", ("bhindi",)),
]
CITIES = [CatalogCity("lahore", "Lahore", "لاہور"), CatalogCity("faisalabad", "Faisalabad", "فیصل آباد"),
          CatalogCity("multan", "Multan", "ملتان")]
MARKETS = [m for c in CITIES for m in (CatalogMarket(f"{c.code}_amis", c.code, "wholesale"),
                                       CatalogMarket(f"{c.code}_pbs_spi", c.code, "retail"))]

# base wholesale price (fixture) per (commodity, city); series not listed here have no data
BASE: dict[tuple[str, str], float] = {
    ("tomato", "lahore"): 105.5, ("tomato", "faisalabad"): 98.0, ("tomato", "multan"): 92.25,
    ("onion", "lahore"): 120.0, ("onion", "faisalabad"): 116.5, ("onion", "multan"): 111.0,
    ("potato", "lahore"): 62.0, ("potato", "faisalabad"): 58.5, ("potato", "multan"): 55.0,
    ("sugar", "lahore"): 148.0, ("rice_irri", "lahore"): 210.0, ("cauliflower", "lahore"): 74.0,
}
RETAIL_BASE: dict[tuple[str, str], float] = {("chicken_broiler_live", "lahore"): 520.0}
# market overview (fixture): growth % per year over 5 years, weekly-move size % over 3 years, cheapest and dearest
# month, seasonal swing in index points, full years of data
OVERVIEW: dict[str, tuple] = {
    "tomato": (12.4, 9.8, 4, 11, 96.2, 17), "onion": (9.1, 6.3, 3, 10, 71.5, 17),
    "potato": (4.2, 5.1, 2, 9, 48.0, 17), "sugar": (7.6, 1.2, 3, 12, 6.1, 17),
    "rice_irri": (11.0, 0.9, 11, 7, 8.4, 17), "cauliflower": (6.3, 8.7, 2, 8, 88.0, 17),
}
STORAGE = {"potato": [(3, 3, 18.5, 76, 17), (4, 4, 21.0, 71, 17), (12, 2, -4.0, 35, 16)]}
# ADR-0015: forecast-enabled commodities (fixture). Okra is seasonal and out of season on the fixture "today";
# cauliflower is served at 1 and 2 weeks only (its 4-week forecast did not beat the naive one on this series).
FORECAST_SCOPE = {"tomato", "onion", "potato", "wheat", "sugar", "rice_irri", "rice_basmati_super", "cauliflower", "okra"}
OUT_OF_SEASON = {"okra": ("May–Sep", date(2026, 9, 30))}
PARTIAL_HORIZONS = {"cauliflower": ((1, 1.02), (2, 0.97))}


def _price(base: float, day_offset: int) -> float:
    """Deterministic gentle wave, `day_offset` days before the latest price (0 -> the base price itself)."""
    pattern = (0.0, 1.5, -1.0, 2.0, 0.5, -2.5, 1.0)
    return round(base + pattern[day_offset % 7] - day_offset * 0.25, 2)


@dataclass
class FixtureGateway:
    stale: set[tuple[str, str]] = field(default_factory=set)
    amis_delayed: bool = False
    no_model: bool = False
    fail: bool = False
    kind: str = "fixture"

    def today(self) -> date:
        return TODAY

    def catalog(self) -> CatalogView:
        return CatalogView(list(COMMODITIES), list(CITIES), list(MARKETS))

    # ---------------------------------------------------------------- internals
    def _guard(self) -> None:
        if self.fail:
            raise GatewayError("the price database is not reachable right now")

    def _series(self, commodity: str, market: str, price_type: str) -> tuple[str, float, str]:
        self._guard()
        city = market.rsplit("_", 2)[0] if market.endswith("_pbs_spi") else market.removesuffix("_amis")
        base = (RETAIL_BASE if price_type == "retail" else BASE).get((commodity, city))
        if base is None:
            raise GatewayNotFound(f"no {price_type} data for {commodity} in {city}")
        return city, base, "pbs" if price_type == "retail" else "amis"

    def _last_date(self, commodity: str, city: str, source: str) -> date:
        if source == "pbs":
            return TODAY - timedelta(days=5)
        if (commodity, city) in self.stale:
            return TODAY - timedelta(days=9)
        # a delayed source has nothing newer than its own latest date (the series and the source must agree)
        return TODAY - timedelta(days=3) if self.amis_delayed else TODAY

    def _freshness(self, commodity: str, city: str, source: str) -> dict:
        last = self._last_date(commodity, city, source)
        age = (TODAY - last).days
        if source == "pbs":
            status = "fresh"
        elif age > 4:
            status = "stale"
        elif self.amis_delayed or age > 2:
            status = "delayed"
        else:
            status = "fresh"
        return {"status": status, "age_days": age, "latest_observation_date": last, "source": source}

    def _daily(self, commodity: str, market: str, price_type: str, d0: date, d1: date) -> list[dict]:
        city, base, source = self._series(commodity, market, price_type)
        last = self._last_date(commodity, city, source)
        step = 7 if source == "pbs" else 1
        pts, d = [], min(d1, last)
        while d >= d0:
            off = (last - d).days
            pts.append({"date": d, "price": _price(base, off)})
            d -= timedelta(days=step)
        return list(reversed(pts))

    # ---------------------------------------------------------------- protocol
    def latest_price(self, commodity: str, market: str, price_type: str) -> dict[str, Any]:
        city, base, source = self._series(commodity, market, price_type)
        last = self._last_date(commodity, city, source)
        return {"fixture": True, "commodity": commodity, "market": market, "price_type": price_type, "source": source,
                "unit": "pkr_per_kg", "observation": {"date": last, "price": base, "min": round(base - 5, 2),
                                                      "max": round(base + 5, 2)},
                "freshness": self._freshness(commodity, city, source)}

    def price_history(self, commodity: str, market: str, price_type: str, date_from: date, date_to: date,
                      freq: str) -> dict[str, Any]:
        pts = self._daily(commodity, market, price_type, date_from, date_to)
        if not pts:
            raise GatewayNotFound(f"no prices for {commodity} in this period")
        if freq != "D":
            buckets: dict[date, list[float]] = {}
            for p in pts:
                key = p["date"] - timedelta(days=p["date"].weekday()) if freq == "W" else p["date"].replace(day=1)
                buckets.setdefault(key, []).append(p["price"])
            pts = [{"period_start": k, "price": round(mean(v), 2), "n_obs": len(v)} for k, v in sorted(buckets.items())]
        _, _, source = self._series(commodity, market, price_type)
        return {"fixture": True, "commodity": commodity, "market": market, "price_type": price_type, "source": source,
                "unit": "pkr_per_kg", "freq": freq, "points": pts}

    def price_statistics(self, commodity: str, market: str, price_type: str, date_from: date,
                         date_to: date) -> dict[str, Any]:
        pts = self._daily(commodity, market, price_type, date_from, date_to)
        if not pts:
            raise GatewayNotFound(f"no prices for {commodity} in this period")
        vals = [p["price"] for p in pts]
        lo = min(pts, key=lambda p: p["price"])
        hi = max(pts, key=lambda p: p["price"])
        first, last = pts[0], pts[-1]
        _, _, source = self._series(commodity, market, price_type)
        return {"fixture": True, "commodity": commodity, "market": market, "price_type": price_type, "source": source,
                "unit": "pkr_per_kg", "n_obs": len(vals), "mean": round(mean(vals), 2),
                "min": lo["price"], "min_date": lo["date"], "max": hi["price"], "max_date": hi["date"],
                "first": {"date": first["date"], "price": first["price"]}, "last": {"date": last["date"], "price": last["price"]},
                "pct_change": round((last["price"] / first["price"] - 1) * 100, 1)}

    def forecast(self, commodity: str, market: str) -> dict[str, Any]:
        self._guard()
        city = market.removesuffix("_amis")
        if commodity not in FORECAST_SCOPE:
            raise GatewayNotFound(f"{commodity} is not in the forecasting scope")
        base = BASE.get((commodity, city))
        last = self._last_date(commodity, city, "amis") if base else None
        out = {"fixture": True, "commodity": commodity, "market": market, "unit": "pkr_per_kg", "source": "amis",
               "last_observation_date": last}
        if commodity in OUT_OF_SEASON and not self.no_model:
            months, last_seen = OUT_OF_SEASON[commodity]
            return {**out, "status": "out_of_season", "last_observation_date": last_seen, "forecast": None,
                    "reason": f"out of season: AMIS usually publishes it {months}"}
        if self.no_model or base is None:
            reason = ("no forecasting model has passed the evaluation gate yet" if self.no_model
                      else "no recent AMIS prices for this series")
            return {**out, "status": "unavailable", "reason": reason, "forecast": None}
        origin = TODAY - timedelta(days=(TODAY.weekday() - 2) % 7)        # last Wednesday (W-WED week end)
        steps = PARTIAL_HORIZONS.get(commodity, ((1, 1.03), (2, 1.05), (4, 0.98)))
        points = [{"horizon": h, "target_week": origin + timedelta(weeks=h), "yhat": round(base * f, 2)}
                  for h, f in steps]
        return {**out, "status": "served", "reason": "",
                "forecast": {"generated_at": "2026-12-02T15:00", "model": {"name": "fixture_model", "version": "v1"},
                             "origin_week": origin, "based_on_last_observation_date": last, "points": points,
                             "warnings": ["h4_not_better_than_naive"] if commodity in PARTIAL_HORIZONS else []}}

    def data_freshness(self, source: str | None = None, commodity: str | None = None,
                       market: str | None = None) -> dict[str, Any]:
        self._guard()
        amis_last = TODAY - timedelta(days=3) if self.amis_delayed else TODAY
        sources = [
            {"source": "amis", "status": "delayed" if self.amis_delayed else "fresh",
             "age_days": (TODAY - amis_last).days, "latest_observation_date": amis_last},
            {"source": "pbs", "status": "fresh", "age_days": 5, "latest_observation_date": TODAY - timedelta(days=5)},
        ]
        if source:
            sources = [s for s in sources if s["source"] == source]
        series = []
        for (c, city) in BASE:
            m = f"{city}_amis"
            if (commodity and c != commodity) or (market and m != market):
                continue
            f = self._freshness(c, city, "amis")
            series.append({"commodity": c, "market": m, "price_type": "wholesale", **f})
        return {"fixture": True, "sources": sources, "series": series}

    def market_overview(self, market: str) -> dict[str, Any]:
        self._guard()
        city = market.removesuffix("_amis")
        rows = []
        for (c, cty), base in BASE.items():
            if cty != city or c not in OVERVIEW:
                continue
            g, v, cheap, dear, swing, n = OVERVIEW[c]
            com = next(x for x in COMMODITIES if x.code == c)
            rows.append({"commodity": c, "name_en": com.name_en, "name_ur": com.name_ur, "unit": "pkr_per_kg",
                         "latest": {"date": self._last_date(c, city, "amis"), "price": base},
                         "freshness": self._freshness(c, city, "amis")["status"], "growth_5y_pct": g,
                         "volatility_3y_pct": v, "cheapest_month": cheap, "dearest_month": dear, "swing_pct": swing,
                         "n_years": n})
        if not rows:
            raise GatewayNotFound(f"no wholesale prices at {market}")
        return {"fixture": True, "market": market, "source": "amis", "latest_observation_date": TODAY, "rows": rows}

    def storage_record(self, commodity: str, market: str) -> list[dict[str, Any]]:
        self._guard()
        return [{"month": m, "hold": h, "median_pct": med, "share_up": up, "n_years": n}
                for m, h, med, up, n in STORAGE.get(commodity, [])]
