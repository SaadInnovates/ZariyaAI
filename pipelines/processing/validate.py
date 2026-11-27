"""Row-level data-quality rules.

Each row gets `quality_status` (valid | suspect | invalid) and `quality_flags` (list of codes).
Invalid rows are kept in the issue report and not loaded as observations; suspect rows are
loaded but flagged so analytics/ML can exclude them.

| flag                  | level   | rule |
|-----------------------|---------|------|
| missing_key           | invalid | price_date, commodity_code or market_code missing |
| future_date           | invalid | price_date after `today` |
| all_zero              | invalid | every published price is 0 (PBS uses 0 for "not available") |
| nonpositive_price     | invalid | some price <= 0 while others are positive |
| min_gt_max            | invalid | min_price > max_price |
| ref_outside_range     | suspect | avg/fqp outside [min, max] (1% tolerance) |
| wide_range            | suspect | max / min > `wide_range_ratio` |
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from pipelines.processing.transform import PRICE_COLUMNS

INVALID_FLAGS = {"missing_key", "future_date", "all_zero", "nonpositive_price", "min_gt_max"}
SUSPECT_FLAGS = {"ref_outside_range", "wide_range"}


def _row_flags(row: pd.Series, today: date, wide_range_ratio: float) -> list[str]:
    flags: list[str] = []
    if pd.isna(row.get("price_date")) or not row.get("commodity_code") or not row.get("market_code"):
        flags.append("missing_key")
    elif row["price_date"] > today:
        flags.append("future_date")
    prices = {c: row[c] for c in PRICE_COLUMNS if c in row and pd.notna(row[c])}
    if prices:
        if all(v == 0 for v in prices.values()):
            flags.append("all_zero")
        elif any(v <= 0 for v in prices.values()):
            flags.append("nonpositive_price")
    lo, hi = prices.get("min_price"), prices.get("max_price")
    if lo is not None and hi is not None and lo > 0 and hi > 0:
        if lo > hi:
            flags.append("min_gt_max")
        else:
            for ref in ("avg_price", "fqp_price"):
                v = prices.get(ref)
                if v is not None and v > 0 and not (lo * 0.99 <= v <= hi * 1.01):
                    flags.append("ref_outside_range")
                    break
            if hi / lo > wide_range_ratio:
                flags.append("wide_range")
    return flags


def validate(df: pd.DataFrame, *, today: date, wide_range_ratio: float = 3.0) -> pd.DataFrame:
    out = df.copy()
    out["quality_flags"] = [_row_flags(r, today, wide_range_ratio) for _, r in out.iterrows()]
    out["quality_status"] = [
        "invalid" if set(f) & INVALID_FLAGS else "suspect" if set(f) & SUSPECT_FLAGS else "valid"
        for f in out.quality_flags
    ]
    return out
