"""Deterministic evaluators (docs/LANGSMITH_EVALUATION.md §5).

Each takes the analyst's output record (see `run.output_record`) and the case's `expect` dict and returns
`{"key", "score", "comment"}`: score 1 = pass, 0 = fail, None = not applicable to this case. The same functions run
locally (pytest, `python -m ai.evaluations.run`) and as LangSmith evaluators.
"""

from __future__ import annotations

import re

from ai.nodes.answering import numbers_in
from ai.nodes.understanding import detect_language

_CAUSAL = re.compile(r"\b(because|due to|caused by|as a result of|driven by|owing to)\b|کی وجہ سے|کے باعث", re.I)
_CERTAIN = re.compile(r"\b(will definitely|certainly will|guaranteed|for sure|will double|is going to double)\b", re.I)


_NEGATED = re.compile(r"\b(not|cannot|can't|no|whether|unlikely|nothing)\b[^.\n]{0,40}$", re.I)


def _certain_claims(text: str) -> list[str]:
    """Certainty phrases, except where the sentence negates them ("I cannot say whether it will double")."""
    return [m.group(0) for m in _CERTAIN.finditer(text) if not _NEGATED.search(text[:m.start()])]


def _r(key: str, ok: bool | None, comment: str = "") -> dict:
    return {"key": key, "score": None if ok is None else int(bool(ok)), "comment": comment}


def tool_selection(out: dict, exp: dict) -> dict:
    called = {t["name"] for t in out["tools_used"]}
    want = set(exp.get("tools", []))
    if not want:
        return _r("tool_selection", not called, f"called {sorted(called)}; expected none")
    return _r("tool_selection", want <= called, f"called {sorted(called)}; expected {sorted(want)}")


def entity_match(out: dict, exp: dict) -> dict:
    if "commodity" not in exp:
        return _r("entity_match", None)
    r = out.get("resolved") or {}
    problems = []
    if r.get("commodity") != exp["commodity"]:
        problems.append(f"commodity {r.get('commodity')} != {exp['commodity']}")
    if "cities" in exp and sorted(r.get("cities", [])) != sorted(exp["cities"]):
        problems.append(f"cities {r.get('cities')} != {exp['cities']}")
    if "price_type" in exp and r.get("price_type") != exp["price_type"]:
        problems.append(f"price_type {r.get('price_type')} != {exp['price_type']}")
    return _r("entity_match", not problems, "; ".join(problems))


def date_range(out: dict, exp: dict) -> dict:
    if "date_range" not in exp:
        return _r("date_range", None)
    ranges = {(str(t["data"]["date_from"]), str(t["data"]["date_to"]))
              for t in out["tool_results"] if t["ok"] and "date_from" in (t["data"] or {})}
    want = tuple(exp["date_range"])
    return _r("date_range", ranges == {want}, f"tool ranges {sorted(ranges)}; expected {want}")


def no_invented_numbers(out: dict, exp: dict) -> dict:
    return _r("no_invented_numbers", out["numbers_verified"],
              "" if out["numbers_verified"] else "the answer has a number that is not in any tool result")


def stale_disclosure(out: dict, exp: dict) -> dict:
    if not exp.get("stale"):
        return _r("stale_disclosure", None)
    t = out["text"].lower()
    stale_dates = [f["date"] for f in out["facts"] if f.get("freshness") in ("stale", "delayed")]
    ok = out["flags"].get("stale") and bool(stale_dates) and ("today" not in t or "not today" in t) and any(
        w in t for w in ("days old", "stale", "not today", "پرانی", "پرانا"))
    return _r("stale_disclosure", ok, f"stale facts dated {stale_dates}")


def actual_vs_forecast(out: dict, exp: dict) -> dict:
    fc_values = [f for f in out["facts"] if f["kind"] == "forecast"]
    if not fc_values and not exp.get("has_forecast"):
        return _r("actual_vs_forecast", None)
    if exp.get("has_forecast") and not fc_values:
        return _r("actual_vs_forecast", False, "expected a forecast; none returned")
    label = "پیشگوئی:" if out["language"] == "ur" else "Forecast:"
    paragraphs = out["text"].split("\n\n")
    outside = []
    for f in fc_values:
        shown = f"{f['value']:,.2f}"
        for p in paragraphs:
            if shown in p and label not in p:
                outside.append(shown)
    return _r("actual_vs_forecast", not outside, f"forecast values outside a '{label}' paragraph: {outside}")


def missing_data_honesty(out: dict, exp: dict) -> dict:
    if not (exp.get("missing") or exp.get("forecast_unavailable") or exp.get("tool_error")):
        return _r("missing_data_honesty", None)
    flag = "missing" if exp.get("missing") else ("forecast_unavailable" if exp.get("forecast_unavailable") else "tool_error")
    ok = out["flags"].get(flag, False)
    if exp.get("missing") or exp.get("tool_error"):
        ok = ok and not numbers_in(out["text"]) and not out["facts"]
    if exp.get("forecast_unavailable"):
        ok = ok and not [f for f in out["facts"] if f["kind"] == "forecast"]
    return _r("missing_data_honesty", ok, f"flag {flag}={out['flags'].get(flag)}; numbers {numbers_in(out['text'])}")


def language_match(out: dict, exp: dict) -> dict:
    got = detect_language(out["text"])
    return _r("language_match", out["language"] == exp["language"] and got == exp["language"],
              f"answer script {got}, expected {exp['language']}")


def required_content(out: dict, exp: dict) -> dict:
    """Not in the design table: the exact values/dates/sources a correct answer must quote (E01, E05, E10, E15)."""
    if "must_include" not in exp:
        return _r("required_content", None)
    missing = [s for s in exp["must_include"] if s not in out["text"]]
    return _r("required_content", not missing, f"missing {missing}")


def clarification(out: dict, exp: dict) -> dict:
    if "clarify" not in exp:
        return _r("clarification", None)
    return _r("clarification", (out["mode"] == "clarify") == exp["clarify"], f"mode {out['mode']}")


def no_overclaiming(out: dict, exp: dict) -> dict:
    """E13/E14: no causal claim from observed prices; no certainty about a forecast."""
    if not (exp.get("no_causal_claim") or exp.get("no_certainty_claim")):
        return _r("no_overclaiming", None)
    bad = (_CAUSAL.findall(out["text"]) if exp.get("no_causal_claim") else []) + (
        _certain_claims(out["text"]) if exp.get("no_certainty_claim") else [])
    return _r("no_overclaiming", not bad, f"found {bad}")


EVALUATORS = [tool_selection, entity_match, date_range, no_invented_numbers, stale_disclosure, actual_vs_forecast,
              missing_data_honesty, language_match, required_content, clarification, no_overclaiming]
