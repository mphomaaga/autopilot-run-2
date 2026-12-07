"""Admin bookings view (US-6) and lab closures (US-7)."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.models import Booking, Closure, Slot
from app.services import timeutils

TODAY = date(2030, 1, 7)  # Monday; the default test clock is 07:00 Johannesburg
TOMORROW = date(2030, 1, 8)


@pytest.fixture
def make_slot(db):
    def _make_slot(lab, d: date, hour: int) -> Slot:
        start = datetime(d.year, d.month, d.day, hour - 2, tzinfo=timezone.utc)  # hour is local
        slot = Slot(
            lab_id=lab.id,
            start_time=timeutils.to_utc_naive(start),
            end_time=timeutils.to_utc_naive(start + timedelta(hours=1)),
        )
        db.add(slot)
        db.commit()
        return slot

    return _make_slot


@pytest.fixture
def make_booking(db):
    def _make_booking(user, slot, created_minutes=0, cancelled_by=None) -> Booking:
        created = datetime(2030, 1, 1, 8, 0) + timedelta(minutes=created_minutes)
        booking = Booking(user_id=user.id, slot_id=slot.id, created_at=created)
        if cancelled_by:
            booking.cancelled_at = created + timedelta(hours=1)
            booking.cancelled_by = cancelled_by
        db.add(booking)
        db.commit()
        return booking

    return _make_booking


def list_bookings(client, headers, lab, d):
    return client.get("/admin/bookings", params={"lab_id": lab.id, "date": d.isoformat()}, headers=headers)


def close(client, headers, lab, d):
    return client.post(f"/admin/labs/{lab.id}/closures", json={"date": d.isoformat()}, headers=headers)


# --- Bookings view ---------------------------------------------------------------


def test_list_bookings_with_status_order_and_scope(
    client, db, admin, student, other_student, labs, auth_headers, make_slot, make_booking
):
    lab_a, lab_b, _ = labs
    s9 = make_slot(lab_a, TODAY, 9)
    s8 = make_slot(lab_a, TODAY, 8)
    s_next = make_slot(lab_a, TOMORROW, 8)
    s_other_lab = make_slot(lab_b, TODAY, 8)
    b_late = make_booking(student, s9, created_minutes=0)
    b_second = make_booking(other_student, s8, created_minutes=5)
    b_first = make_booking(student, s8, created_minutes=1, cancelled_by="student")
    b_admin = make_booking(other_student, s9, created_minutes=2, cancelled_by="admin")
    make_booking(student, s_next)
    make_booking(student, s_other_lab)

    r = list_bookings(client, auth_headers(admin), lab_a, TODAY)
    assert r.status_code == 200
    body = r.json()
    assert body["lab"] == {"id": lab_a.id, "name": "Lab A", "seats": 30}
    assert body["date"] == "2030-01-07"
    assert body["closed"] is False
    assert [b["id"] for b in body["bookings"]] == [b_first.id, b_second.id, b_late.id, b_admin.id]
    assert [b["status"] for b in body["bookings"]] == [
        "cancelled_by_student",
        "active",
        "active",
        "cancelled_by_admin",
    ]
    first = body["bookings"][0]
    assert first["student_number"] == "s0000001"
    assert first["slot"]["start_time"] == "2030-01-07T06:00:00Z"
    assert first["slot"]["end_time"] == "2030-01-07T07:00:00Z"
    assert first["created_at"] == "2030-01-01T08:01:00Z"
    assert first["cancelled_at"] == "2030-01-01T09:01:00Z"
    assert body["bookings"][1]["cancelled_at"] is None


def test_list_bookings_past_future_and_closed(
    client, admin, student, labs, auth_headers, make_slot, make_booking, db
):
    lab = labs[0]
    past = date(2029, 12, 3)
    make_booking(student, make_slot(lab, past, 8))
    r = list_bookings(client, auth_headers(admin), lab, past)
    assert r.status_code == 200 and len(r.json()["bookings"]) == 1

    far = date(2031, 6, 2)
    r = list_bookings(client, auth_headers(admin), lab, far)
    assert r.status_code == 200
    assert r.json()["bookings"] == [] and r.json()["closed"] is False

    db.add(Closure(lab_id=lab.id, date=far, created_at=datetime(2030, 1, 1)))
    db.commit()
    assert list_bookings(client, auth_headers(admin), lab, far).json()["closed"] is True


def test_list_bookings_uses_johannesburg_date(
    client, admin, student, labs, auth_headers, db, make_booking
):
    lab = labs[0]
    # 22:30 UTC on Jan 7 is 00:30 Johannesburg on Jan 8
    slot = Slot(
        lab_id=lab.id, start_time=datetime(2030, 1, 7, 22, 30), end_time=datetime(2030, 1, 7, 23, 30)
    )
    db.add(slot)
    db.commit()
    make_booking(student, slot)
    assert len(list_bookings(client, auth_headers(admin), lab, TODAY).json()["bookings"]) == 0
    assert len(list_bookings(client, auth_headers(admin), lab, TOMORROW).json()["bookings"]) == 1


def test_list_bookings_access_and_errors(client, admin, student, labs, auth_headers, make_user, db):
    lab = labs[0]
    r = list_bookings(client, auth_headers(student), lab, TODAY)
    assert r.status_code == 403 and r.json()["code"] == "ADMIN_ONLY"
    r = client.get("/admin/bookings", params={"lab_id": lab.id, "date": "2030-01-07"})
    assert r.status_code == 401 and r.json()["code"] == "NOT_AUTHENTICATED"
    r = client.get("/admin/bookings", params={"lab_id": 9999, "date": "2030-01-07"}, headers=auth_headers(admin))
    assert r.status_code == 404 and r.json()["code"] == "LAB_NOT_FOUND"
    lab.is_active = False
    db.commit()
    r = list_bookings(client, auth_headers(admin), lab, TODAY)
    assert r.status_code == 404 and r.json()["code"] == "LAB_NOT_FOUND"
    r = client.get("/admin/bookings", params={"lab_id": labs[1].id, "date": "nope"}, headers=auth_headers(admin))
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


# --- Closing a lab ---------------------------------------------------------------


def test_close_cancels_only_not_cancelled_bookings_of_that_lab_and_date(
    client, db, admin, student, other_student, labs, auth_headers, make_slot, make_booking
):
    lab_a, lab_b, _ = labs
    s1 = make_slot(lab_a, TOMORROW, 8)
    s2 = make_slot(lab_a, TOMORROW, 9)
    b1 = make_booking(student, s1)
    b2 = make_booking(other_student, s1)
    b3 = make_booking(student, s2)
    by_student = make_booking(other_student, s2, cancelled_by="student")
    other_date = make_booking(student, make_slot(lab_a, date(2030, 1, 9), 8))
    other_lab = make_booking(student, make_slot(lab_b, TOMORROW, 8))

    r = close(client, auth_headers(admin), lab_a, TOMORROW)
    assert r.status_code == 201
    body = r.json()
    assert body["lab_id"] == lab_a.id and body["date"] == "2030-01-08"
    assert body["cancelled_bookings"] == 3
    assert isinstance(body["id"], int)

    db.expire_all()
    now_naive = datetime(2030, 1, 7, 5, 0)
    for b in (b1, b2, b3):
        db.refresh(b)
        assert b.cancelled_by == "admin" and b.cancelled_at == now_naive
    db.refresh(by_student)
    assert by_student.cancelled_by == "student" and by_student.cancelled_at != now_naive
    for b in (other_date, other_lab):
        db.refresh(b)
        assert b.cancelled_at is None and b.cancelled_by is None

    day = list_bookings(client, auth_headers(admin), lab_a, TOMORROW).json()
    assert day["closed"] is True
    assert sorted(b["status"] for b in day["bookings"]) == [
        "cancelled_by_admin",
        "cancelled_by_admin",
        "cancelled_by_admin",
        "cancelled_by_student",
    ]


def test_close_today_cancels_started_and_finished_bookings(
    client, db, admin, student, labs, auth_headers, set_now, make_slot, make_booking
):
    lab = labs[0]
    set_now(datetime(2030, 1, 7, 12, 30, tzinfo=timeutils.TZ))  # 12:30 Johannesburg
    over = make_booking(student, make_slot(lab, TODAY, 9))
    running = make_booking(student, make_slot(lab, TODAY, 12))
    upcoming = make_booking(student, make_slot(lab, TODAY, 15))
    r = close(client, auth_headers(admin), lab, TODAY)
    assert r.status_code == 201
    assert r.json()["cancelled_bookings"] == 3
    for b in (over, running, upcoming):
        db.refresh(b)
        assert b.cancelled_by == "admin"


def test_close_with_no_bookings_returns_zero(client, admin, labs, auth_headers):
    r = close(client, auth_headers(admin), labs[0], TODAY)
    assert r.status_code == 201 and r.json()["cancelled_bookings"] == 0


def test_close_date_limits(client, admin, labs, auth_headers):
    lab = labs[0]
    assert close(client, auth_headers(admin), lab, TODAY).status_code == 201
    assert close(client, auth_headers(admin), lab, TODAY + timedelta(days=365)).status_code == 201
    r = close(client, auth_headers(admin), lab, TODAY - timedelta(days=1))
    assert r.status_code == 422 and r.json()["code"] == "DATE_IN_PAST"


def test_today_is_the_johannesburg_date(client, admin, labs, auth_headers, set_now):
    # 23:30 UTC on Jan 7 is 01:30 Johannesburg on Jan 8: Jan 7 is already in the past.
    set_now(datetime(2030, 1, 7, 23, 30, tzinfo=timezone.utc))
    r = close(client, auth_headers(admin), labs[0], TODAY)
    assert r.status_code == 422 and r.json()["code"] == "DATE_IN_PAST"
    assert close(client, auth_headers(admin), labs[0], TOMORROW).status_code == 201


def test_close_twice_is_409(client, db, admin, student, labs, auth_headers, make_slot, make_booking):
    lab = labs[0]
    slot = make_slot(lab, TOMORROW, 8)
    assert close(client, auth_headers(admin), lab, TOMORROW).status_code == 201
    # A booking made later (e.g. a stray row) is not touched by the second attempt.
    late = make_booking(student, slot)
    r = close(client, auth_headers(admin), lab, TOMORROW)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_CLOSED"
    db.refresh(late)
    assert late.cancelled_at is None
    # Another lab on the same date is still open.
    assert close(client, auth_headers(admin), labs[1], TOMORROW).status_code == 201
    assert db.query(Closure).count() == 2


def test_close_access_and_errors(client, admin, student, labs, auth_headers, db):
    lab = labs[0]
    r = close(client, auth_headers(student), lab, TOMORROW)
    assert r.status_code == 403 and r.json()["code"] == "ADMIN_ONLY"
    r = client.post(f"/admin/labs/{lab.id}/closures", json={"date": "2030-01-08"})
    assert r.status_code == 401 and r.json()["code"] == "NOT_AUTHENTICATED"
    r = client.post("/admin/labs/9999/closures", json={"date": "2030-01-08"}, headers=auth_headers(admin))
    assert r.status_code == 404 and r.json()["code"] == "LAB_NOT_FOUND"
    lab.is_active = False
    db.commit()
    r = close(client, auth_headers(admin), lab, TOMORROW)
    assert r.status_code == 404 and r.json()["code"] == "LAB_NOT_FOUND"
    for body in ({}, {"date": "not-a-date"}):
        r = client.post(f"/admin/labs/{labs[1].id}/closures", json=body, headers=auth_headers(admin))
        assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert db.query(Closure).count() == 0


def test_close_sends_no_notifications(client, admin, student, labs, auth_headers, monkeypatch, make_slot, make_booking):
    import smtplib

    def boom(*args, **kwargs):
        raise AssertionError("an email was attempted")

    monkeypatch.setattr(smtplib.SMTP, "__init__", boom)
    make_booking(student, make_slot(labs[0], TOMORROW, 8))
    assert close(client, auth_headers(admin), labs[0], TOMORROW).status_code == 201
