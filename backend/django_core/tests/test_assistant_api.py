"""Assistant API: the analyst graph on the real Django services (SQLite test DB, no language model)."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from ai.tools.registry import run_tool
from apps.assistant import views
from apps.assistant.gateway import DjangoServiceGateway
from tests.test_analytics_api import add_series
from zariya_common.utilities.timeutils import today_pkt


@pytest.fixture
def client():
    views.get_analyst.cache_clear()          # a fresh analyst (and catalog cache) per test
    yield APIClient()
    views.get_analyst.cache_clear()


@pytest.fixture
def data(db):
    call_command("load_catalog_seed")
    today = today_pkt()
    days = [today - timedelta(days=i) for i in range(40)]
    add_series("tomato", "lahore_amis", {d: 100.0 + i for i, d in enumerate(reversed(days))})     # today = 139.0
    add_series("tomato", "multan_amis", {d: 90.0 for d in days})
    old = today - timedelta(days=9)
    add_series("onion", "lahore_amis", {old - timedelta(days=i): 80.0 for i in range(5)})       # stale for AMIS
    return today


def ask(client, query, **extra):
    r = client.post("/api/v1/assistant/query/", {"query": query, **extra}, format="json")
    assert r.status_code == 200, r.content
    return r.json()


def test_latest_price_answer_uses_database_values(client, data):
    body = ask(client, "What is the latest wholesale price of tomato in Lahore?")
    assert body["mode"] == "template" and body["numbers_verified"] and body["gateway"] == "django"
    assert "Rs 139.00" in body["text"] and "AMIS Punjab" in body["text"]
    fact = body["facts"][0]
    assert fact["kind"] == "actual" and fact["value"] == 139.0 and fact["date"] == data.isoformat()
    assert body["tools_used"][0]["name"] == "get_latest_price"


def test_compare_lists_every_city_and_says_which_have_no_data(client, data):
    body = ask(client, "Compare tomato prices in Lahore, Faisalabad and Multan")
    assert "Rs 139.00" in body["text"] and "Rs 90.00" in body["text"] and "Faisalabad: no data" in body["text"]
    assert body["flags"]["missing"]


def test_stale_price_is_disclosed(client, data):
    body = ask(client, "Onion price in Lahore")
    assert body["flags"]["stale"] and "not today's price" in body["text"] and "9 days old" in body["text"]


def test_statistics_over_a_period(client, data):
    body = ask(client, "Average tomato price in Multan over the last 4 weeks")
    assert "average Rs 90.00" in body["text"] and body["facts"][0]["kind"] == "statistic"


def test_no_forecast_is_said_plainly(client, data):
    body = ask(client, "Forecast tomato prices in Lahore")
    assert body["flags"]["forecast_unavailable"] and "No forecast is available" in body["text"]
    assert all(f["kind"] != "forecast" for f in body["facts"])


def test_urdu_and_clarification(client, data):
    body = ask(client, "لاہور میں ٹماٹر کی قیمت کیا ہے؟")
    assert body["language"] == "ur" and "139.00" in body["text"]
    body = ask(client, "Price of mango")
    assert body["mode"] == "clarify" and body["text"].index("Tomato") < body["text"].index("Apple")  # data first


def test_input_is_validated(client, data):
    assert client.post("/api/v1/assistant/query/", {"query": ""}, format="json").status_code == 400
    assert client.post("/api/v1/assistant/query/", {"query": "x" * 501}, format="json").status_code == 400
    assert client.post("/api/v1/assistant/query/", {"query": "tomato", "language": "fr"}, format="json").status_code == 400
    assert client.get("/api/v1/assistant/query/").status_code == 405


def test_status_without_a_model(client, db):
    body = client.get("/api/v1/assistant/status/").json()
    assert body == {**body, "llm_configured": False, "model": None, "mode": "template"}


def test_gateway_catalog_uses_database_names_and_aliases(data):
    cat = DjangoServiceGateway().catalog()
    tomato = cat.commodity("tomato")
    assert tomato.name_ur and "tamatar" in tomato.aliases
    assert {c.code for c in cat.cities} >= {"lahore", "faisalabad", "multan"}
    assert cat.market_for("lahore", "wholesale") == "lahore_amis" and cat.market_for("lahore", "retail") == "lahore_pbs_spi"


def test_gateway_history_excludes_nothing_it_should_not(data):
    gw = DjangoServiceGateway()
    r = run_tool(gw, gw.catalog(), "get_price_history", {"commodity": "tomato", "city": "lahore", "period": "last_7_days"})
    assert r.ok and len(r.data["points"]) == 7 and r.data["points"][-1]["price"] == 139.0
    r = run_tool(gw, gw.catalog(), "get_price_history", {"commodity": "wheat", "city": "lahore"})
    assert not r.ok and r.not_found


def test_scoped_throttle_is_configured():
    from django.conf import settings
    assert "assistant" in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    assert views.AssistantQueryView.throttle_scope == "assistant"


def test_invest_question_uses_the_market_report_with_its_disclaimer(client, data):
    body = ask(client, "Which commodity should I invest in, in Lahore?")
    assert [t["name"] for t in body["tools_used"]] == ["get_market_overview"]
    assert body["numbers_verified"] and "not investment advice" in body["text"]
    assert "Lahore mandi" in body["text"] and "Onion" not in body["text"]      # onion is stale: left out


def test_gateway_market_overview_matches_the_market_report(data):
    from apps.analytics import services as S
    gw = DjangoServiceGateway()
    rep = {r["commodity"]: r for r in S.market_report("lahore_amis")["commodities"]}
    r = run_tool(gw, gw.catalog(), "get_market_overview", {"city": "lahore", "commodity": "tomato"})
    assert r.ok
    row = r.data["commodities"][0]
    assert row["typical_weekly_move_pct_over_last_3_years"] == rep["tomato"]["volatility_3y_pct"] and row["unit"] == "pkr_per_kg"
    assert row["latest"]["price"] == 139.0
    assert r.data["storage_best"] is None          # 40 days of prices: no year has a storage outcome
