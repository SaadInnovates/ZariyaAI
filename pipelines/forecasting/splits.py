"""Expanding-window walk-forward folds (ADR-0012 §5).

Every fold refits on data available at its start and forecasts the origins of the next block of weeks.
A training row (origin o, horizon h) is usable at fold start F only if its target week o + h <= F — the target
must already be known when the model is fitted.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from pipelines.forecasting import config as C


@dataclass(frozen=True)
class Fold:
    number: int
    start: pd.Timestamp            # refit date: everything <= start is known
    test_origins: tuple[pd.Timestamp, ...]


def walk_forward(index: pd.DatetimeIndex, first_origin: str = C.FIRST_ORIGIN, every: int = C.REFIT_EVERY_WEEKS,
                 max_horizon: int = max(C.EVALUATED_HORIZONS)) -> list[Fold]:
    """Folds over a weekly index; origins whose largest target falls after the data are still kept (their long
    horizons simply have no target and are skipped), so the most recent weeks are evaluated at short horizons."""
    weeks = index[index >= pd.Timestamp(first_origin)]
    folds = []
    for n, i in enumerate(range(0, len(weeks), every)):
        block = tuple(weeks[i:i + every])
        folds.append(Fold(n, block[0], block))
    return folds


def train_mask(origins: pd.Series, horizon: int, fold: Fold, train_from: str = C.TRAIN_FROM) -> pd.Series:
    """Rows usable for training a horizon-`horizon` model in `fold`: origin >= train_from and target <= fold.start."""
    target = origins + pd.Timedelta(weeks=horizon)
    return (origins >= pd.Timestamp(train_from)) & (target <= fold.start)
