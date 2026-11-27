"""PBS Appendix-A parser tests on a small *synthetic* workbook that mimics the real layout
(two stacked city blocks, MIN/AVG/MAX columns, a 'PRICES ON' row). Values are made up."""

import io
from datetime import date

import pandas as pd
import pytest

from pipelines.ingestion.sources import pbs

N = None


def _workbook(rows: list[list]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(rows).to_excel(xw, sheet_name="Appendix-A", header=False, index=False)
    return buf.getvalue()


def _layout(date_text: str = "PRICES ON 12-11-2026") -> list[list]:
    return [
        [N, N, N, "APPENDIX-A", N, N, N, N, N],
        ["SL.", N, N, "Lahore (05)", N, N, "Faisalabad (06)", N, N],
        ["NO.", "DESCRIPTION", "UNIT", "MIN", "AVG", "MAX", "MIN", "AVG", "MAX"],
        [N, N, N, date_text, N, N, N, N, N],
        [1, "Tomatoes", "1 Kg", 10, 11, 12, 20, 21, 22],
        [2, "Chicken Farm Broiler (Live)", "1 Kg", 30, 31, 32, 0, 0, 0],
        ["SL.", N, N, "Multan (08)", N, N, "National Average", N, N],
        ["NO.", "DESCRIPTION", "UNIT", "MIN", "AVG", "MAX", "MIN", "AVG", "MAX"],
        [N, N, N, date_text, N, N, N, N, N],
        [1, "Tomatoes", "1 Kg", 40, 41, 42, 99, 99, 99],
    ]


def test_parses_all_blocks_and_ignores_unnumbered_columns():
    d, df = pbs.parse_spi_appendix_a(_workbook(_layout()))
    assert d == date(2026, 11, 12)
    assert set(df.city) == {"Lahore", "Faisalabad", "Multan"}  # "National Average" ignored
    multan = df[(df.city == "Multan") & (df.item == "Tomatoes")].iloc[0]
    assert (multan.min_price, multan.avg_price, multan.max_price, multan.city_code) == (40, 41, 42, "08")


def test_zeros_are_kept_as_published():
    _, df = pbs.parse_spi_appendix_a(_workbook(_layout()))
    row = df[(df.city == "Faisalabad") & (df.item.str.startswith("Chicken"))].iloc[0]
    assert row.avg_price == 0  # flagged later by data-quality rules, not silently changed


def test_missing_date_raises():
    with pytest.raises(pbs.PbsParseError):
        pbs.parse_spi_appendix_a(_workbook(_layout(date_text="no date here")))
