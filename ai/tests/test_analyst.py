"""AI Market Analyst: deterministic nodes, tools, number verification, and the whole graph with fixture data and a
scripted stub model (no network, no API key)."""

from datetime import date

import pytest

from ai.graphs.analyst import Analyst
from ai.nodes.answering import _template_one, allowed_numbers, build_facts, drop_stray_disclaimer, numbers_in, per_unit, unverified
from ai.nodes.understanding import detect_language, match_commodity, rules_understand
from ai.schemas import ToolResult, Understanding
from ai.tests.stub_llm import StubLLM
from ai.tools.fixture_gateway import FixtureGateway
from ai.tools.registry import period_range, run_tool

CAT = FixtureGateway().catalog()


# ------------------------------------------------------------------ understanding

@pytest.mark.parametrize("q, lang", [("Tomato price in Lahore", "en"), ("لاہور میں ٹماٹر کی قیمت", "ur"),
                                     ("Aloo ka rate Lahore mein?", "en")])
def test_language_detection(q, lang):
    assert detect_language(q) == lang


@pytest.mark.parametrize("q, intents, commodity, cities", [
    ("What is the latest wholesale price of tomato in Lahore?", ["latest_price"], "tomato", ["lahore"]),
    ("لاہور میں ٹماٹر کی تازہ ترین قیمت کیا ہے؟", ["latest_price"], "ٹماٹر", ["لاہور"]),
    ("Onion prices in Multan last month", ["history"], "onion", ["multan"]),
    ("Average potato price in Faisalabad over the last 4 weeks", ["statistics"], "potato", ["faisalabad"]),
    ("Compare tomato prices in Lahore, Faisalabad and Multan", ["compare_markets"], "tomato", ["faisalabad", "lahore", "multan"]),
    ("What will the onion price be in Lahore next week?", ["forecast"], "onion", ["lahore"]),
    ("How fresh is the AMIS data?", ["freshness"], None, []),
    ("Aloo ka rate Lahore mein?", ["latest_price"], "aloo", ["lahore"]),
    ("hello", ["out_of_scope"], None, []),
    ("basmati forecast faisalabad", ["forecast"], "basmati", ["faisalabad"]),     # a word inside "Rice Basmati ..."
    ("Which commodity should I invest in?", ["market_overview"], None, []),
    ("mujhe kis mein paisa lagana chahiye lahore mein", ["market_overview"], None, ["lahore"]),
    ("Should I store potato in Multan?", ["market_overview"], "potato", ["multan"]),
    ("Potato (store) price in Lahore", ["latest_price"], "potato store", ["lahore"]),   # "store" in a name is not storage
])
def test_rules_understanding(q, intents, commodity, cities):
    u = rules_understand(q, CAT)
    assert u.intents == intents and u.commodity == commodity and sorted(u.cities) == sorted(cities)


def test_a_word_inside_a_catalog_name_reaches_the_forecast():
    answer, state = Analyst(FixtureGateway()).run("basmati forecast faisalabad")
    assert state["resolved"].commodity == "rice_basmati_super"
    assert [c.name for c in answer.tools_used] == ["get_forecast"]


def test_commodity_matching_prefers_full_names_and_flags_ambiguity():
    assert match_commodity("potato", CAT) == ["potato"]          # not also "Potato (store)"
    assert match_commodity("Tomatoes", CAT) == ["tomato"]
    assert match_commodity("آلو", CAT) == ["potato"]
    assert match_commodity("gandum", CAT) == ["wheat"]
    assert set(match_commodity("rice", CAT)) == {"rice_irri", "rice_basmati_super"}
    assert match_commodity("mango", CAT) == []


# ------------------------------------------------------------------ tools

def test_period_ranges():
    t = date(2026, 12, 2)
    assert period_range("last_month", t) == (date(2026, 11, 1), date(2026, 11, 30))
    assert period_range("last_4_weeks", t) == (date(2026, 11, 5), t)
    assert period_range("last_month", date(2026, 1, 15)) == (date(2025, 12, 1), date(2025, 12, 31))


def test_tools_validate_arguments_and_never_raise():
    gw = FixtureGateway()
    assert run_tool(gw, CAT, "get_latest_price", {"commodity": "tomato", "city": "karachi"}).error == "unknown city 'karachi'"
    assert not run_tool(gw, CAT, "get_latest_price", {"commodity": "tomato", "city": "lahore", "x": 1}).ok
    assert run_tool(gw, CAT, "no_such_tool", {}).error == "unknown tool 'no_such_tool'"
    r = run_tool(gw, CAT, "get_latest_price", {"commodity": "wheat", "city": "multan"})
    assert not r.ok and r.not_found
    r = run_tool(FixtureGateway(fail=True), CAT, "get_latest_price", {"commodity": "tomato", "city": "lahore"})
    assert not r.ok and not r.not_found and "not reachable" in r.error


def test_compare_keeps_cities_without_data():
    r = run_tool(FixtureGateway(), CAT, "compare_markets", {"commodity": "sugar", "cities": ["lahore", "multan"]})
    assert r.ok and [m["ok"] for m in r.data["markets"]] == [True, False]


# ------------------------------------------------------------------ number verification

def test_numbers_are_checked_against_tool_results_with_formatting_tolerance():
    state = {"query": "tomato in Lahore", "tool_results": [ToolResult(
        name="get_latest_price", args={"commodity": "tomato", "city": "lahore"}, ok=True,
        data={"observation": {"date": "2026-12-02", "price": 105.5}, "pct": -8.8})]}
    allowed = allowed_numbers(state)
    assert unverified("Rs 105.50 per kg on 2 Dec 2026, down 8.8%", allowed) == []
    assert unverified("about Rs 106 per kg", allowed) == []                        # rounding of a tool value
    assert unverified("Rs 140 per kg", allowed) == ["140"]                          # invented
    assert numbers_in("قیمت ۱۰۵٫۵ روپے، 1,250.75") == ["105.5", "1,250.75"]
    assert unverified("قیمت ۱۰۵٫۵۰ روپے", allowed) == []



def test_digits_in_model_names_from_the_data_are_not_invented_numbers():
    # found on real data 2026-12-10: every forecast answer naming "chronos3_small 2026-12-04_be016995" failed the check
    state = {"query": "potato forecast Multan", "tool_results": [ToolResult(
        name="get_forecast", args={"commodity": "potato", "city": "multan"}, ok=True,
        data={"forecast": {"model": {"name": "chronos3_small", "version": "2026-12-04_be016995"},
                           "points": [{"horizon": 1, "target_week": "2026-12-16", "yhat": 39.74}]}})]}
    allowed = allowed_numbers(state)
    assert unverified("Rs 39.74 (model chronos3_small 2026-12-04_be016995, 1 week ahead), 16 Dec 2026.", allowed) == []
    assert unverified("Rs 39.74, or Rs 33 next month", allowed) == ["33"]
    assert numbers_in("be016995, then 1,250.") == ["016995", "1,250"]


# ------------------------------------------------------------------ the whole graph

def ask(q, gw=None, llm=None):
    return Analyst(gw or FixtureGateway(), llm, "stub" if llm else None).run(q)


def test_template_answer_without_a_model():
    a, s = ask("What is the latest wholesale price of tomato in Lahore?")
    assert a.mode == "template" and a.numbers_verified
    assert "Rs 105.50" in a.text and "2 Dec 2026" in a.text and "AMIS" in a.text
    assert [f.kind for f in a.facts] == ["actual"] and a.facts[0].value == 105.5
    assert [t.name for t in a.tools_used] == ["get_latest_price"]


def test_urdu_question_gets_an_urdu_answer():
    a, _ = ask("لاہور میں ٹماٹر کی تازہ ترین قیمت کیا ہے؟")
    assert a.language == "ur" and "ٹماٹر" in a.text and "105.50" in a.text and a.numbers_verified


def test_roman_urdu_alias_resolves():
    a, s = ask("Aloo ka rate Lahore mein?")
    assert s["resolved"].commodity == "potato" and "Rs 62.00" in a.text


def test_stale_price_is_never_called_todays_price():
    a, _ = ask("Tomato price in Lahore today", FixtureGateway(stale={("tomato", "lahore")}))
    assert a.flags["stale"] and "23 Nov 2026" in a.text and "not today's price" in a.text


def test_missing_series_gives_no_number():
    a, _ = ask("Wheat price in Multan")
    assert a.flags["missing"] and not a.facts and "no wholesale price data" in a.text
    assert not any(c.isdigit() for c in a.text)


def test_forecast_unavailable_is_said_plainly():
    a, _ = ask("Forecast onion prices in Lahore", FixtureGateway(no_model=True))
    assert a.flags["forecast_unavailable"] and "No forecast is available" in a.text and not a.facts


def test_actual_and_forecast_are_kept_apart():
    a, _ = ask("Show tomato history and next week's forecast for Lahore")
    actual, forecast = a.text.split("\n\nForecast:")
    assert "108.67" not in actual and "108.67" in forecast
    assert {f.kind for f in a.facts} == {"forecast"}


def test_database_down_gives_a_graceful_answer():
    a, _ = ask("Tomato price in Lahore", FixtureGateway(fail=True))
    assert a.mode == "template" and a.flags["tool_error"] and "could not be loaded" in a.text


@pytest.mark.parametrize("q, reason", [("rice price", "ambiguous_commodity"), ("Price of mango", "missing_commodity"),
                                       ("hello", "out_of_scope")])
def test_clarifications(q, reason):
    a, s = ask(q)
    assert a.mode == "clarify" and s["clarification"].reason == reason


# ------------------------------------------------------------------ with a (stub) model

U_TOMATO = Understanding(intents=["latest_price"], commodity="tomato", cities=["Lahore"])
PLAN_TOMATO = [{"name": "get_latest_price", "args": {"commodity": "tomato", "city": "lahore"}}]


def test_model_answer_is_used_when_every_number_checks_out():
    llm = StubLLM([U_TOMATO], [PLAN_TOMATO], ["Tomato in Lahore: Rs 105.50 per kg on 2 Dec 2026 (AMIS Punjab)."])
    a, s = ask("tomato lahore?", llm=llm)
    assert a.mode == "llm" and a.numbers_verified and llm.calls == ["understand", "plan", "answer"]
    assert s["tool_calls"][0].planned_by == "llm"


def test_invented_number_triggers_one_rewrite():
    llm = StubLLM([U_TOMATO], [PLAN_TOMATO], ["Rs 140 per kg.", "Rs 105.50 per kg on 2 Dec 2026."])
    a, s = ask("tomato lahore?", llm=llm)
    assert a.mode == "llm" and s["attempts"] == 2 and "140" in str(llm.seen_messages[1][-1].content)


def test_invented_numbers_twice_fall_back_to_the_template():
    llm = StubLLM([U_TOMATO], [PLAN_TOMATO], ["Rs 140 per kg.", "Rs 145 per kg."])
    a, _ = ask("tomato lahore?", llm=llm)
    assert a.mode == "template" and a.numbers_verified and "Rs 105.50" in a.text and "140" not in a.text


def test_bad_model_plan_is_replaced_by_the_rule_plan():
    bad = [{"name": "get_latest_price", "args": {"commodity": "onion", "city": "lahore"}}]       # wrong commodity
    llm = StubLLM([U_TOMATO], [bad], ["Rs 105.50 per kg on 2 Dec 2026."])
    a, s = ask("tomato lahore?", llm=llm)
    assert s["tool_calls"][0].planned_by == "rules" and s["tool_calls"][0].args["commodity"] == "tomato"
    assert any("commodity outside" in e for e in s["errors"])


def test_model_failures_fall_back_without_breaking():
    llm = StubLLM([RuntimeError("rate limited")], [RuntimeError("x")], [RuntimeError("x")])
    a, s = ask("What is the latest wholesale price of tomato in Lahore?", llm=llm)
    assert s["understood_by"] == "rules" and a.mode == "template" and "Rs 105.50" in a.text


def test_unknown_commodity_from_the_model_is_clarified():
    llm = StubLLM([Understanding(intents=["latest_price"], commodity="mango", cities=["Karachi"])])
    a, s = ask("Price of mango in Karachi", llm=llm)
    assert a.mode == "clarify" and s["clarification"].reason == "unknown_commodity" and llm.calls == ["understand"]


def test_model_saying_out_of_scope_loses_to_a_data_intent_the_parser_found():
    # Groq gpt-oss-120b, 2026-12-10: "How fresh is the AMIS data?" -> out_of_scope -> the user got a suggestion list
    from ai.nodes.understanding import understand
    llm = StubLLM([Understanding(intents=["out_of_scope"])])
    out = understand({"query": "How fresh is the AMIS data?"}, llm, FixtureGateway().catalog())
    assert out["understood_by"] == "llm" and out["understanding"].intents == ["freshness"]


def test_model_answer_spaces_and_hyphens_are_made_plain():
    # Groq gpt-oss-120b wrote "2\u202fDec\u202f2026"
    llm = StubLLM([U_TOMATO], [PLAN_TOMATO], ["Tomato in Lahore: Rs\u00a0105.50 per kg on 2\u202fDec\u202f2026 (AMIS\u2011Punjab)."])
    answer, _ = ask("tomato price in Lahore", llm=llm)
    assert answer.mode == "llm" and "Rs 105.50" in answer.text and "2 Dec 2026" in answer.text and "AMIS-Punjab" in answer.text


def test_forecast_numbers_outside_the_forecast_paragraph_are_rejected():
    # Groq gpt-oss-120b, E14: forecast values in the first paragraph, next to the observed price
    gw = FixtureGateway()
    _, st = ask("tomato forecast Lahore", gw)
    yhat = next(r for r in st["tool_results"] if r.name == "get_forecast").data["forecast"]["points"][0]["yhat"]
    mixed = f"Tomato in Lahore will be Rs {yhat:.2f} next week.\n\nForecast: Rs {yhat:.2f}."
    good = f"Tomato prices are shown below.\n\nForecast: Rs {yhat:.2f} next week."
    from ai.nodes.answering import mixed_forecasts
    assert mixed_forecasts(good, st) == []
    assert len(mixed_forecasts(mixed, st)) == 1


def test_model_plan_is_completed_for_every_city_and_source_codes_are_normalised():
    # real data 2026-12-11: forecast for Lahore only (3 cities asked); source "AMIS" matched nothing
    from ai.nodes.planning import plan_tools
    from ai.schemas import Resolved
    from ai.tools.registry import validate_args
    r = Resolved(commodity="sugar", commodity_name_en="Sugar", cities=["lahore", "faisalabad", "multan"],
                 markets=[], price_type="wholesale", cities_defaulted=True)
    llm = StubLLM(tool_plans=[[{"name": "get_forecast", "args": {"commodity": "sugar", "city": "lahore"}}]])
    out = plan_tools({"query": "sugar forecast", "understanding": Understanding(intents=["forecast"]), "resolved": r}, llm)
    assert [c.args["city"] for c in out["tool_calls"]] == ["lahore", "faisalabad", "multan"]
    assert validate_args("get_data_freshness", {"source": "AMIS"})["source"] == "amis"


def test_out_of_season_answer_always_names_the_months():
    """E18 (2026-12-13): the LLM wrote "out of season" but dropped "May–Sep"; the months come from the tool result
    and are added back, so the answer stays verifiable."""
    u = Understanding(intents=["forecast"], commodity="okra", cities=["Faisalabad"])
    plan = [{"name": "get_forecast", "args": {"commodity": "okra", "city": "faisalabad"}}]
    llm = StubLLM([u], [plan], ["The forecast for okra in Faisalabad is not available because it is out of season."])
    a, _ = ask("Forecast okra price in Faisalabad", llm=llm)
    assert a.mode == "llm" and "May–Sep" in a.text and a.text.count("May–Sep") == 1
    llm = StubLLM([u], [plan], ["No okra forecast for Faisalabad: out of season (AMIS usually publishes it May–Sep)."])
    a, _ = ask("Forecast okra price in Faisalabad", llm=llm)
    assert a.text.count("May–Sep") == 1                        # already there: nothing added


def test_prices_name_their_own_unit():
    assert per_unit("pkr_per_kg", "en") == "per kg" and per_unit("pkr_per_dozen", "en") == "per dozen"
    assert per_unit("pkr_per_dozen", "ur") == "فی درجن" and per_unit(None, "ur") == "فی کلو"
    assert per_unit("PKR per kg", "en") == "per kg"
    banana = ToolResult(name="get_latest_price", ok=True, args={"commodity": "banana", "city": "lahore"},
                        data={"city": "lahore", "source": "amis", "unit": "pkr_per_dozen",
                              "observation": {"date": "2026-12-02", "price": 180.0}, "freshness": {"status": "fresh"}})
    text = _template_one(banana, "Banana", {"lahore": "Lahore"}, "en")
    assert "per dozen" in text and "per kg" not in text
    no_cities = type("Cat", (), {"cities": []})()
    facts = build_facts({"language": "en", "tool_results": [banana]}, no_cities)  # type: ignore[arg-type]
    assert facts[0].unit == "pkr_per_dozen"


# ------------------------------------------------------------------ market overview (what did well; investing)

def test_invest_question_gets_past_growth_risk_and_seasons_with_the_disclaimer():
    a, s = ask("Which commodity should I invest in?")
    assert [t.name for t in a.tools_used] == ["get_market_overview"] and a.mode == "template" and a.numbers_verified
    assert s["resolved"].cities == ["lahore"] and "Lahore mandi" in a.text      # one named mandi when none is given
    assert "Tomato +12.4%" in a.text and "Rice IRRI 0.9%" in a.text and "Apr → Nov" in a.text
    assert "not investment advice" in a.text and "before inflation" in a.text
    assert not any(w in a.text.lower() for w in ("you should", "we recommend", "buy now", "guaranteed"))
    assert not a.facts                                                           # no price cards from an overview


def test_one_commodity_overview_has_its_storage_record():
    a, _ = ask("Should I store potato in Lahore?")
    assert a.numbers_verified and "Potato in the Lahore mandi" in a.text
    assert "bought in Apr and held 4 months" in a.text and "71% of 17 years" in a.text and "+21.0%" in a.text
    assert a.text.rstrip().endswith("taxes are not included.")


def test_urdu_invest_question_gets_the_urdu_disclaimer():
    a, _ = ask("لاہور میں کس میں سرمایہ کاری کروں؟")
    assert a.language == "ur" and a.numbers_verified and "سرمایہ کاری کا مشورہ نہیں" in a.text


def test_overview_leaves_out_commodities_whose_prices_are_not_current():
    a, _ = ask("Which commodity grew fastest in Lahore?", FixtureGateway(stale={("tomato", "lahore")}))
    assert "Tomato" not in a.text and "Rice IRRI +11.0%" in a.text and "5 commodities" in a.text


def test_overview_tool_ranks_without_adding_numbers():
    r = run_tool(FixtureGateway(), CAT, "get_market_overview", {"city": "lahore"})
    assert r.ok and r.data["fastest_growth"] == ["tomato", "rice_irri", "onion"]
    assert r.data["steadiest"] == ["rice_irri", "sugar", "potato"]
    assert r.data["disclaimer"]["en"].startswith("This describes past")
    bad = run_tool(FixtureGateway(), CAT, "get_market_overview", {"city": "lahore", "commodity": "mango"})
    assert not bad.ok and "unknown commodity" in bad.error


# ------------------------------------------------------------------ live findings 2026-12-17 (demo recording)

def test_urdu_forecast_names_no_model_and_cards_stay_english():
    # live: the Urdu answer said "ماڈل chronos3_small_ens ...", which the UI turned into an English phrase inside
    # right-to-left Urdu; the cards read "1 · ملتان · ٹماٹر wk ahead"
    a, _ = ask("لاہور میں ٹماٹر کی اگلے ہفتے کی پیشگوئی")
    assert a.language == "ur" and a.numbers_verified
    assert "chronos" not in a.text and "fixture" not in a.text.lower() and "ماڈل ورژن" in a.text
    labels = [f.label for f in a.facts if f.kind == "forecast"]
    assert labels[:2] == ["Tomato · Lahore · in 1 week", "Tomato · Lahore · in 2 weeks"]
    assert all(f.note.startswith("model version ") for f in a.facts if f.kind == "forecast")


def test_stray_disclaimer_is_dropped_outside_market_overviews():
    price = {"tool_results": [ToolResult(name="get_latest_price", args={}, ok=True, data={})]}
    overview = {"tool_results": [ToolResult(name="get_market_overview", args={}, ok=True, data={})]}
    assert drop_stray_disclaimer("The price was Rs 77.50 on 17 Dec 2026 (AMIS Punjab). Disclaimer:", price) == \
        "The price was Rs 77.50 on 17 Dec 2026 (AMIS Punjab)."
    assert drop_stray_disclaimer("قیمت 77.50 روپے ہے۔ ڈسکلیمر دستیاب نہیں ہے۔", price) == "قیمت 77.50 روپے ہے۔"
    kept = "Onion grew 24.7 % a year. This describes past AMIS wholesale prices only. Disclaimer: not advice."
    assert drop_stray_disclaimer(kept, overview) == kept
    assert drop_stray_disclaimer("Plain answer.", price) == "Plain answer."
