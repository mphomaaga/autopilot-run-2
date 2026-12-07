"""POST /bookings, DELETE /bookings/{id} and GET /me/bookings (US-3, US-4, US-5)."""

import threading
from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Booking, Closure, Slot
from app.services.timeutils import TZ, to_utc_naive

# The default test clock is Monday 2030-01-07 07:00 Joburg.
TODAY = date(2030, 1, 7)


def local_start(d: date, hour: int) -> datetime:
    return datetime.combine(d, time(hour), tzinfo=TZ).astimezone(timezone.utc)


@pytest.fixture
def make_slot(db):
    def _make_slot(lab, d: date = TODAY, hour: int = 8) -> Slot:
        start = local_start(d, hour)
        slot = Slot(
            lab_id=lab.id,
            start_time=to_utc_naive(start),
            end_time=to_utc_naive(start + timedelta(hours=1)),
        )
        db.add(slot)
        db.commit()
        return slot

    return _make_slot


@pytest.fixture
def book(client, auth_headers):
    def _book(user, slot_id):
        return client.post("/bookings", json={"slot_id": slot_id}, headers=auth_headers(user))

    return _book


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


# ---- book ---------------------------------------------------------------


def test_book_success(book, student, labs, make_slot, db):
    slot = make_slot(labs[0])
    r = book(student, slot.id)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "active"
    assert body["lab"] == {"id": labs[0].id, "name": "Lab A"}
    assert body["slot"] == {
        "id": slot.id,
        "start_time": "2030-01-07T06:00:00Z",
        "end_time": "2030-01-07T07:00:00Z",
    }
    assert body["created_at"] == "2030-01-07T05:00:00Z"
    assert body["cancelled_at"] is None
    row = db.scalars(select(Booking)).one()
    assert row.slot_id == slot.id and row.user_id == student.id and row.cancelled_at is None


def test_requires_token(client, labs, make_slot):
    slot = make_slot(labs[0])
    assert_error(client.post("/bookings", json={"slot_id": slot.id}), 401, "NOT_AUTHENTICATED")
    assert_error(client.delete("/bookings/1"), 401, "NOT_AUTHENTICATED")
    assert_error(client.get("/me/bookings"), 401, "NOT_AUTHENTICATED")


def test_admin_gets_student_only(client, admin, auth_headers, labs, make_slot):
    slot = make_slot(labs[0])
    h = auth_headers(admin)
    assert_error(client.post("/bookings", json={"slot_id": slot.id}, headers=h), 403, "STUDENT_ONLY")
    assert_error(client.delete("/bookings/1", headers=h), 403, "STUDENT_ONLY")
    assert_error(client.get("/me/bookings", headers=h), 403, "STUDENT_ONLY")


def test_bad_body_is_validation_error(client, student, auth_headers):
    r = client.post("/bookings", json={"slot_id": "x"}, headers=auth_headers(student))
    assert_error(r, 422, "VALIDATION_ERROR")


def test_slot_full_returns_409(book, make_user, db, labs, make_slot):
    from app.models import Lab

    lab = db.get(Lab, labs[0].id)
    lab.seats = 2
    db.commit()
    slot = make_slot(lab)
    users = [make_user(f"s10000{i}") for i in range(3)]
    assert book(users[0], slot.id).status_code == 201
    assert book(users[1], slot.id).status_code == 201
    assert_error(book(users[2], slot.id), 409, "SLOT_FULL")


def test_last_seat_goes_to_exactly_one(client, auth_headers, make_user, db, labs, make_slot):
    from app.models import Lab

    lab = db.get(Lab, labs[0].id)
    lab.seats = 1
    db.commit()
    slot = make_slot(lab)
    users = [make_user(f"s20000{i}") for i in range(8)]
    headers = [auth_headers(u) for u in users]
    results: list[int] = []
    barrier = threading.Barrier(len(users))

    def go(h):
        barrier.wait()
        results.append(client.post("/bookings", json={"slot_id": slot.id}, headers=h).status_code)

    threads = [threading.Thread(target=go, args=(h,)) for h in headers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201] + [409] * 7
    assert len(db.scalars(select(Booking).where(Booking.cancelled_at.is_(None))).all()) == 1


def test_third_booking_same_day_is_limited(book, student, labs, make_slot):
    s1 = make_slot(labs[0], hour=8)
    s2 = make_slot(labs[1], hour=9)
    s3 = make_slot(labs[2], hour=10)
    assert book(student, s1.id).status_code == 201
    assert book(student, s2.id).status_code == 201
    assert_error(book(student, s3.id), 409, "DAILY_LIMIT_REACHED")


def test_daily_limit_is_per_joburg_date(book, student, labs, make_slot):
    s1 = make_slot(labs[0], hour=8)
    s2 = make_slot(labs[0], hour=9)
    tomorrow = make_slot(labs[0], d=TODAY + timedelta(days=1), hour=8)
    assert book(student, s1.id).status_code == 201
    assert book(student, s2.id).status_code == 201
    assert book(student, tomorrow.id).status_code == 201


def test_daily_limit_counts_bookings_already_over(
    book, client, student, labs, make_slot, set_now, auth_headers
):
    s1 = make_slot(labs[0], hour=8)
    s2 = make_slot(labs[0], hour=9)
    s3 = make_slot(labs[0], hour=16)
    assert book(student, s1.id).status_code == 201
    assert book(student, s2.id).status_code == 201
    set_now(local_start(TODAY, 12))  # both bookings are over now
    assert_error(book(student, s3.id), 409, "DAILY_LIMIT_REACHED")


def test_cancelled_bookings_do_not_count_toward_limit(
    book, client, student, other_student, admin, auth_headers, db, labs, make_slot
):
    s = [make_slot(labs[0], hour=h) for h in (8, 9, 10, 11)]
    b1 = book(student, s[0].id).json()["id"]
    b2 = book(student, s[1].id).json()["id"]
    # student cancels one
    assert client.delete(f"/bookings/{b1}", headers=auth_headers(student)).status_code == 204
    assert book(student, s[2].id).status_code == 201
    # an admin cancels another
    row = db.get(Booking, b2)
    row.cancelled_at = to_utc_naive(local_start(TODAY, 7))
    row.cancelled_by = "admin"
    db.commit()
    assert book(student, s[3].id).status_code == 201


def test_time_conflict_across_labs(book, student, labs, make_slot):
    a = make_slot(labs[0], hour=8)
    b = make_slot(labs[1], hour=8)
    assert book(student, a.id).status_code == 201
    assert_error(book(student, b.id), 409, "TIME_CONFLICT")
    assert_error(book(student, a.id), 409, "TIME_CONFLICT")


def test_time_conflict_clears_after_cancel(book, client, auth_headers, student, labs, make_slot):
    a = make_slot(labs[0], hour=8)
    b = make_slot(labs[1], hour=8)
    booking_id = book(student, a.id).json()["id"]
    assert client.delete(f"/bookings/{booking_id}", headers=auth_headers(student)).status_code == 204
    assert book(student, b.id).status_code == 201


def test_rebook_same_slot_after_cancel(book, client, auth_headers, student, labs, make_slot):
    a = make_slot(labs[0], hour=8)
    first = book(student, a.id).json()["id"]
    assert client.delete(f"/bookings/{first}", headers=auth_headers(student)).status_code == 204
    r = book(student, a.id)
    assert r.status_code == 201
    assert r.json()["id"] != first


def test_slot_starting_now_or_earlier(book, student, labs, make_slot, set_now):
    slot = make_slot(labs[0], hour=8)
    set_now(local_start(TODAY, 8))  # exactly the start time
    assert_error(book(student, slot.id), 409, "SLOT_STARTED")
    set_now(local_start(TODAY, 8) + timedelta(minutes=30))
    assert_error(book(student, slot.id), 409, "SLOT_STARTED")
    set_now(local_start(TODAY, 8) - timedelta(seconds=1))
    assert book(student, slot.id).status_code == 201


def test_window_edges(book, student, labs, make_slot):
    last_ok = make_slot(labs[0], d=TODAY + timedelta(days=6))
    too_far = make_slot(labs[0], d=TODAY + timedelta(days=7))
    assert book(student, last_ok.id).status_code == 201
    assert_error(book(student, too_far.id), 422, "DATE_OUT_OF_WINDOW")


def test_window_uses_joburg_date(book, student, labs, make_slot, set_now):
    # 23:30 UTC on Jan 7 is already Jan 8 01:30 in Johannesburg, so Jan 14 is today + 6.
    set_now(datetime(2030, 1, 7, 23, 30, tzinfo=timezone.utc))
    slot = make_slot(labs[0], d=TODAY + timedelta(days=7))
    assert book(student, slot.id).status_code == 201


def test_closed_lab_and_date(book, student, db, labs, make_slot):
    slot = make_slot(labs[0])
    other_lab_slot = make_slot(labs[1])
    db.add(Closure(lab_id=labs[0].id, date=TODAY, created_at=to_utc_naive(local_start(TODAY, 6))))
    db.commit()
    assert_error(book(student, slot.id), 409, "LAB_CLOSED")
    assert book(student, other_lab_slot.id).status_code == 201


def test_inactive_lab(book, student, db, labs, make_slot):
    slot = make_slot(labs[0])
    labs[0].is_active = False
    db.add(labs[0])
    db.commit()
    assert_error(book(student, slot.id), 404, "LAB_NOT_FOUND")


def test_unknown_slot(book, student):
    assert_error(book(student, 9999), 404, "SLOT_NOT_FOUND")


def test_check_order_started_before_window_and_closed(book, student, db, labs, make_slot, set_now):
    # A started slot reports SLOT_STARTED even when its lab is closed that day.
    slot = make_slot(labs[0])
    db.add(Closure(lab_id=labs[0].id, date=TODAY, created_at=to_utc_naive(local_start(TODAY, 6))))
    db.commit()
    set_now(local_start(TODAY, 9))
    assert_error(book(student, slot.id), 409, "SLOT_STARTED")


# ---- my bookings --------------------------------------------------------


def test_my_bookings_only_mine_in_start_order(
    book, client, auth_headers, student, other_student, labs, make_slot
):
    late = make_slot(labs[1], hour=11)
    early = make_slot(labs[0], hour=9)
    theirs = make_slot(labs[2], hour=12)
    assert book(student, late.id).status_code == 201
    assert book(student, early.id).status_code == 201
    assert book(other_student, theirs.id).status_code == 201

    r = client.get("/me/bookings", headers=auth_headers(student))
    assert r.status_code == 200
    assert [b["slot"]["id"] for b in r.json()] == [early.id, late.id]
    assert [b["lab"]["name"] for b in r.json()] == ["Lab A", "Lab B"]


def test_my_bookings_excludes_over_and_student_cancelled(
    book, client, auth_headers, student, labs, make_slot, set_now
):
    h = auth_headers(student)
    s8 = make_slot(labs[0], hour=8)
    s9 = make_slot(labs[0], hour=9)
    next_day = make_slot(labs[0], d=TODAY + timedelta(days=1), hour=8)
    b8 = book(student, s8.id).json()["id"]
    b9 = book(student, s9.id).json()["id"]
    book(student, next_day.id)
    assert client.delete(f"/bookings/{b9}", headers=h).status_code == 204

    listed = client.get("/me/bookings", headers=h).json()
    assert b8 in [b["id"] for b in listed]
    assert b9 not in [b["id"] for b in listed]
    assert [b["slot"]["id"] for b in listed] == [s8.id, next_day.id]
    assert listed[0]["lab"]["name"] == "Lab A"
    assert listed[0]["status"] == "active"

    # at 09:00 the 08:00 slot is over (ends 09:00 exactly) and drops out
    set_now(local_start(TODAY, 9))
    listed = client.get("/me/bookings", headers=h).json()
    assert [b["slot"]["id"] for b in listed] == [next_day.id]


def test_my_bookings_shows_admin_cancelled(
    book, client, auth_headers, student, db, labs, make_slot
):
    slot = make_slot(labs[0])
    booking_id = book(student, slot.id).json()["id"]
    row = db.get(Booking, booking_id)
    row.cancelled_at = to_utc_naive(local_start(TODAY, 7))
    row.cancelled_by = "admin"
    db.commit()
    listed = client.get("/me/bookings", headers=auth_headers(student)).json()
    assert len(listed) == 1
    assert listed[0]["status"] == "cancelled_by_admin"
    assert listed[0]["cancelled_at"] == "2030-01-07T05:00:00Z"


def test_my_bookings_same_start_ordered_by_id_and_empty(
    client, auth_headers, student, db, labs, make_slot
):
    assert client.get("/me/bookings", headers=auth_headers(student)).json() == []
    # Two admin-cancelled bookings with the same start time (different labs) sort by id.
    a = make_slot(labs[0])
    b = make_slot(labs[1])
    for slot in (b, a):
        db.add(
            Booking(
                slot_id=slot.id,
                user_id=student.id,
                created_at=to_utc_naive(local_start(TODAY, 6)),
                cancelled_at=to_utc_naive(local_start(TODAY, 7)),
                cancelled_by="admin",
            )
        )
        db.commit()
    ids = [x["id"] for x in client.get("/me/bookings", headers=auth_headers(student)).json()]
    assert ids == sorted(ids) and len(ids) == 2


# ---- cancel -------------------------------------------------------------


def test_cancel_frees_the_seat(client, book, auth_headers, make_user, db, student, labs, make_slot):
    from app.models import Lab

    lab = db.get(Lab, labs[0].id)
    lab.seats = 1
    db.commit()
    slot = make_slot(lab)
    other = make_user("s0000050")
    booking_id = book(student, slot.id).json()["id"]
    assert_error(book(other, slot.id), 409, "SLOT_FULL")

    r = client.delete(f"/bookings/{booking_id}", headers=auth_headers(student))
    assert r.status_code == 204
    assert r.content == b""
    row = db.get(Booking, booking_id)
    db.refresh(row)
    assert row.cancelled_by == "student"
    assert row.cancelled_at == to_utc_naive(datetime(2030, 1, 7, 5, 0, tzinfo=timezone.utc))
    assert book(other, slot.id).status_code == 201


def test_cancel_started_booking(client, book, auth_headers, student, labs, make_slot, set_now):
    slot = make_slot(labs[0])
    booking_id = book(student, slot.id).json()["id"]
    set_now(local_start(TODAY, 8))
    r = client.delete(f"/bookings/{booking_id}", headers=auth_headers(student))
    assert_error(r, 409, "BOOKING_STARTED")


def test_cancel_twice(client, book, auth_headers, student, labs, make_slot):
    slot = make_slot(labs[0])
    booking_id = book(student, slot.id).json()["id"]
    h = auth_headers(student)
    assert client.delete(f"/bookings/{booking_id}", headers=h).status_code == 204
    assert_error(client.delete(f"/bookings/{booking_id}", headers=h), 409, "BOOKING_ALREADY_CANCELLED")


def test_cancel_admin_cancelled_is_already_cancelled(
    client, book, auth_headers, student, db, labs, make_slot
):
    slot = make_slot(labs[0])
    booking_id = book(student, slot.id).json()["id"]
    row = db.get(Booking, booking_id)
    row.cancelled_at = to_utc_naive(local_start(TODAY, 7))
    row.cancelled_by = "admin"
    db.commit()
    r = client.delete(f"/bookings/{booking_id}", headers=auth_headers(student))
    assert_error(r, 409, "BOOKING_ALREADY_CANCELLED")


def test_cancel_someone_elses_booking(
    client, book, auth_headers, student, other_student, db, labs, make_slot
):
    slot = make_slot(labs[0])
    booking_id = book(student, slot.id).json()["id"]
    r = client.delete(f"/bookings/{booking_id}", headers=auth_headers(other_student))
    assert_error(r, 403, "NOT_OWNER")
    db.expire_all()
    assert db.get(Booking, booking_id).cancelled_at is None


def test_cancel_unknown_booking(client, auth_headers, student):
    assert_error(client.delete("/bookings/9999", headers=auth_headers(student)), 404, "BOOKING_NOT_FOUND")
    assert_error(client.delete("/bookings/0", headers=auth_headers(student)), 422, "VALIDATION_ERROR")
