"""Opening hours, the booking window and UTC <-> Africa/Johannesburg (rules 5.1, 5.2, 5.8, 5.20).

Aware datetimes are UTC. The database stores naive UTC; use `to_utc_naive` going in and
`from_db` coming out.
"""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Johannesburg")
UTC = timezone.utc

OPEN_HOUR = 8
SLOTS_PER_DAY = 10  # 08:00-18:00, one hour each
WINDOW_DAYS = 7  # today plus the next 6 days


def _aware_utc(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError("expected a timezone-aware datetime")
    return now.astimezone(UTC)


def local_today(now: datetime) -> date:
    """Today's date in Africa/Johannesburg."""
    return _aware_utc(now).astimezone(TZ).date()


def window_dates(now: datetime) -> list[date]:
    """The 7 dates a student may book: today to today + 6 days (rule 5.8)."""
    today = local_today(now)
    return [today + timedelta(days=i) for i in range(WINDOW_DAYS)]


def in_window(d: date, now: datetime) -> bool:
    today = local_today(now)
    return today <= d <= today + timedelta(days=WINDOW_DAYS - 1)


def slot_starts(d: date) -> list[datetime]:
    """Aware UTC starts of the 10 slots (08:00-17:00 local) on a weekday, [] at weekends."""
    if d.weekday() >= 5:
        return []
    return [
        datetime.combine(d, time(OPEN_HOUR + i), tzinfo=TZ).astimezone(UTC)
        for i in range(SLOTS_PER_DAY)
    ]


def local_day_bounds(d: date) -> tuple[datetime, datetime]:
    """Aware UTC range [start, end) of the local date `d`, for "slots on date d" queries."""
    start = datetime.combine(d, time(0), tzinfo=TZ).astimezone(UTC)
    end = datetime.combine(d + timedelta(days=1), time(0), tzinfo=TZ).astimezone(UTC)
    return start, end


def to_utc_naive(dt: datetime) -> datetime:
    """Aware datetime -> naive UTC, as stored in SQLite."""
    return _aware_utc(dt).replace(tzinfo=None)


def from_db(dt: datetime) -> datetime:
    """Naive UTC from SQLite -> aware UTC."""
    if dt.tzinfo is not None:
        return dt.astimezone(UTC)
    return dt.replace(tzinfo=UTC)
