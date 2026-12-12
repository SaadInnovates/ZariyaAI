"""ML dataset snapshot (export_ml_dataset): same weekly numbers as the analytics rules, gate status, manifest hashes."""

import hashlib
import json
from datetime import date

import pandas as pd
import pytest
from django.core.management import call_command

from apps.forecasts.snapshot import build_snapshot
from tests.test_analytics_api import data, expected_series  # noqa: F401  (fixture reused: synthetic series)
from zariya_common.analytics import series as A


def test_snapshot_files_manifest_and_weekly_values(data, tmp_path):  # noqa: F811
    out = build_snapshot(tmp_path, as_of=date(2026, 12, 2))
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert out.name == manifest["snapshot_id"] and out.name.startswith("2026-12-02_")
    for name, sha in manifest["files_sha256"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == sha

    weekly = pd.read_parquet(out / "weekly.parquet")
    tl = weekly[(weekly.commodity == "tomato") & (weekly.market == "lahore_amis")].set_index("week_end").price
    expected = A.resample(expected_series(data), "W")["value"]          # spike excluded, W-WED mean
    tl.index = tl.index.as_unit("s")                                    # parquet round trip stores ms precision
    pd.testing.assert_series_equal(tl.loc[expected.index], expected, check_names=False, check_freq=False,
                                   check_index_type=False)

    onion = weekly[(weekly.commodity == "onion") & (weekly.market == "lahore_amis")].price.dropna()
    assert onion.tolist() == [52.5]                  # (50 + 55) / 2 in one W-WED week; the invalid 999 never used

    gate = {g["series"]: g for g in json.loads((out / "series.json").read_text(encoding="utf-8"))}
    assert len(gate) == 41 * 3 == manifest["scope_series"]           # every forecast-enabled commodity (ADR-0015)
    scope = {c["commodity"]: c for c in json.loads((out / "scope.json").read_text(encoding="utf-8"))}
    assert len(scope) == 41 == manifest["scope_commodities"]
    assert scope["radish"]["group"] == "perishable" and scope["mash"]["group"] == "staple"
    assert not gate["tomato|lahore_amis"].get("passes") and "weeks of history" in gate["tomato|lahore_amis"]["reason"]
    assert gate["sugar|lahore_amis"]["reason"] == "no AMIS data for this market"
    assert manifest["weather"]["rows"] == 0 and "Open-Meteo" in manifest["weather"]["credit"]


def test_same_data_same_snapshot_id(data, tmp_path):  # noqa: F811
    a = build_snapshot(tmp_path, as_of=date(2026, 12, 2))
    b = build_snapshot(tmp_path, as_of=date(2026, 12, 2))
    assert a == b and len(list(tmp_path.iterdir())) == 1


@pytest.mark.django_db
def test_command_fails_cleanly_without_data(tmp_path):
    call_command("load_catalog_seed")
    from django.core.management.base import CommandError
    with pytest.raises(CommandError, match="no AMIS observations"):
        call_command("export_ml_dataset", "--out", str(tmp_path))
