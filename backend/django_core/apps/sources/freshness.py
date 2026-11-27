"""Freshness status of a source or series (pure logic, thresholds come from DataSource).

age = today (PKT) - latest observation date, in days.
- source_unavailable : the last `unavailable_after_failures` fetch attempts all failed (regardless of age)
- no_data            : nothing has ever been observed
- fresh              : age <  delayed_after_days
- delayed            : delayed_after_days <= age < stale_after_days
- stale              : age >= stale_after_days
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Freshness:
    status: str
    latest_observation_date: date | None
    age_days: int | None


def compute_freshness(*, latest_observation_date: date | None, today: date, delayed_after_days: int,
                      stale_after_days: int, consecutive_failures: int = 0,
                      unavailable_after_failures: int = 3) -> Freshness:
    if stale_after_days < delayed_after_days:
        raise ValueError("stale_after_days must be >= delayed_after_days")
    age = (today - latest_observation_date).days if latest_observation_date else None
    if consecutive_failures >= unavailable_after_failures:
        status = "source_unavailable"
    elif age is None:
        status = "no_data"
    elif age < delayed_after_days:
        status = "fresh"
    elif age < stale_after_days:
        status = "delayed"
    else:
        status = "stale"
    return Freshness(status, latest_observation_date, age)
