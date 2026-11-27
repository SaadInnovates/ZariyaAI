"""Duplicate handling within a batch, on the observation natural key.

- Exact duplicates (same key and same price values) collapse to one row.
- Conflicts (same key, different values - e.g. AMIS revised a rate later in the day) keep
  the most recently fetched row; the conflicts are returned so they can be logged.
"""

from __future__ import annotations

import pandas as pd

NATURAL_KEY = ["source", "commodity_code", "market_code", "price_type", "price_date", "unit_std_code"]
VALUE_COLUMNS = ["min_price", "max_price", "avg_price", "fqp_price"]


def deduplicate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (deduplicated rows, conflicting rows that were superseded)."""
    if df.empty:
        return df.copy(), df.iloc[0:0].copy()
    ordered = df.sort_values("fetched_at_utc", kind="stable")
    exact = ordered.drop_duplicates(subset=NATURAL_KEY + VALUE_COLUMNS, keep="last")
    latest = exact.drop_duplicates(subset=NATURAL_KEY, keep="last")
    superseded = exact.loc[~exact.index.isin(latest.index)]
    return latest.sort_index().reset_index(drop=True), superseded.reset_index(drop=True)
