"""The six read-only analyst tools (docs/LANGGRAPH_DESIGN.md §4).

Arguments are strict Pydantic models using catalog codes (`tomato`, `lahore`); the tools map a city and price type
to its market through the catalog, so a model never has to know market codes. Every result is JSON-like and keeps
provenance (source, observation dates, freshness, `is_forecast`).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ai.schemas import Period, ToolResult
from ai.tools.gateway import CatalogView, GatewayError, GatewayNotFound, ZariyaDataGateway


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LatestPriceArgs(_Args):
    """Latest observed price of one commodity in one city."""
    commodity: str = Field(description="Catalog commodity code, e.g. 'tomato'.")
    city: str = Field(description="Catalog city code, e.g. 'lahore'.")
    price_type: Literal["wholesale", "retail"] = "wholesale"


class HistoryArgs(_Args):
    """Observed prices of one commodity in one city over a recent period."""
    commodity: str
    city: str
    price_type: Literal["wholesale", "retail"] = "wholesale"
    period: Period = "last_4_weeks"


class StatisticsArgs(HistoryArgs):
    """Average, lowest, highest and change of the price over a recent period."""


class CompareArgs(_Args):
    """Latest price of one commodity in several cities, side by side."""
    commodity: str
    cities: list[str] = Field(min_length=2, max_length=6)
    price_type: Literal["wholesale", "retail"] = "wholesale"


class ForecastArgs(_Args):
    """Stored forecast of the weekly average wholesale price 1, 2 and 4 weeks ahead."""
    commodity: str
    city: str


class FreshnessArgs(_Args):
    """How current the data is: per source, or for one commodity/city."""
    source: str | None = Field(None, description="Source code, e.g. 'amis' or 'pbs'.")
    commodity: str | None = None
    city: str | None = None

    @field_validator("source")
    @classmethod
    def _code(cls, v: str | None) -> str | None:
        # models write the name as the user did ("AMIS"); catalog codes are lower case
        return v.strip().lower() or None if v else None


ARGS: dict[str, type[_Args]] = {
    "get_latest_price": LatestPriceArgs,
    "get_price_history": HistoryArgs,
    "get_price_statistics": StatisticsArgs,
    "compare_markets": CompareArgs,
    "get_forecast": ForecastArgs,
    "get_data_freshness": FreshnessArgs,
}
TOOL_NAMES = tuple(ARGS)


class ToolArgError(ValueError):
    pass


# ------------------------------------------------------------------ helpers

def period_range(period: str, today: date) -> tuple[date, date]:
    """Calendar window of a period, ending at `today` (last_month = the previous calendar month)."""
    if period == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    days = {"last_7_days": 7, "last_4_weeks": 28, "last_3_months": 91, "last_year": 365}[period]
    return today - timedelta(days=days - 1), today


def freq_for(period: str) -> str:
    return {"last_3_months": "W", "last_year": "M"}.get(period, "D")


def jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, datetime):
        return x.isoformat(timespec="minutes")
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, Decimal):
        return float(x)
    return x


def _market(cat: CatalogView, city: str, price_type: str) -> str:
    if not any(c.code == city for c in cat.cities):
        raise ToolArgError(f"unknown city '{city}'")
    m = cat.market_for(city, price_type)
    if m is None:
        raise GatewayNotFound(f"no {price_type} market for {city}")
    return m


def _check_commodity(cat: CatalogView, code: str) -> None:
    if cat.commodity(code) is None:
        raise ToolArgError(f"unknown commodity '{code}'")


# ------------------------------------------------------------------ tool bodies

def _latest(gw: ZariyaDataGateway, cat: CatalogView, a: LatestPriceArgs) -> dict:
    _check_commodity(cat, a.commodity)
    out = gw.latest_price(a.commodity, _market(cat, a.city, a.price_type), a.price_type)
    return {"city": a.city, "is_forecast": False, **out}


def _history(gw: ZariyaDataGateway, cat: CatalogView, a: HistoryArgs) -> dict:
    _check_commodity(cat, a.commodity)
    d0, d1 = period_range(a.period, gw.today())
    out = gw.price_history(a.commodity, _market(cat, a.city, a.price_type), a.price_type, d0, d1, freq_for(a.period))
    return {"city": a.city, "period": a.period, "date_from": d0, "date_to": d1, "is_forecast": False, **out}


def _statistics(gw: ZariyaDataGateway, cat: CatalogView, a: StatisticsArgs) -> dict:
    _check_commodity(cat, a.commodity)
    d0, d1 = period_range(a.period, gw.today())
    out = gw.price_statistics(a.commodity, _market(cat, a.city, a.price_type), a.price_type, d0, d1)
    return {"city": a.city, "period": a.period, "date_from": d0, "date_to": d1, "is_forecast": False, **out}


def _compare(gw: ZariyaDataGateway, cat: CatalogView, a: CompareArgs) -> dict:
    _check_commodity(cat, a.commodity)
    rows = []
    for city in dict.fromkeys(a.cities):
        try:
            rows.append({"city": city, "ok": True, **gw.latest_price(a.commodity, _market(cat, city, a.price_type),
                                                                      a.price_type)})
        except GatewayNotFound as e:
            rows.append({"city": city, "ok": False, "error": str(e)})
    if not any(r["ok"] for r in rows):
        raise GatewayNotFound(f"no {a.price_type} prices for {a.commodity} in any of the cities")
    return {"commodity": a.commodity, "price_type": a.price_type, "is_forecast": False, "markets": rows}


def _forecast(gw: ZariyaDataGateway, cat: CatalogView, a: ForecastArgs) -> dict:
    _check_commodity(cat, a.commodity)
    out = gw.forecast(a.commodity, _market(cat, a.city, "wholesale"))
    return {"city": a.city, "is_forecast": True, **out}


def _freshness(gw: ZariyaDataGateway, cat: CatalogView, a: FreshnessArgs) -> dict:
    market = None
    if a.commodity:
        _check_commodity(cat, a.commodity)
    if a.city:
        market = _market(cat, a.city, "wholesale")
    return {"is_forecast": False, **gw.data_freshness(a.source, a.commodity, market)}


BODIES: dict[str, Callable[[ZariyaDataGateway, CatalogView, Any], dict]] = {
    "get_latest_price": _latest, "get_price_history": _history, "get_price_statistics": _statistics,
    "compare_markets": _compare, "get_forecast": _forecast, "get_data_freshness": _freshness,
}


def validate_args(name: str, args: dict) -> dict:
    """Strictly validated arguments (with defaults filled in), or ToolArgError."""
    if name not in ARGS:
        raise ToolArgError(f"unknown tool '{name}'")
    try:
        return ARGS[name].model_validate(args).model_dump()
    except ValidationError as e:
        raise ToolArgError(f"bad arguments for {name}: {e.errors()[0]['msg']}") from e


def run_tool(gw: ZariyaDataGateway, cat: CatalogView, name: str, args: dict) -> ToolResult:
    """Run one tool; never raises. Failures become a ToolResult with ok=False and a message safe to show."""
    try:
        clean = validate_args(name, args)
        data = BODIES[name](gw, cat, ARGS[name].model_validate(clean))
        return ToolResult(name=name, args=clean, ok=True, data=jsonable(data))
    except GatewayNotFound as e:
        return ToolResult(name=name, args=args, ok=False, error=str(e), not_found=True)
    except (GatewayError, ToolArgError) as e:
        return ToolResult(name=name, args=args, ok=False, error=str(e))
    except Exception as e:  # noqa: BLE001 - a tool bug must not break the answer; it is logged and traced
        import logging
        logging.getLogger(__name__).exception("tool %s failed", name)
        return ToolResult(name=name, args=args, ok=False, error=f"internal error in {name} ({type(e).__name__})")


def tool_specs() -> list[dict]:
    """OpenAI-style function specs for `bind_tools` (the model only proposes calls; code runs them)."""
    return [{"type": "function", "function": {"name": n, "description": (m.__doc__ or n).strip(),
                                              "parameters": m.model_json_schema()}} for n, m in ARGS.items()]

