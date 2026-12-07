from datetime import date, datetime, timedelta, timezone

import pytest

from app.api.errors import AppError
from app.models import Booking, Closure, Lab, Slot
from app.services import common, timeutils
from app.services.timeutils import (
    TZ,
    from_db,
    in_window,
    local_day_bounds,
    local_today,
    slot_starts,
    to_utc_naive,
    window_dates,
)

UTC = timezone.utc
MONDAY = date(2030, 1, 7)


def utc(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=UTC)


# --- local date and the window (rules 5.8, 5.20) ------------------------------------


def test_local_today_is_the_johannesburg_date():
    assert local_today(utc(2030, 1, 7, 5, 0)) == MONDAY  # 07:00 local
    assert local_today(utc(2030, 1, 7, 21, 59)) == MONDAY  # 23:59 local


def test_2230_utc_is_the_next_day_in_johannesburg():
    now = utc(2030, 1, 7, 22, 30)
    assert local_today(now) == date(2030, 1, 8)
    assert window_dates(now)[0] == date(2030, 1, 8)
    assert in_window(date(2030, 1, 8), now)
    assert not in_window(MONDAY, now)


def test_midnight_boundary():
    assert local_today(datetime(2030, 1, 7, 21, 59, 59, tzinfo=UTC)) == MONDAY
    assert local_today(utc(2030, 1, 7, 22, 0)) == date(2030, 1, 8)


def test_local_today_accepts_any_aware_timezone():
    assert local_today(datetime(2030, 1, 8, 0, 30, tzinfo=TZ)) == date(2030, 1, 8)


def test_naive_datetimes_are_refused():
    with pytest.raises(ValueError):
        local_today(datetime(2030, 1, 7, 5, 0))


def test_window_is_seven_dates():
    now = utc(2030, 1, 7, 5, 0)
    dates = window_dates(now)
    assert len(dates) == 7
    assert dates[0] == MONDAY
    assert dates[-1] == MONDAY + timedelta(days=6)
    assert dates == [MONDAY + timedelta(days=i) for i in range(7)]


def test_in_window_edges():
    now = utc(2030, 1, 7, 5, 0)
    assert not in_window(MONDAY - timedelta(days=1), now)
    assert in_window(MONDAY, now)
    assert in_window(MONDAY + timedelta(days=6), now)
    assert not in_window(MONDAY + timedelta(days=7), now)


# --- slot starts (rules 5.1, 5.2) ---------------------------------------------------


def test_weekday_has_ten_slot_starts():
    for offset in range(5):  # Monday to Friday
        starts = slot_starts(MONDAY + timedelta(days=offset))
        assert len(starts) == 10
        assert all(s.tzinfo is not None and s.utcoffset() == timedelta(0) for s in starts)
        assert [s.astimezone(TZ).hour for s in starts] == list(range(8, 18))
        assert all(s.astimezone(TZ).minute == 0 for s in starts)
    starts = slot_starts(MONDAY)
    assert starts[0] == utc(2030, 1, 7, 6, 0)
    assert starts[-1] == utc(2030, 1, 7, 15, 0)


def test_weekend_has_no_slot_starts():
    assert slot_starts(date(2030, 1, 12)) == []  # Saturday
    assert slot_starts(date(2030, 1, 13)) == []  # Sunday


def test_local_day_bounds():
    start, end = local_day_bounds(MONDAY)
    assert start == utc(2030, 1, 6, 22, 0)
    assert end == utc(2030, 1, 7, 22, 0)
    # Every slot of the day falls inside.
    assert all(start <= s < end for s in slot_starts(MONDAY))


# --- database conversions -----------------------------------------------------------


def test_to_utc_naive_and_from_db_round_trip():
    aware = utc(2030, 1, 7, 6, 0)
    naive = to_utc_naive(aware)
    assert naive == datetime(2030, 1, 7, 6, 0)
    assert naive.tzinfo is None
    assert from_db(naive) == aware
    assert from_db(naive).tzinfo is not None


def test_to_utc_naive_converts_other_zones():
    local = datetime(2030, 1, 7, 8, 0, tzinfo=TZ)
    assert to_utc_naive(local) == datetime(2030, 1, 7, 6, 0)


# --- services/common.py -------------------------------------------------------------


def test_get_active_lab(db, labs):
    lab = common.get_active_lab(db, labs[0].id)
    assert lab.name == "Lab A"
    labs[1].is_active = False
    db.commit()
    for lab_id in (labs[1].id, 9999):
        with pytest.raises(AppError) as exc:
            common.get_active_lab(db, lab_id)
        assert exc.value.status_code == 404
        assert exc.value.code == "LAB_NOT_FOUND"


def test_is_lab_closed(db, labs):
    db.add(Closure(lab_id=labs[0].id, date=MONDAY, created_at=datetime(2030, 1, 1)))
    db.commit()
    assert common.is_lab_closed(db, labs[0].id, MONDAY)
    assert not common.is_lab_closed(db, labs[0].id, MONDAY + timedelta(days=1))
    assert not common.is_lab_closed(db, labs[1].id, MONDAY)


def test_active_booking_count_and_status(db, labs, student, other_student):
    start = datetime(2030, 1, 7, 6, 0)
    slot = Slot(lab_id=labs[0].id, start_time=start, end_time=start + timedelta(hours=1))
    db.add(slot)
    db.flush()
    created = datetime(2030, 1, 1)
    active = Booking(slot_id=slot.id, user_id=student.id, created_at=created)
    by_admin = Booking(
        slot_id=slot.id, user_id=other_student.id, created_at=created,
        cancelled_at=created, cancelled_by="admin",
    )  # fmt: skip
    db.add_all([active, by_admin])
    db.commit()
    assert common.active_booking_count(db, slot.id) == 1
    assert common.booking_status(active) == "active"
    assert common.booking_status(by_admin) == "cancelled_by_admin"
    by_admin.cancelled_by = "student"
    assert common.booking_status(by_admin) == "cancelled_by_student"


def test_write_lock_is_a_lock():
    assert common.write_lock.acquire(blocking=False)
    common.write_lock.release()


def test_labs_fixture(labs):
    assert [(lab.name, lab.seats, lab.is_active) for lab in labs] == [
        ("Lab A", 30, True),
        ("Lab B", 30, True),
        ("Lab C", 30, True),
    ]
    assert isinstance(labs[0], Lab)
