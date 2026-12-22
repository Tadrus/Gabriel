"""Calendar rule tests (plan section 3)."""
from datetime import UTC, date, datetime

import pytest

from app.calendar_rules import kind_for_date, local_date, today_wib


@pytest.mark.parametrize(
    "d,expected",
    [
        (date(2026, 12, 21), "harian"),  # Monday
        (date(2026, 12, 20), "mingguan"),  # Sunday
        (date(2026, 12, 31), "tahunan"),  # Thursday, year-end
        (date(2026, 11, 30), "bulanan"),  # Monday, month-end
        (date(2026, 11, 29), "mingguan"),  # Sunday
        (date(2026, 8, 30), "mingguan"),  # Sunday
        (date(2026, 5, 31), "bulanan"),  # Sunday but month-end (precedence)
        (date(2024, 2, 29), "bulanan"),  # leap-day month-end
        (date(2026, 12, 27), "mingguan"),  # Sunday
        (date(2027, 12, 31), "tahunan"),  # Friday, year-end
    ],
)
def test_kind_for_date(d: date, expected: str) -> None:
    assert kind_for_date(d) == expected


def test_precedence_tahunan_over_bulanan() -> None:
    # 2026-12-31 is both year-end and month-end; tahunan wins.
    assert kind_for_date(date(2026, 12, 31)) == "tahunan"


def test_local_date() -> None:
    # 2026-12-31 16:30 UTC = 2026-12-31 23:30 WIB (same date)
    now = datetime(2026, 12, 31, 16, 30, tzinfo=UTC)
    assert local_date(now) == date(2026, 12, 31)
    # 2026-12-31 17:00 UTC = 2027-01-01 00:00 WIB (next day)
    now = datetime(2026, 12, 31, 17, 0, tzinfo=UTC)
    assert local_date(now) == date(2027, 1, 1)


def test_today_wib_default() -> None:
    assert today_wib() == date.today()


def test_today_wib_with_now() -> None:
    now = datetime(2026, 12, 31, 16, 30, tzinfo=UTC)
    assert today_wib(now) == date(2026, 12, 31)
    # Crossing midnight WIB rolls the date forward.
    now = datetime(2026, 12, 31, 17, 0, tzinfo=UTC)
    assert today_wib(now) == date(2027, 1, 1)