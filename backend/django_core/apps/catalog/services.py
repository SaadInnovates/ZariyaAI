"""Build the pipeline `Catalog` from the database, so edits in Django Admin take effect on the next run."""

from __future__ import annotations

from pipelines.processing.catalog import Catalog

from apps.catalog.models import CommodityAlias, Market, MarketAlias, Unit, UnitAlias, Commodity


def build_catalog(*, active_only: bool = True) -> Catalog:
    commodities = Commodity.objects.select_related("default_unit")
    if active_only:
        commodities = commodities.filter(is_active=True)
    active_codes = set(commodities.values_list("code", flat=True))
    markets = Market.objects.select_related("city")
    if active_only:
        markets = markets.filter(is_active=True)
    market_codes = set(markets.values_list("code", flat=True))
    return Catalog(
        units=[{"code": u.code, "dimension": u.dimension,
                "kg_per_unit": float(u.kg_per_unit) if u.kg_per_unit is not None else None}
               for u in Unit.objects.all()],
        unit_aliases=[{"source": a.source.code, "alias": a.alias, "unit": a.unit.code}
                      for a in UnitAlias.objects.select_related("source", "unit")],
        commodities=[{"code": c.code} for c in commodities],
        commodity_aliases=[{"source": a.source.code if a.source else None, "alias": a.alias, "commodity": a.commodity.code}
                           for a in CommodityAlias.objects.select_related("source", "commodity")
                           if a.commodity.code in active_codes],
        markets=[{"code": m.code, "city": m.city.code} for m in markets],
        market_aliases=[{"source": a.source.code, "alias": a.alias, "market": a.market.code}
                        for a in MarketAlias.objects.select_related("source", "market")
                        if a.market.code in market_codes],
    )
