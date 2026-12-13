"""Typed state and data shapes of the AI Market Analyst (docs/LANGGRAPH_DESIGN.md §3).

Pydantic models for everything that crosses a boundary (LLM structured output, tool arguments, the API answer);
the graph state itself is a TypedDict, as LangGraph expects.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

Language = Literal["en", "ur"]
Intent = Literal["latest_price", "history", "statistics", "compare_markets", "forecast", "freshness", "market_overview",
                 "out_of_scope"]
PriceType = Literal["wholesale", "retail"]
Period = Literal["last_7_days", "last_4_weeks", "last_month", "last_3_months", "last_year"]
Mode = Literal["llm", "template", "clarify", "error"]

INTENTS: tuple[str, ...] = ("latest_price", "history", "statistics", "compare_markets", "forecast", "freshness",
                            "market_overview", "out_of_scope")


class Understanding(BaseModel):
    """What the question asks, with names exactly as the user wrote them (resolved against the catalog later)."""

    intents: list[Intent] = Field(default_factory=list, description="One or more of the intents; usually one.")
    commodity: str | None = Field(None, description="Commodity as written by the user (any language), or null.")
    cities: list[str] = Field(default_factory=list, description="Cities as written by the user; empty if none named.")
    price_type: PriceType | None = Field(None, description="'retail' only if the user asks for retail/shop prices.")
    period: Period | None = Field(None, description="Time window for history/statistics questions.")
    horizon_weeks: int | None = Field(None, description="Forecast horizon in weeks (1, 2 or 4) if asked.")


class Resolved(BaseModel):
    """Catalog codes for the question. `markets` are market codes, one per city, in the city order of the catalog."""

    commodity: str | None = None
    commodity_name_en: str | None = None
    commodity_name_ur: str | None = None
    cities: list[str] = Field(default_factory=list)
    markets: list[str] = Field(default_factory=list)
    price_type: PriceType = "wholesale"
    period: Period | None = None
    horizon_weeks: int | None = None
    cities_defaulted: bool = False      # no city named -> all covered cities


class Clarification(BaseModel):
    reason: Literal["unknown_commodity", "ambiguous_commodity", "unknown_city", "missing_commodity", "out_of_scope"]
    options: list[str] = Field(default_factory=list)
    asked: str | None = None


class ToolCall(BaseModel):
    name: str
    args: dict[str, Any]
    planned_by: Literal["llm", "rules"] = "rules"


class ToolResult(BaseModel):
    name: str
    args: dict[str, Any]
    ok: bool
    data: Any = None
    error: str | None = None
    not_found: bool = False


class EvidenceReport(BaseModel):
    stale: list[dict[str, Any]] = Field(default_factory=list)            # series whose latest price is not current
    missing: list[dict[str, Any]] = Field(default_factory=list)          # tool calls that found no data
    forecast_unavailable: list[dict[str, Any]] = Field(default_factory=list)
    tool_errors: list[str] = Field(default_factory=list)
    has_actuals: bool = False
    has_forecast: bool = False


class Fact(BaseModel):
    """One number shown to the user as a card, always with its date and source. `kind` keeps actual and forecast
    apart in the UI."""

    kind: Literal["actual", "forecast", "statistic"]
    label: str
    value: float | None
    unit: str = "pkr_per_kg"           # unit code from the tool result (bananas: pkr_per_dozen)
    date: dt.date | None = None
    source: str | None = None
    freshness: str | None = None
    age_days: int | None = None
    note: str | None = None


class AnalystAnswer(BaseModel):
    text: str
    language: Language
    mode: Mode
    facts: list[Fact] = Field(default_factory=list)
    tools_used: list[ToolCall] = Field(default_factory=list)
    flags: dict[str, bool] = Field(default_factory=dict)
    model: str | None = None
    prompt_version: str | None = None
    numbers_verified: bool = False


class AnalystState(TypedDict, total=False):
    query: str
    language: Language
    today: dt.date
    understanding: Understanding
    understood_by: Literal["llm", "rules"]
    resolved: Resolved
    clarification: Clarification | None
    tool_calls: list[ToolCall]
    tool_results: list[ToolResult]
    evidence: EvidenceReport
    draft_answer: str | None
    unverified_numbers: list[str]
    attempts: int
    answer: AnalystAnswer
    errors: list[str]
