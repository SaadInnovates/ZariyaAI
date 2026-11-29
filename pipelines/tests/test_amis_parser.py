from datetime import date
from pathlib import Path

import pytest

from pipelines.ingestion.sources import amis

FIX = Path(__file__).parent / "fixtures" / "amis"


def read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def test_city_view_parses_categories_and_missing_values():
    dated, df = amis.parse_price_grid(read("synthetic_city_2026-11-26.html"), expected_date=date(2026, 11, 26))
    assert dated == date(2026, 11, 26)
    assert list(df.columns) == ["category", "row_no", "name", "min_price", "max_price", "fqp", "quantity_raw"]
    assert df.loc[0, "category"] == "Grains"
    wheat = df[df.name == "Wheat"].iloc[0]
    # '-' on the page means "not published" -> stays missing, never filled
    assert wheat[["min_price", "max_price", "fqp"]].isna().all()
    rice = df[df.name == "Rice Basmati Super (New)"].iloc[0]
    assert (rice.min_price, rice.max_price, rice.fqp) == (27000.0, 27000.0, 27000.0)


def test_commodity_view_lists_markets():
    _, df = amis.parse_price_grid(read("synthetic_commodity_tomato_2026-11-26.html"))
    lahore = df[df.name == "Lahore"].iloc[0]
    assert (lahore.min_price, lahore.max_price, lahore.fqp) == (8000.0, 9000.0, 8500.0)
    assert df.row_no.tolist() == sorted(df.row_no.tolist())


def test_historical_page_from_2008():
    dated, df = amis.parse_price_grid(read("synthetic_commodity_tomato_2008-01-15.html"), expected_date=date(2008, 1, 15))
    assert dated == date(2008, 1, 15)
    row = df[df.name == "Lahore"].iloc[0]
    assert (row.min_price, row.max_price, row.fqp, row.quantity_raw) == (1700.0, 2000.0, 1850.0, "2000")


def test_date_mismatch_is_refused():
    with pytest.raises(amis.AmisDateMismatch):
        amis.parse_price_grid(read("synthetic_commodity_tomato_2026-11-26.html"), expected_date=date(2026, 11, 25))


def test_missing_grid_raises():
    with pytest.raises(amis.AmisParseError):
        amis.parse_price_grid("<html><body>maintenance</body></html>")


def test_unit_note_and_unit_inference():
    assert amis.parse_unit_note(read("synthetic_city_2026-11-26.html")) == "All Prices are in Rs/100Kg specified otherwise"
    assert amis.unit_from_name("Tomato") == "Rs/100Kg"
    assert amis.unit_from_name("Banana(DOZEN)") == "Rs/dozen"
    assert amis.unit_from_name("Kinnow (100Pcs)") == "Rs/100pcs"


def test_hidden_fields_extracted():
    fields = amis.extract_hidden_fields(read("synthetic_city_2026-11-26.html"))
    assert "__VIEWSTATE" in fields


def test_listing_parser():
    html = ('<a href="ViewPrices.aspx?searchType=0&commodityId=26">Tomato</a>'
            '<a href="ViewPrices.aspx?searchType=1&amp;commodityId=7">Multan</a><a href="x.aspx">Other</a>')
    df = amis.parse_listing(html)
    assert df.to_dict("records") == [
        {"name": "Tomato", "search_type": 0, "entity_id": 26},
        {"name": "Multan", "search_type": 1, "entity_id": 7},
    ]
