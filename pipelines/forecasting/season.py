"""When AMIS publishes a commodity: the seasonal profile of a weekly series (ADR-0015).

Many vegetables and fruits (carrot, radish, turnip, guava, ...) are only in the mandi part of the year, and AMIS
publishes no price out of season. Counting those weeks as "missing" made the ADR-0012 coverage rule refuse them.

Rules (constants in config, fixed before looking at results):
- week-of-year of a W-WED week = ISO week of its Wednesday, week 53 counted as 52;
- the profile uses the last SEASON_YEARS complete calendar years before `as_of` (nothing after `as_of`: leak-free);
  only years with at least one price count, and at least SEASON_MIN_YEARS of them are needed;
- a week-of-year is in season when a price was published in it in >= SEASON_MIN_SHARE of those years;
- a series with <= SEASONAL_MAX_WEEKS in-season weeks is seasonal; any other series is in season all year.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from pipelines.forecasting import config as C

ALL_WEEKS = frozenset(range(1, 53))
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def week_of_year(ts) -> int:
    return min(int(pd.Timestamp(ts).isocalendar().week), 52)


@dataclass(frozen=True)
class SeasonProfile:
    in_season: frozenset[int] = ALL_WEEKS
    seasonal: bool = False
    years: int = 0                               # years the profile was computed from (0 = too little history)

    def contains(self, week_end) -> bool:
        return not self.seasonal or week_of_year(week_end) in self.in_season

    def months(self) -> str:
        """The in-season months as ranges, e.g. 'Nov–Apr' or 'Jan–Mar, Jul–Sep' ('' for non-seasonal series)."""
        return months_label(self.in_season) if self.seasonal else ""


def season_profile(col: pd.Series, as_of) -> SeasonProfile:
    """Profile of one weekly series (index = W-WED week ends, NaN = no price), from weeks <= `as_of` only."""
    s = col.loc[:pd.Timestamp(as_of)].dropna()
    last_year = pd.Timestamp(as_of).year - 1
    window = set(range(last_year - C.SEASON_YEARS + 1, last_year + 1))
    s = s[s.index.year.isin(window)]
    years = sorted(set(s.index.year))
    if len(years) < C.SEASON_MIN_YEARS:
        return SeasonProfile(years=len(years))
    present = pd.DataFrame({"year": s.index.year, "week": [week_of_year(t) for t in s.index]}).drop_duplicates()
    share = present.groupby("week").year.nunique() / len(years)
    in_season = frozenset(int(w) for w, v in share.items() if v >= C.SEASON_MIN_SHARE)
    if len(in_season) > C.SEASONAL_MAX_WEEKS:
        return SeasonProfile(years=len(years))
    return SeasonProfile(in_season=in_season, seasonal=True, years=len(years))


def season_profiles(wide: pd.DataFrame, as_of) -> dict[str, SeasonProfile]:
    return {sid: season_profile(wide[sid], as_of) for sid in wide.columns}


def months_label(weeks: frozenset[int]) -> str:
    """Months with at least two in-season weeks (Wednesdays of a reference year), joined into circular ranges."""
    count = [0] * 12
    for w in weeks:
        count[date.fromisocalendar(2025, w, 3).month - 1] += 1
    on = [c >= 2 for c in count]
    if not any(on):
        return ""
    if all(on):
        return "all year"
    start = next(i for i in range(12) if on[i] and not on[i - 1])   # a month that begins a run (wraps around)
    ranges, i = [], start
    for _ in range(12):
        if on[i % 12] and not on[(i - 1) % 12]:
            j = i
            while on[(j + 1) % 12]:
                j += 1
            a, b = MONTHS[i % 12], MONTHS[j % 12]
            ranges.append(a if a == b else f"{a}–{b}")
        i += 1
    return ", ".join(ranges)
