"""Time helpers. Rule: timestamps are stored in UTC; price dates are PKT calendar dates."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

PKT = ZoneInfo("Asia/Karachi")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def today_pkt() -> date:
    return datetime.now(PKT).date()


def utc_stamp(ts: datetime) -> str:
    """Filesystem-safe UTC timestamp, e.g. 20261127T081530Z."""
    return ts.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
