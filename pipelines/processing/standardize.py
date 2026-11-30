"""Interim rows -> standardised rows (catalog codes + PKR/kg where a valid conversion exists).

Rules:
- commodity / market / unit are mapped only through catalog aliases; unmapped rows are
  returned separately (never dropped silently, never guessed);
- original values and units are kept; `*_std` columns hold PKR/kg for mass units only;
  count units (dozen, 100 pcs, each) keep their own unit and get no per-kg value;
- price_type is carried through unchanged - wholesale and retail are never merged.
"""

from __future__ import annotations

import pandas as pd

from pipelines.processing.catalog import Catalog
from pipelines.processing.transform import PRICE_COLUMNS

STD_EXTRA = ["commodity_code", "market_code", "city_code", "unit_code", "unit_std_code",
             "min_price_std", "max_price_std", "avg_price_std", "fqp_price_std"]


def standardize(interim: pd.DataFrame, catalog: Catalog) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (standardised rows, unmapped rows with a `reason` column)."""
    df = interim.copy()
    df["commodity_code"] = [catalog.commodity_code(s, n) for s, n in zip(df.source, df.commodity_raw)]
    df["market_code"] = [catalog.market_code(s, n) for s, n in zip(df.source, df.market_raw)]
    df["city_code"] = df.market_code.map(catalog.city_code)
    df["unit_code"] = [catalog.unit_code(s, u) if u is not None else None for s, u in zip(df.source, df.unit_raw)]

    reasons = pd.Series("", index=df.index)
    reasons[df.commodity_code.isna()] += "unmapped_commodity;"
    reasons[df.market_code.isna()] += "unmapped_market;"
    reasons[df.unit_code.isna()] += "unmapped_unit;"
    bad = reasons != ""
    unmapped = df[bad].assign(reason=reasons[bad].str.rstrip(";")).reset_index(drop=True)
    ok = df[~bad].copy()

    # pandas turns a None factor (count unit) into NaN, so test with notna - `is not None` would label
    # per-dozen / per-100-pieces prices as PKR/kg (bug found 2026-11-30 when banana was added).
    factors = ok.unit_code.map(catalog.to_per_kg_factor).astype("float64")
    ok["unit_std_code"] = [("pkr_per_kg" if pd.notna(f) else u) for f, u in zip(factors, ok.unit_code)]
    for col in PRICE_COLUMNS:
        vals = pd.to_numeric(ok[col], errors="coerce")
        ok[f"{col}_std"] = (vals * factors.astype(float)).round(4).where(factors.notna(), vals)
    return ok.reset_index(drop=True), unmapped
