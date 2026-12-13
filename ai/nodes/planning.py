"""Nodes `plan_tools`, `execute_tools`, `validate_evidence` (docs/LANGGRAPH_DESIGN.md §2).

The LLM may propose tool calls (tool calling with the six tool schemas). Its proposal is used only if every call
is valid, stays within the resolved commodity/cities, and covers every intent; otherwise the deterministic
intent -> tool plan is used. Tools always run in code, never inside the model.
"""

from __future__ import annotations

import logging
import os

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ai.prompts import PLAN_SYSTEM
from ai.schemas import AnalystState, EvidenceReport, Resolved, ToolCall
from ai.tools.gateway import CatalogView, ZariyaDataGateway
from ai.tools.registry import ToolArgError, run_tool, tool_specs, validate_args

log = logging.getLogger(__name__)

# which tool answers which intent (used to check the model's plan and to build the fallback plan)
INTENT_TOOLS = {
    "latest_price": {"get_latest_price", "compare_markets"},
    "compare_markets": {"compare_markets"},
    "history": {"get_price_history"},
    "statistics": {"get_price_statistics"},
    "forecast": {"get_forecast"},
    "freshness": {"get_data_freshness"},
    "market_overview": {"get_market_overview"},
}


def rules_plan(intents: list[str], r: Resolved) -> list[ToolCall]:
    calls: list[ToolCall] = []
    pt = {"price_type": r.price_type}

    def add(name: str, **args):
        tc = ToolCall(name=name, args=args, planned_by="rules")
        if tc not in calls:
            calls.append(tc)

    for intent in intents:
        if intent in ("latest_price", "compare_markets") and r.commodity:
            if len(r.cities) >= 2:
                add("compare_markets", commodity=r.commodity, cities=r.cities, **pt)
            elif r.cities:
                add("get_latest_price", commodity=r.commodity, city=r.cities[0], **pt)
        elif intent in ("history", "statistics") and r.commodity:
            name = "get_price_history" if intent == "history" else "get_price_statistics"
            for city in r.cities:
                add(name, commodity=r.commodity, city=city, period=r.period or "last_4_weeks", **pt)
        elif intent == "forecast" and r.commodity:
            for city in r.cities:
                add("get_forecast", commodity=r.commodity, city=city)
        elif intent == "market_overview" and r.cities:
            for city in r.cities:
                add("get_market_overview", city=city, **({"commodity": r.commodity} if r.commodity else {}))
        elif intent == "freshness":
            args = {}
            if r.commodity:
                args["commodity"] = r.commodity
            if len(r.cities) == 1 and not r.cities_defaulted:
                args["city"] = r.cities[0]
            add("get_data_freshness", **args)
    return calls


def _accept(calls: list[ToolCall], intents: list[str], r: Resolved) -> str | None:
    """Why the model's plan is rejected, or None if it is acceptable."""
    if not calls:
        return "no tool calls"
    used = {c.name for c in calls}
    for intent in intents:
        if intent in INTENT_TOOLS and not (INTENT_TOOLS[intent] & used):
            return f"intent {intent} not covered"
    for c in calls:
        if c.args.get("commodity") not in (None, r.commodity):
            return f"{c.name}: commodity outside the question"
        cities = c.args.get("cities") or ([c.args["city"]] if c.args.get("city") else [])
        if any(x not in r.cities for x in cities):
            return f"{c.name}: city outside the question"
    return None


def plan_tools(state: AnalystState, llm: BaseChatModel | None) -> dict:
    intents, r = state["understanding"].intents, state["resolved"]
    fallback = rules_plan(intents, r)
    if llm is None or os.environ.get("ASSISTANT_LLM_PLANNING", "true").lower() == "false":
        return {"tool_calls": fallback}
    try:
        prompt = PLAN_SYSTEM.format(commodity=r.commodity, cities=", ".join(r.cities) or "none",
                                    price_type=r.price_type, period=r.period or "none", intents=", ".join(intents))
        msg = llm.bind_tools(tool_specs(), tool_choice="auto").invoke(
            [SystemMessage(prompt), HumanMessage(state["query"])])
        calls = []
        for tc in getattr(msg, "tool_calls", None) or []:
            calls.append(ToolCall(name=tc["name"], args=validate_args(tc["name"], tc.get("args") or {}), planned_by="llm"))
        reason = _accept(calls, intents, r)
    except ToolArgError as e:
        reason = str(e)
    except Exception as e:  # noqa: BLE001 - model/network failure -> deterministic plan
        reason = f"model error {type(e).__name__}"
    if reason:
        log.info("plan_tools: using rule plan (%s)", reason)
        return {"tool_calls": fallback, "errors": [*state.get("errors", []), f"plan: {reason}"]}
    return {"tool_calls": _complete(calls, fallback)}


def _key(c: ToolCall) -> tuple:
    if c.name == "get_data_freshness":
        return (c.name,)
    return (c.name, c.args.get("commodity"), c.args.get("city") or tuple(c.args.get("cities") or ()))


def _complete(calls: list[ToolCall], fallback: list[ToolCall]) -> list[ToolCall]:
    """The model's plan plus the rule-plan calls it left out for the same tool, e.g. a per-city forecast it made for
    Lahore only when the question covers three cities (Groq gpt-oss-120b, 2026-12-11)."""
    names, have = {c.name for c in calls}, {_key(c) for c in calls}
    return calls + [c for c in fallback if c.name in names and _key(c) not in have]


def execute_tools(state: AnalystState, gw: ZariyaDataGateway, cat: CatalogView) -> dict:
    return {"tool_results": [run_tool(gw, cat, c.name, c.args) for c in state["tool_calls"]]}


def _freshness_rows(res) -> list[dict]:
    d = res.data or {}
    if res.name == "compare_markets":
        return [{"city": m["city"], **m["freshness"]} for m in d.get("markets", []) if m.get("ok") and m.get("freshness")]
    if res.name == "get_latest_price" and d.get("freshness"):
        return [{"city": d.get("city"), **d["freshness"]}]
    return []


def validate_evidence(state: AnalystState) -> dict:
    ev = EvidenceReport()
    for res in state["tool_results"]:
        if not res.ok and res.name == "get_forecast" and res.not_found:
            # outside the forecasting scope: a forecast cannot exist, which is not missing price data
            ev.forecast_unavailable.append({"city": res.args.get("city"), "reason": res.error})
            continue
        if not res.ok:
            (ev.missing if res.not_found else ev.tool_errors).append(
                {"tool": res.name, "args": res.args, "error": res.error} if res.not_found else res.error)
            continue
        d = res.data or {}
        if res.name == "get_forecast":
            if d.get("forecast"):
                ev.has_forecast = True
            else:
                ev.forecast_unavailable.append({"city": d.get("city"), "reason": d.get("reason"),
                                                "last_observation_date": d.get("last_observation_date")})
        else:
            ev.has_actuals = True
        if res.name == "compare_markets":
            ev.missing += [{"tool": res.name, "city": m["city"], "error": m.get("error")}
                           for m in d.get("markets", []) if not m.get("ok")]
        for f in _freshness_rows(res):
            if f.get("status") in ("delayed", "stale", "source_unavailable"):
                ev.stale.append(f)
    return {"evidence": ev}
