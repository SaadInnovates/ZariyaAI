"""Baselines every model is compared with (ADR-0012 §6), as predictions for the rows of `features.build_frame`.

- naive: the anchor (last observed weekly value at or before the origin);
- seasonal_naive: the observed value 52 weeks before the TARGET week (NaN if that week has no value);
- ma4: mean of the observed values in the 4 weeks ending at the origin.
"""

from __future__ import annotations

import pandas as pd


def baseline_predictions(frame: pd.DataFrame, wide: pd.DataFrame) -> pd.DataFrame:
    ma4 = wide.rolling(4, min_periods=1).mean()          # mean of observed values only (NaN skipped)
    long_wide = wide.stack().rename("v")
    long_ma = ma4.stack().rename("v")
    seasonal_key = pd.MultiIndex.from_arrays([frame.target_week - pd.Timedelta(weeks=52), frame.series])
    origin_key = pd.MultiIndex.from_arrays([frame.origin, frame.series])
    return pd.DataFrame({
        "naive": frame.anchor.to_numpy(),
        "seasonal_naive": long_wide.reindex(seasonal_key).to_numpy(),
        "ma4": long_ma.reindex(origin_key).to_numpy(),
    }, index=frame.index)
