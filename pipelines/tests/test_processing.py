from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from pipelines.ingestion.sources import amis
from pipelines.processing.catalog import Catalog
from pipelines.processing.dedup import deduplicate
from pipelines.processing.standardize import standardize
from pipelines.processing.transform import amis_city_view_to_interim, pbs_appendix_a_to_interim
from pipelines.processing.validate import validate

FIX = Path(__file__).parent / "fixtures" / "amis"
TS = datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc)
D = date(2026, 11, 26)


@pytest.fixture(scope="module")
def catalog():
    return Catalog.from_seed()


@pytest.fixture
def amis_interim():
    _, grid = amis.parse_price_grid((FIX / "synthetic_city_2026-11-26.html").read_text(encoding="utf-8"), expected_date=D)
    return amis_city_view_to_interim(grid, price_date=D, market_raw="Lahore", raw_sha256="abc", fetched_at=TS)


def test_unpublished_rows_dropped_and_counted(amis_interim):
    rows, unpublished = amis_interim
    assert unpublished > 0  # e.g. Wheat "-" on that day
    assert "Wheat" not in set(rows.commodity_raw)
    assert set(rows.price_type) == {"wholesale"}


def test_catalog_lookup_is_exact_and_case_insensitive(catalog):
    assert catalog.commodity_code("amis", "  potato   FRESH ") == "potato"
    assert catalog.commodity_code("pbs", "Potatoes") == "potato"
    assert catalog.commodity_code("amis", "aloo") == "potato"           # generic alias
    assert catalog.commodity_code("amis", "Potato") is None            # no fuzzy guessing
    assert catalog.market_code("amis", "Lahore") == "lahore_amis"
    assert catalog.market_code("pbs", "Lahore") == "lahore_pbs_spi"    # same name, different source


def test_standardize_converts_100kg_to_per_kg_and_reports_unmapped(amis_interim, catalog):
    rows, _ = amis_interim
    std, unmapped = standardize(rows, catalog)
    rice = std[std.commodity_code == "rice_basmati_super"].iloc[0]
    assert rice.unit_code == "pkr_per_100kg" and rice.unit_std_code == "pkr_per_kg"
    assert rice.fqp_price == 27000 and rice.fqp_price_std == 270.0
    assert rice.city_code == "lahore"
    # fixture rows like "Gram White Bareek" are not in the seed catalog -> reported, not dropped silently
    assert len(unmapped) > 0 and set(unmapped.reason) == {"unmapped_commodity"}
    assert len(std) + len(unmapped) == len(rows)


def test_count_units_keep_their_unit(catalog):
    df = pd.DataFrame([{"source": "pbs", "commodity_raw": "Tomatoes", "market_raw": "Lahore", "unit_raw": "1 Dozen",
                        "min_price": 100.0, "max_price": 120.0, "avg_price": 110.0, "fqp_price": None}])
    std, _ = standardize(df, catalog)
    assert std.loc[0, "unit_std_code"] == "pkr_per_dozen" and std.loc[0, "avg_price_std"] == 110.0



def test_count_units_keep_their_unit_when_mixed_with_mass_units(catalog):
    # Regression (2026-11-30): with a mass-unit row in the same frame, pandas turned the missing factor into NaN
    # and the per-dozen price was labelled PKR/kg.
    df = pd.DataFrame([
        {"source": "amis", "commodity_raw": "Banana(DOZEN)", "market_raw": "Lahore", "unit_raw": "Rs/dozen",
         "min_price": 130.0, "max_price": 145.0, "avg_price": None, "fqp_price": 138.0},
        {"source": "amis", "commodity_raw": "Onion", "market_raw": "Lahore", "unit_raw": "Rs/100Kg",
         "min_price": 9400.0, "max_price": 10200.0, "avg_price": None, "fqp_price": 9800.0}])
    std, _ = standardize(df, catalog)
    by = std.set_index("commodity_code")
    assert by.loc["banana", "unit_std_code"] == "pkr_per_dozen" and by.loc["banana", "fqp_price_std"] == 138.0
    assert by.loc["onion", "unit_std_code"] == "pkr_per_kg" and by.loc["onion", "fqp_price_std"] == 98.0

def _row(**kw):
    base = {"price_date": D, "commodity_code": "tomato", "market_code": "lahore_amis",
            "min_price": 80.0, "max_price": 90.0, "avg_price": None, "fqp_price": 85.0}
    base.update(kw)
    return base


@pytest.mark.parametrize("kw,status,flag", [
    ({}, "valid", None),
    ({"min_price": 95.0}, "invalid", "min_gt_max"),
    ({"min_price": 0.0, "max_price": 0.0, "fqp_price": 0.0}, "invalid", "all_zero"),
    ({"min_price": 0.0}, "invalid", "nonpositive_price"),
    ({"fqp_price": 200.0}, "suspect", "ref_outside_range"),
    ({"min_price": 10.0, "fqp_price": 50.0}, "suspect", "wide_range"),
    ({"price_date": date(2030, 1, 1)}, "invalid", "future_date"),
    ({"commodity_code": None}, "invalid", "missing_key"),
])
def test_validation_rules(kw, status, flag):
    out = validate(pd.DataFrame([_row(**kw)]), today=date(2026, 11, 27))
    assert out.loc[0, "quality_status"] == status
    if flag:
        assert flag in out.loc[0, "quality_flags"]


def test_dedup_collapses_exact_and_keeps_latest_on_conflict():
    key = {"source": "amis", "commodity_code": "tomato", "market_code": "lahore_amis", "price_type": "wholesale",
           "price_date": D, "unit_std_code": "pkr_per_kg", "avg_price": None}
    t1, t2 = pd.Timestamp("2026-11-26T08:00Z"), pd.Timestamp("2026-11-26T18:00Z")
    df = pd.DataFrame([
        {**key, "min_price": 80.0, "max_price": 90.0, "fqp_price": 85.0, "fetched_at_utc": t1},
        {**key, "min_price": 80.0, "max_price": 90.0, "fqp_price": 85.0, "fetched_at_utc": t1},   # exact dup
        {**key, "min_price": 82.0, "max_price": 92.0, "fqp_price": 87.0, "fetched_at_utc": t2},   # later revision
    ])
    out, superseded = deduplicate(df)
    assert len(out) == 1 and out.loc[0, "fqp_price"] == 87.0
    assert len(superseded) == 1 and superseded.loc[0, "fqp_price"] == 85.0


def test_pbs_interim_is_retail():
    table = pd.DataFrame([{"item": "Tomatoes", "unit": "1 Kg", "city": "Lahore", "city_code": "05",
                           "min_price": 220.0, "avg_price": 239.3, "max_price": 260.0}])
    rows, n = pbs_appendix_a_to_interim(table, price_date=date(2026, 11, 12), raw_sha256="x", fetched_at=TS)
    assert n == 0 and rows.loc[0, "price_type"] == "retail" and rows.loc[0, "avg_price"] == 239.3
