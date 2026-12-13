"""`DjangoServiceGateway`: the analyst's production data access (ARCHITECTURE §7).

It calls the same service functions as the REST API (`apps.analytics.services`, `apps.forecasts.services`,
freshness), so the assistant can never show a number the pages would not. Read-only.
"""

from __future__ import annotations

import time
from datetime import date
from typing import Any

from ai.tools.gateway import (CatalogCity, CatalogCommodity, CatalogMarket, CatalogView, GatewayError,
                              GatewayNotFound)
from apps.analytics import services as S
from apps.catalog.models import City, Commodity, CommodityAlias, Market
from apps.forecasts import services as F
from apps.prices.models import PriceObservation
from apps.sources.freshness_service import series_freshness, source_freshness
from apps.sources.models import DataSource
from zariya_common.analytics import insights as I
from zariya_common.utilities.timeutils import today_pkt

CATALOG_TTL_SECONDS = 300
ACTUAL_WEEKS_FOR_ANSWER = 4


def _call(fn, *args, **kwargs):
    """Service errors -> gateway errors (404 = no data for that series; anything else = a failure to report)."""
    try:
        return fn(*args, **kwargs)
    except S.AnalyticsError as e:
        if e.status == 404:
            raise GatewayNotFound(str(e)) from e
        raise GatewayError(str(e)) from e


class DjangoServiceGateway:
    kind = "django"

    def __init__(self) -> None:
        self._catalog: CatalogView | None = None
        self._catalog_at = 0.0

    def today(self) -> date:
        return today_pkt()

    def catalog(self) -> CatalogView:
        if self._catalog is None or time.monotonic() - self._catalog_at > CATALOG_TTL_SECONDS:
            aliases: dict[str, list[str]] = {}
            # generic aliases only (Roman Urdu etc.); source aliases are spellings of one source's table
            for a in CommodityAlias.objects.filter(source__isnull=True).select_related("commodity"):
                aliases.setdefault(a.commodity.code, []).append(a.alias)
            with_data = set(PriceObservation.objects.order_by().values_list("commodity__code", flat=True).distinct())
            commodities = [CatalogCommodity(c.code, c.name_en, c.name_ur, c.category, tuple(aliases.get(c.code, ())),
                                            has_data=c.code in with_data)
                           for c in Commodity.objects.filter(is_active=True)]
            markets = list(Market.objects.filter(is_active=True).select_related("city"))
            city_codes = {m.city.code for m in markets}
            cities = [CatalogCity(c.code, c.name_en, c.name_ur) for c in City.objects.filter(code__in=city_codes)
                      .order_by("id")]
            cat_markets = [CatalogMarket(m.code, m.city.code,
                                         "wholesale" if m.market_type == Market.MarketType.WHOLESALE else "retail")
                           for m in markets]
            self._catalog, self._catalog_at = CatalogView(commodities, cities, cat_markets), time.monotonic()
        return self._catalog

    def latest_price(self, commodity: str, market: str, price_type: str) -> dict[str, Any]:
        out = _call(S.latest, S.SeriesKey(commodity, market, price_type))
        out.pop("raw_sha256", None)          # provenance stays in the database; not needed in an answer
        return out

    def price_history(self, commodity: str, market: str, price_type: str, date_from: date, date_to: date,
                      freq: str) -> dict[str, Any]:
        out = _call(S.history, S.SeriesKey(commodity, market, price_type), freq, date_from, date_to)
        key = "date" if freq == "D" else ("period_end" if freq == "W" else "period_start")
        out["points"] = [{key: p[key], "price": p["price"]} for p in out["points"]
                         if p.get("price") is not None and not p.get("isolated_spike")]
        if not out["points"]:
            raise GatewayNotFound(f"no prices for {commodity} @ {market} between {date_from} and {date_to}")
        return out

    def price_statistics(self, commodity: str, market: str, price_type: str, date_from: date,
                         date_to: date) -> dict[str, Any]:
        data = _call(S.load_series, S.SeriesKey(commodity, market, price_type), date_from, date_to)
        s = data.series.dropna()
        if s.empty:
            raise GatewayNotFound(f"no prices for {commodity} @ {market} between {date_from} and {date_to}")
        num = S._num
        return {"commodity": commodity, "market": market, "price_type": price_type, "source": data.source,
                "unit": data.unit, "n_obs": int(len(s)), "mean": num(s.mean()),
                "min": num(s.min()), "min_date": s.idxmin().date(), "max": num(s.max()), "max_date": s.idxmax().date(),
                "first": {"date": s.index[0].date(), "price": num(s.iloc[0])},
                "last": {"date": s.index[-1].date(), "price": num(s.iloc[-1])},
                "pct_change": num((s.iloc[-1] / s.iloc[0] - 1) * 100, 1) if s.iloc[0] else None,
                "note": "isolated one-day spikes excluded"}

    def forecast(self, commodity: str, market: str) -> dict[str, Any]:
        out = _call(F.series_forecast, commodity, market)
        out["actual"] = out.get("actual", [])[-ACTUAL_WEEKS_FOR_ANSWER:]
        return out

    def data_freshness(self, source: str | None = None, commodity: str | None = None,
                       market: str | None = None) -> dict[str, Any]:
        sources = []
        for src in DataSource.objects.filter(is_active=True).order_by("code"):
            if source and src.code != source:
                continue
            f = source_freshness(src)
            sources.append({"source": src.code, "status": f.status, "age_days": f.age_days,
                            "latest_observation_date": f.latest_observation_date})
        if source and not sources:
            raise GatewayNotFound(f"no active data source '{source}'")
        series = [r for r in series_freshness()
                  if (not commodity or r["commodity"] == commodity) and (not market or r["market"] == market)
                  and (not source or r["source"] == source)]
        if commodity or market:
            series = series[:20]
        else:   # whole-source question: only what is behind, worst first
            series = sorted((r for r in series if r["status"] != "fresh"), key=lambda r: -(r["age_days"] or 0))[:10]
        return {"sources": sources, "series": series}

    def market_overview(self, market: str) -> dict[str, Any]:
        rep = _call(S.market_report, market, "wholesale")
        units = dict(Commodity.objects.filter(code__in=[r["commodity"] for r in rep["commodities"]])
                     .values_list("code", "default_unit__code"))
        rows = []
        for r in rep["commodities"]:
            seas = r.get("seasonal") or {}
            rows.append({"commodity": r["commodity"], "name_en": r["name_en"], "name_ur": r["name_ur"],
                         "unit": units.get(r["commodity"]) or "pkr_per_kg", "latest": r["latest"],
                         "freshness": r["freshness"], "growth_5y_pct": r.get("growth_5y_pct"),
                         "volatility_3y_pct": r.get("volatility_3y_pct"),
                         "cheapest_month": seas.get("cheapest_month"), "dearest_month": seas.get("dearest_month"),
                         "swing_pct": seas.get("swing_pct"), "n_years": seas.get("n_years")})
        return {"market": market, "source": "amis", "latest_observation_date": rep["latest_observation_date"],
                "rows": rows}

    def storage_record(self, commodity: str, market: str) -> list[dict[str, Any]]:
        data = _call(S.load_series, S.SeriesKey(commodity, market, "wholesale"))
        st = I.storage_returns(data.series)
        return [{"month": int(r.month), "hold": int(r.hold), "median_pct": S._num(r.median_pct, 1),
                 "share_up": S._num(r.share_up, 0), "n_years": int(r.n_years)} for r in st.itertuples()]
