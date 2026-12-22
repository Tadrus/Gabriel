"""Rule-based calendar kinds for muhasabah evaluations (pure functions).

Precedence: tahunan > bulanan > mingguan > harian.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import TZ_NAME

WEEKLY_WEEKDAY = 6  # Sunday (Python: Mon=0)
TZ = ZoneInfo(TZ_NAME)


def local_date(now_utc: datetime) -> date:
    return now_utc.astimezone(TZ).date()


def kind_for_date(d: date) -> str:
    if d.month == 12 and d.day == 31:
        return "tahunan"
    if (d + timedelta(days=1)).month != d.month:
        return "bulanan"
    if d.weekday() == WEEKLY_WEEKDAY:
        return "mingguan"
    return "harian"


def today_wib(now_utc: datetime | None = None) -> date:
    now = now_utc if now_utc is not None else datetime.now(UTC)
    return local_date(now)