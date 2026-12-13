"""`ZariyaDataGateway`: the only way the analyst reaches data (ARCHITECTURE §7).

The protocol is deliberately small and read-only. Implementations:
- `apps.assistant.gateway.DjangoServiceGateway` (production): the same Django service functions the REST API uses.
- `ai.tools.fixture_gateway.FixtureGateway` (tests/evaluation): deterministic fixtures, labelled as fixtures.

Every method returns plain JSON-like dicts. A series that has no data raises `GatewayNotFound` (the analyst says
so); anything else that goes wrong raises `GatewayError`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol


class GatewayError(RuntimeError):
    """A data request failed (database down, bad arguments...). The message is safe to show."""


class GatewayNotFound(GatewayError):
    """The series exists in the question but Zariya has no data for it."""


@dataclass(frozen=True)
class CatalogCommodity:
    code: str
    name_en: str
    name_ur: str = ""
    category: str = ""
    aliases: tuple[str, ...] = ()
    has_data: bool = True        # any price observation at all (suggestions list these first)


@dataclass(frozen=True)
class CatalogCity:
    code: str
    name_en: str
    name_ur: str = ""


@dataclass(frozen=True)
class CatalogMarket:
    code: str
    city: str
    price_type: str        # wholesale | retail


@dataclass
class CatalogView:
    commodities: list[CatalogCommodity] = field(default_factory=list)
    cities: list[CatalogCity] = field(default_factory=list)
    markets: list[CatalogMarket] = field(default_factory=list)

    def market_for(self, city: str, price_type: str) -> str | None:
        for m in self.markets:
            if m.city == city and m.price_type == price_type:
                return m.code
        return None

    def city_of_market(self, market: str) -> CatalogCity | None:
        m = next((m for m in self.markets if m.code == market), None)
        return next((c for c in self.cities if m and c.code == m.city), None)

    def commodity(self, code: str) -> CatalogCommodity | None:
        return next((c for c in self.commodities if c.code == code), None)


class ZariyaDataGateway(Protocol):
    kind: str          # "django" | "fixture" (recorded in traces and answers)

    def today(self) -> date: ...

    def catalog(self) -> CatalogView: ...

    def latest_price(self, commodity: str, market: str, price_type: str) -> dict[str, Any]: ...

    def price_history(self, commodity: str, market: str, price_type: str, date_from: date, date_to: date,
                      freq: str) -> dict[str, Any]: ...

    def price_statistics(self, commodity: str, market: str, price_type: str, date_from: date,
                         date_to: date) -> dict[str, Any]: ...

    def forecast(self, commodity: str, market: str) -> dict[str, Any]: ...

    def data_freshness(self, source: str | None = None, commodity: str | None = None,
                       market: str | None = None) -> dict[str, Any]: ...

    def market_overview(self, market: str) -> dict[str, Any]:
        """Every commodity at one market for planning: {"market", "source", "latest_observation_date", "rows": [
        {"commodity", "name_en", "name_ur", "unit", "latest": {"date", "price"}, "freshness", "growth_5y_pct",
        "volatility_3y_pct", "cheapest_month", "dearest_month", "swing_pct", "n_years"}]} (the Market report's numbers)."""
        ...

    def storage_record(self, commodity: str, market: str) -> list[dict[str, Any]]:
        """Past buy-and-hold outcomes: [{"month", "hold", "median_pct", "share_up", "n_years"}] (Market report)."""
        ...
