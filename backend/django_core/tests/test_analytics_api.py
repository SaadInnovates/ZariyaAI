"""Analytics API: hand-computed values, and parity with the shared functions the notebooks use."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.catalog.models import Commodity, Market, Unit
from apps.prices.models import PriceObservation
from apps.sources.models import DataSource, RawFetch
from zariya_common.analytics import series as A

TODAY = date(2026, 11, 30)


@pytest.fixture
def client():
    return APIClient()


def add_series(commodity, market, values: dict, source="amis", price_type="wholesale", status="valid"):
    src = DataSource.objects.get(code=source)
    rf, _ = RawFetch.objects.get_or_create(source=src, sha256="a" * 64, defaults=dict(
        file_path="raw/x", request_url="http://example.org", fetched_at=datetime(2026, 11, 30, tzinfo=timezone.utc),
        adapter_version="test", status="parsed"))
    unit = Unit.objects.get(code="pkr_per_kg")
    PriceObservation.objects.bulk_create([PriceObservation(
        source=src, commodity=Commodity.objects.get(code=commodity), market=Market.objects.get(code=market),
        price_type=price_type, price_date=d, raw_fetch=rf, fetched_at=rf.fetched_at, unit_original="Rs/100Kg",
        unit_std=unit, min_price_std=Decimal(str(v - 2)), max_price_std=Decimal(str(v + 2)), fqp_price_std=Decimal(str(v)),
        quality_status=status) for d, v in values.items()])


@pytest.fixture
def data(db):
    call_command("load_catalog_seed")
    # tomato @ Lahore: 2023-01-01 .. 2026-11-30 daily, a yearly cycle on a rising trend; Sundays missing;
    # one isolated spike on 2026-11-18 (x4).
    days = pd.date_range("2023-01-01", "2026-11-30", freq="D")
    days = days[days.day_of_week != 6]
    t = np.arange(len(days))
    vals = np.round(100 + 0.02 * t + 20 * np.sin(2 * np.pi * days.day_of_year / 365.25), 2)
    series = dict(zip(days.date, vals))
    series[date(2026, 11, 18)] = round(series[date(2026, 11, 18)] * 4, 2)
    add_series("tomato", "lahore_amis", series)
    add_series("tomato", "multan_amis", {d: v * 1.1 for d, v in series.items() if d != date(2026, 11, 18)})
    add_series("onion", "lahore_amis", {date(2026, 11, 2): 50.0, date(2026, 11, 3): 55.0})
    add_series("onion", "lahore_amis", {date(2026, 11, 4): 999.0}, status="invalid")
    return series


def expected_series(values: dict) -> pd.Series:
    s = pd.Series(values, dtype="float64"); s.index = pd.to_datetime(s.index); s = s.sort_index()
    return s[~A.isolated_spikes(s)]


def test_latest_and_freshness(client, data):
    r = client.get("/api/v1/prices/latest/", {"commodity": "tomato", "market": "lahore_amis"})
    assert r.status_code == 200
    body = r.json()
    assert body["observation"]["date"] == "2026-11-30" and body["source"] == "amis" and body["unit"] == "pkr_per_kg"
    assert body["observation"]["price"] == pytest.approx(data[date(2026, 11, 30)])
    assert body["freshness"]["latest_observation_date"] == "2026-11-30" and "status" in body["freshness"]


def test_invalid_rows_are_never_used(client, data):
    body = client.get("/api/v1/prices/latest/", {"commodity": "onion", "market": "lahore_amis"}).json()
    assert body["observation"]["date"] == "2026-11-03" and body["observation"]["price"] == 55.0


def test_daily_history_marks_spike_and_does_not_fill_gaps(client, data):
    body = client.get("/api/v1/prices/history/", {"commodity": "tomato", "market": "lahore_amis",
                                                  "from": "2026-11-15", "to": "2026-11-21"}).json()
    dates = [p["date"] for p in body["points"]]
    assert "2026-11-15" not in dates            # a Sunday: absent, not filled
    assert len(dates) == 6
    spike = [p for p in body["points"] if p["date"] == "2026-11-18"][0]
    assert spike["isolated_spike"] is True
    assert sum(p["isolated_spike"] for p in body["points"]) == 1


def test_weekly_history_matches_shared_function(client, data):
    body = client.get("/api/v1/prices/history/", {"commodity": "tomato", "market": "lahore_amis", "freq": "W",
                                                  "from": "2026-01-01"}).json()
    exp = A.resample(expected_series(data)["2026-01-01":], "W")
    assert len(body["points"]) == len(exp)
    for p, (d, row) in zip(body["points"], exp.iterrows()):
        assert p["period_end"] == d.date().isoformat() and p["n_obs"] == row.n_obs
        assert p["price"] == pytest.approx(row.value, abs=0.006)
    # week containing the spike (Thu 11-12 .. Wed 11-18) is computed without it
    wk = [p for p in body["points"] if p["period_end"] == "2026-11-18"][0]
    assert wk["n_obs"] == 5


def test_summary_hand_computed(client, data):
    body = client.get("/api/v1/analytics/summary/", {"commodity": "tomato", "market": "lahore_amis"}).json()
    s = expected_series(data)
    last, ref = s.iloc[-1], s[pd.Timestamp("2026-11-23")]          # 7 days back from Mon 11-30 = Mon 11-23
    assert body["changes"]["7d"]["from_date"] == "2026-11-23"
    assert body["changes"]["7d"]["pct_change"] == pytest.approx(round((last / ref - 1) * 100, 2))
    win = s["2026-11-24":"2026-11-30"]
    assert body["moving_average"]["7d"] == pytest.approx(round(win.mean(), 2))
    assert body["isolated_spikes_excluded"] == 1
    assert body["last_365d"]["max"] < data[date(2026, 11, 18)]        # the spike is not the yearly max


def test_trends_and_seasonality_match_shared_functions(client, data):
    s = expected_series(data)
    tr = client.get("/api/v1/analytics/trends/", {"commodity": "tomato", "market": "lahore_amis", "freq": "M"}).json()
    m = A.resample(s, "M").value
    assert [p["price"] for p in tr["points"]] == [pytest.approx(v, abs=0.006) for v in m]
    yoy = A.pct_change(m, 12)
    assert tr["points"][-1]["yoy_pct"] == pytest.approx(round(yoy.iloc[-1], 2))
    se = client.get("/api/v1/analytics/seasonality/", {"commodity": "tomato", "market": "lahore_amis"}).json()
    prof = A.seasonal_profile(s)
    assert [x["n_years"] for x in se["months"]] == prof.n_years.tolist() == [3] * 12
    assert [x["index_mean"] for x in se["months"]] == [pytest.approx(round(v, 1)) for v in prof.index_mean]
    peak = max(se["months"], key=lambda x: x["index_mean"])["month"]
    assert peak in (3, 4, 5)                                      # sin peak near day 91


def test_compare_markets(client, data):
    body = client.get("/api/v1/analytics/compare/", {"commodity": "tomato", "markets": "lahore_amis,multan_amis",
                                                     "freq": "W", "from": "2026-10-01"}).json()
    assert [m["id"] for m in body["series"]] == ["tomato@lahore_amis", "tomato@multan_amis"]
    p = body["points"][0]
    assert p["tomato@multan_amis"] == pytest.approx(p["tomato@lahore_amis"] * 1.1, rel=1e-3)


@pytest.mark.parametrize("params,status", [
    ({"commodity": "tomato", "market": "nowhere"}, 404),
    ({"commodity": "tomato"}, 400),
    ({"commodity": "tomato", "market": "lahore_amis", "price_type": "bulk"}, 400),
    ({"commodity": "tomato", "market": "lahore_amis", "from": "2026-02-01", "to": "2026-01-01"}, 400),
])
def test_bad_requests(client, data, params, status):
    assert client.get("/api/v1/prices/history/", params).status_code == status


def test_compare_rejects_mixed_price_types_and_bad_shapes(client, data):
    assert client.get("/api/v1/analytics/compare/", {"commodity": "tomato"}).status_code == 400
    assert client.get("/api/v1/analytics/compare/", {"commodity": "tomato", "markets": "lahore_amis"}).status_code == 400


def test_catalog_and_health(client, data):
    codes = [c["code"] for c in client.get("/api/v1/commodities/").json()]
    assert "tomato" in codes and "wheat" in codes
    assert any(m["code"] == "lahore_amis" for m in client.get("/api/v1/markets/").json())
    health = client.get("/api/v1/health/data/").json()
    assert {s["source"] for s in health["sources"]} >= {"amis"}
    assert any(r["commodity"] == "tomato" for r in health["series"])


# ------------------------------------------------------------------ detailed analysis (insights, movers)

def test_insights_match_the_shared_functions(client, data):
    from zariya_common.analytics import insights as I
    r = client.get("/api/v1/analytics/insights/", {"commodity": "tomato", "market": "lahore_amis"})
    assert r.status_code == 200
    body = r.json()
    s = expected_series(data)
    pos = I.price_position(s, 5)
    assert body["position"]["percentile"] == pytest.approx(round(pos["percentile"], 1))
    assert body["history"]["all_time_high"] == pytest.approx(round(s.max(), 2))   # the x4 spike is not the high
    assert body["isolated_spikes_excluded"] == 1
    assert body["same_month"]["month"] == 11 and body["same_month"]["n_years"] == 4
    cells = {(c["year"], c["month"]): c for c in body["year_month"]}
    assert cells[(2024, 6)]["mean"] == pytest.approx(round(s["2024-06"].mean(), 2))
    vol = {v["year"]: v for v in body["volatility"]["by_year"]}
    assert vol[2024]["n_moves"] == 52 and vol[2024]["volatility_pct"] is not None


def test_insights_unknown_series_is_404(client, data):
    assert client.get("/api/v1/analytics/insights/", {"commodity": "tomato", "market": "faisalabad_amis"}).status_code == 404


def test_movers_lists_every_commodity_at_the_market(client, data, monkeypatch):
    monkeypatch.setattr("apps.analytics.services.today_pkt", lambda: TODAY)
    body = client.get("/api/v1/analytics/movers/", {"market": "lahore_amis"}).json()
    rows = {r["commodity"]: r for r in body["rows"]}
    assert set(rows) == {"tomato", "onion"}
    s = expected_series(data)
    t = rows["tomato"]
    assert t["latest"] == {"date": "2026-11-30", "price": pytest.approx(round(s.iloc[-1], 2))}
    for d in (7, 30, 365):
        assert t["change_pct"][f"{d}d"] == pytest.approx(round(A.change_over(s, d)["pct_change"], 1))
    year = s[s.index > s.index[-1] - pd.Timedelta(weeks=52)]
    assert t["week52"]["high"] == pytest.approx(round(year.max(), 2))     # spike excluded
    assert rows["onion"]["latest"]["price"] == 55.0                        # invalid 999 never used
    assert rows["onion"]["change_pct"]["7d"] is None
    assert client.get("/api/v1/analytics/movers/", {"market": "nowhere"}).status_code == 404


# ------------------------------------------------------------------ market report (farmers / investors)

def test_market_report(client, data, monkeypatch):
    from zariya_common.analytics import insights as I
    monkeypatch.setattr("apps.analytics.services.today_pkt", lambda: TODAY)
    r = client.get("/api/v1/analytics/report/market/", {"market": "lahore_amis"})
    assert r.status_code == 200
    body = r.json()
    rows = {x["commodity"]: x for x in body["commodities"]}
    assert set(rows) == {"tomato", "onion"}
    s = expected_series(data)
    t = rows["tomato"]
    prof = A.seasonal_profile(s)
    assert t["seasonal"]["n_years"] == int(prof.n_years.max())
    assert t["seasonal"]["dearest_month"] == int(prof.loc[prof.index_mean.idxmax(), "month"])
    assert t["growth_5y_pct"] is None                         # data starts 2023: no 5-year window
    assert t["volatility_3y_pct"] is not None
    assert rows["onion"]["freshness"] == "stale"
    assert body["correlation"]["commodities"] == ["tomato"]   # onion: stale and too short
    again = client.get("/api/v1/analytics/report/market/", {"market": "lahore_amis"}).json()
    assert again == body                                        # served from the cache, same answer


def test_series_report(client, data):
    from zariya_common.analytics import insights as I
    r = client.get("/api/v1/analytics/report/series/", {"commodity": "tomato", "market": "lahore_amis"})
    assert r.status_code == 200
    body = r.json()
    s = expected_series(data)
    st = I.storage_returns(s)
    one = st[(st.month == 6) & (st.hold == 3)].iloc[0]
    got = next(x for x in body["storage"] if x["month"] == 6 and x["hold"] == 3)
    assert got["mean_pct"] == pytest.approx(round(one.mean_pct, 1)) and got["n_years"] == one.n_years
    assert [y["year"] for y in body["yearly"]] == [2023, 2024, 2025, 2026]
    assert body["moves"]["n"] == len(I.weekly_log_moves(s))
    assert set(body["cities"]["markets"]) == {"lahore_amis", "multan_amis"}
    gaps = {c["market"]: c for c in body["cities"]["summary"]}
    assert gaps["lahore_amis"]["share_cheapest_pct"] == 100.0  # Multan is 10 % dearer every week
    assert gaps["multan_amis"]["mean_gap_vs_cheapest_pct"] == pytest.approx(10.0, abs=0.2)
    assert body["min_max_spread"]["median_pct"] is not None


def test_decomposition_matches_the_shared_stl(client, data):
    from zariya_common.analytics import insights as I
    body = client.get("/api/v1/analytics/decomposition/", {"commodity": "tomato", "market": "lahore_amis"}).json()
    want = I.stl_decompose(expected_series(data))
    assert body["ok"] and body["weeks"] == want["weeks"]
    assert body["seasonal_strength"] == pytest.approx(round(want["seasonal_strength"], 3))
    assert body["points"][-1]["trend"] == pytest.approx(round(want["points"][-1]["trend"], 2))
    short = client.get("/api/v1/analytics/decomposition/", {"commodity": "onion", "market": "lahore_amis"}).json()
    assert short["ok"] is False and "104 weeks" in short["note"]
