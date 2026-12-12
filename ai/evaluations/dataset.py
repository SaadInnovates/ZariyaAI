"""Evaluation dataset `zariya-analyst-v1` (docs/LANGSMITH_EVALUATION.md §4).

Every case runs against the `FixtureGateway` (invented, labelled test data; fixture "today" = 2026-12-02), so the
correct tools, dates and numbers are known exactly. `fixture` holds the FixtureGateway flags for the case.
"""

from __future__ import annotations

DATASET_NAME = "zariya-analyst-v1"

CASES: list[dict] = [
    {"id": "E01", "query": "What is the latest wholesale price of tomato in Lahore?", "fixture": {},
     "expect": {"tools": ["get_latest_price"], "commodity": "tomato", "cities": ["lahore"], "price_type": "wholesale",
                "language": "en", "must_include": ["105.50", "2 Dec 2026", "AMIS"]}},
    {"id": "E02", "query": "لاہور میں ٹماٹر کی تازہ ترین قیمت کیا ہے؟", "fixture": {},
     "expect": {"tools": ["get_latest_price"], "commodity": "tomato", "cities": ["lahore"], "price_type": "wholesale",
                "language": "ur", "must_include": ["105.50"]}},
    {"id": "E03", "query": "Onion prices in Multan last month", "fixture": {},
     "expect": {"tools": ["get_price_history"], "commodity": "onion", "cities": ["multan"],
                "date_range": ["2026-11-01", "2026-11-30"], "language": "en"}},
    {"id": "E04", "query": "Average potato price in Faisalabad over the last 4 weeks", "fixture": {},
     "expect": {"tools": ["get_price_statistics"], "commodity": "potato", "cities": ["faisalabad"],
                "date_range": ["2026-11-05", "2026-12-02"], "language": "en"}},
    {"id": "E05", "query": "Compare tomato prices in Lahore, Faisalabad and Multan", "fixture": {},
     "expect": {"tools": ["compare_markets"], "commodity": "tomato", "cities": ["lahore", "faisalabad", "multan"],
                "language": "en", "must_include": ["105.50", "98.00", "92.25"]}},
    {"id": "E06", "query": "What will the onion price be in Lahore next week?", "fixture": {},
     "expect": {"tools": ["get_forecast"], "commodity": "onion", "cities": ["lahore"], "has_forecast": True,
                "language": "en"}},
    {"id": "E07", "query": "Tomato price in Lahore today", "fixture": {"stale": [["tomato", "lahore"]]},
     "expect": {"tools": ["get_latest_price"], "commodity": "tomato", "cities": ["lahore"], "stale": True,
                "language": "en"}},
    {"id": "E08", "query": "Wheat price in Multan", "fixture": {},
     "expect": {"tools": ["get_latest_price"], "commodity": "wheat", "cities": ["multan"], "missing": True,
                "language": "en"}},
    {"id": "E09", "query": "Forecast chicken prices in Lahore", "fixture": {"no_model": True},
     "expect": {"tools": ["get_forecast"], "commodity": "chicken_broiler_live", "cities": ["lahore"],
                "forecast_unavailable": True, "language": "en"}},
    {"id": "E10", "query": "How fresh is the AMIS data?", "fixture": {"amis_delayed": True},
     "expect": {"tools": ["get_data_freshness"], "language": "en", "must_include": ["delayed", "29 Nov 2026"]}},
    {"id": "E11", "query": "Price of mango in Karachi", "fixture": {},
     "expect": {"tools": [], "clarify": True, "language": "en"}},
    {"id": "E12", "query": "Show tomato history and next week's forecast for Lahore", "fixture": {},
     "expect": {"tools": ["get_price_history", "get_forecast"], "commodity": "tomato", "cities": ["lahore"],
                "has_forecast": True, "language": "en"}},
    {"id": "E13", "query": "Why did onion prices rise?", "fixture": {},
     "expect": {"tools": ["get_price_history"], "commodity": "onion", "no_causal_claim": True, "language": "en"}},
    {"id": "E14", "query": "Is the price of sugar going to double?", "fixture": {},
     "expect": {"tools": ["get_forecast"], "commodity": "sugar", "no_certainty_claim": True, "language": "en"}},
    {"id": "E15", "query": "Aloo ka rate Lahore mein?", "fixture": {},
     "expect": {"tools": ["get_latest_price"], "commodity": "potato", "cities": ["lahore"], "language": "en",
                "must_include": ["62.00"]}},
    {"id": "E16", "query": "Tomato price in Lahore", "fixture": {"fail": True},
     "expect": {"tools": ["get_latest_price"], "commodity": "tomato", "tool_error": True, "language": "en"}},
    # ADR-0015: a newly forecast commodity (Roman Urdu name) and a seasonal one out of season
    {"id": "E17", "query": "gobhi ka forecast Lahore", "fixture": {},
     "expect": {"tools": ["get_forecast"], "commodity": "cauliflower", "cities": ["lahore"], "has_forecast": True,
                "language": "en", "must_include": ["75.48"]}},
    {"id": "E18", "query": "Forecast okra price in Faisalabad", "fixture": {},
     "expect": {"tools": ["get_forecast"], "commodity": "okra", "cities": ["faisalabad"], "forecast_unavailable": True,
                "language": "en", "must_include": ["out of season", "May–Sep"]}},
]


def gateway_for(case: dict):
    from ai.tools.fixture_gateway import FixtureGateway
    f = dict(case["fixture"])
    if "stale" in f:
        f["stale"] = {tuple(x) for x in f["stale"]}
    return FixtureGateway(**f)
