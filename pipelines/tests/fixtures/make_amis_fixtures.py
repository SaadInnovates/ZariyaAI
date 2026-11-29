"""Generates SYNTHETIC AMIS-like HTML fixtures for the parser tests.

These files are written by us: they reproduce only the *structure* the parser relies on (the
`ctl00_cphPage_Grd` grid, the "Dated:DD-MM-YYYY" header, category rows, "<n>&nbsp <name>" labels,
'-' for unpublished values, the unit note). They contain no copy of AMIS pages. The parser itself
was verified against real AMIS pages during the Sprint 1 audit and in live ingestion runs.

    uv run python pipelines/tests/fixtures/make_amis_fixtures.py
"""

from pathlib import Path

OUT = Path(__file__).parent / "amis"
HEADER = ('<tr><td>&nbsp;Dated:{dated}</td><td>&nbsp;Graph</td><td>&nbsp;Min</td><td>&nbsp;Max</td>'
          '<td>&nbsp;FQP</td><td>&nbsp;Quantity</td></tr>')


def row(no: int, name: str, lo: str, hi: str, fqp: str, qty: str = "-") -> str:
    cells = "".join(f"<td>&nbsp;{v}</td>" for v in (lo, hi, fqp, qty))
    return f"<tr><td>{no}&nbsp {name}</td><td>Graph</td>{cells}</tr>"


def page(dated: str, rows: list[str]) -> str:
    grid = HEADER.format(dated=dated) + "".join(rows)
    return ("<!-- SYNTHETIC test fixture (structure only, invented values) - see make_amis_fixtures.py -->\n"
            "<html><body><form>"
            '<input type="hidden" name="__VIEWSTATE" value="SYNTHETIC" />'
            '<input type="hidden" name="__VIEWSTATEGENERATOR" value="SYNTHETIC" />'
            "<p>City: X [ All Prices are in Rs/100Kg specified otherwise ]</p>"
            f'<table><tr><td id="ctl00_cphPage_Grd"><table>{grid}</table></td></tr></table>'
            "</form></body></html>\n")


CITY = page("26-11-2026", [
    "<tr><td>Grains</td></tr>",
    row(1, "Wheat", "-", "-", "-"),
    row(2, "Rice Basmati Super (New)", "27000", "27000", "27000"),
    row(3, "Rice (IRRI)", "-", "-", "-"),
    row(4, "Gram White  Bareek", "22000", "22000", "22000"),
    row(5, "Moong Pulse Kori", "25000", "25000", "25000"),
    "<tr><td>Vegetables</td></tr>",
    row(6, "Potato Fresh", "7000", "7500", "7250"),
    row(7, "Onion", "9400", "10200", "9800"),
    row(8, "Spinach", "3600", "3800", "3700"),
    "<tr><td>Fruits</td></tr>",
    row(9, "Banana(DOZEN)", "130", "145", "138"),
])

TOMATO_2026 = page("26-11-2026", [
    row(1, "Lahore", "8000", "9000", "8500"),
    row(2, "Faisalabad", "8000", "9000", "8500"),
    row(3, "Gujranwala", "8100", "9000", "8550"),
    row(4, "Okara", "7500", "8000", "7750"),
    row(5, "Multan", "7600", "8500", "8050"),
    row(6, "Khanewal", "-", "-", "-"),
])

TOMATO_2008 = page("15-01-2008", [
    row(1, "Lahore", "1700", "2000", "1850", "2000"),
    row(2, "Faisalabad", "1800", "2200", "2000", "200"),
    row(3, "Gujranwala", "2000", "2200", "2100", "100"),
])

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, html in {"synthetic_city_2026-11-26.html": CITY,
                       "synthetic_commodity_tomato_2026-11-26.html": TOMATO_2026,
                       "synthetic_commodity_tomato_2008-01-15.html": TOMATO_2008}.items():
        (OUT / name).write_text(html, encoding="utf-8")
        print("wrote", OUT / name)
