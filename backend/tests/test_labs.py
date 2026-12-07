from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

from app.models import Booking, Closure, Lab, Slot

# Default test clock: Monday 2030-01-07 07:00 Africa/Johannesburg.
MONDAY = "2030-01-07"
SATURDAY = "2030-01-12"
SUNDAY = "2030-01-13"


def get_slots(client, headers, lab, day):
    return client.get(f"/labs/{lab.id}/slots", params={"date": day}, headers=headers)


def book(db, user, slot_id, cancelled=False):
    now = datetime(2030, 1, 1, tzinfo=timezone.utc).replace(tzinfo=None)
    db.add(
        Booking(
            slot_id=slot_id,
            user_id=user.id,
            created_at=now,
            cancelled_at=now if cancelled else None,
            cancelled_by="student" if cancelled else None,
        )
    )
    db.commit()


def test_list_labs_sorted_and_hides_inactive(client, db, student, auth_headers):
    db.add_all(
        [
            Lab(name="Lab C", seats=30, is_active=True),
            Lab(name="Lab A", seats=30, is_active=True),
            Lab(name="Lab Z", seats=10, is_active=False),
            Lab(name="Lab B", seats=20, is_active=True),
        ]
    )
    db.commit()
    r = client.get("/labs", headers=auth_headers(student))
    assert r.status_code == 200
    body = r.json()
    assert [lab["name"] for lab in body] == ["Lab A", "Lab B", "Lab C"]
    assert set(body[0]) == {"id", "name", "seats"}
    assert body[1]["seats"] == 20


def test_list_labs_works_for_admin(client, labs, admin, auth_headers):
    r = client.get("/labs", headers=auth_headers(admin))
    assert r.status_code == 200
    assert len(r.json()) == 3


def test_no_token_gives_401(client, labs):
    r = client.get("/labs")
    assert r.status_code == 401
    assert r.json()["code"] == "NOT_AUTHENTICATED"
    r = client.get(f"/labs/{labs[0].id}/slots", params={"date": MONDAY})
    assert r.status_code == 401
    assert r.json()["code"] == "NOT_AUTHENTICATED"


def test_weekday_has_ten_hourly_slots_in_order(client, labs, student, auth_headers):
    r = get_slots(client, auth_headers(student), labs[0], MONDAY)
    assert r.status_code == 200
    body = r.json()
    assert body["lab"] == {"id": labs[0].id, "name": "Lab A", "seats": 30}
    assert body["date"] == MONDAY
    assert body["closed"] is False
    slots = body["slots"]
    assert len(slots) == 10
    assert slots[0]["start_time"] == "2030-01-07T06:00:00Z"
    assert slots[0]["end_time"] == "2030-01-07T07:00:00Z"
    assert slots[9]["start_time"] == "2030-01-07T15:00:00Z"
    assert slots[9]["end_time"] == "2030-01-07T16:00:00Z"
    starts = [s["start_time"] for s in slots]
    assert starts == sorted(starts)
    assert all(s["free_seats"] == 30 for s in slots)
    assert all(s["started"] is False for s in slots)
    assert set(slots[0]) == {"id", "start_time", "end_time", "free_seats", "started"}


def test_weekend_has_no_slots(client, labs, student, auth_headers):
    for day in (SATURDAY, SUNDAY):
        r = get_slots(client, auth_headers(student), labs[0], day)
        assert r.status_code == 200
        assert r.json()["slots"] == []
        assert r.json()["closed"] is False


def test_window_edges(client, labs, student, auth_headers):
    h = auth_headers(student)
    assert get_slots(client, h, labs[0], MONDAY).status_code == 200
    assert get_slots(client, h, labs[0], SUNDAY).status_code == 200  # today + 6
    for day in ("2030-01-06", "2030-01-14"):  # yesterday, today + 7
        r = get_slots(client, h, labs[0], day)
        assert r.status_code == 422
        assert r.json()["code"] == "DATE_OUT_OF_WINDOW"


def test_today_is_the_johannesburg_date_just_after_midnight(
    client, labs, student, auth_headers, set_now
):
    # 22:30 UTC on Monday 7 Jan is 00:30 on Tuesday 8 Jan in Johannesburg.
    set_now(datetime(2030, 1, 7, 22, 30, tzinfo=timezone.utc))
    h = auth_headers(student)
    r = get_slots(client, h, labs[0], "2030-01-07")
    assert r.status_code == 422
    assert r.json()["code"] == "DATE_OUT_OF_WINDOW"
    assert get_slots(client, h, labs[0], "2030-01-08").status_code == 200
    assert get_slots(client, h, labs[0], "2030-01-14").status_code == 200
    r = get_slots(client, h, labs[0], "2030-01-15")
    assert r.status_code == 422
    assert r.json()["code"] == "DATE_OUT_OF_WINDOW"


def test_bad_or_missing_date_is_validation_error(client, labs, student, auth_headers):
    h = auth_headers(student)
    r = client.get(f"/labs/{labs[0].id}/slots", headers=h)
    assert r.status_code == 422
    assert r.json()["code"] == "VALIDATION_ERROR"
    r = get_slots(client, h, labs[0], "07-01-2030")
    assert r.status_code == 422
    assert r.json()["code"] == "VALIDATION_ERROR"


def test_free_seats_ignore_cancelled_bookings(
    client, db, labs, student, other_student, admin, auth_headers
):
    h = auth_headers(student)
    first = get_slots(client, h, labs[0], MONDAY).json()["slots"][0]
    book(db, student, first["id"])
    book(db, other_student, first["id"], cancelled=True)
    slots = get_slots(client, h, labs[0], MONDAY).json()["slots"]
    assert slots[0]["free_seats"] == 29
    assert all(s["free_seats"] == 30 for s in slots[1:])
    # Another lab is not affected.
    other = get_slots(client, h, labs[1], MONDAY).json()["slots"]
    assert all(s["free_seats"] == 30 for s in other)


def test_full_slot_has_zero_free_seats(client, db, student, auth_headers):
    lab = Lab(name="Tiny", seats=1, is_active=True)
    db.add(lab)
    db.commit()
    h = auth_headers(student)
    first = get_slots(client, h, lab, MONDAY).json()["slots"][0]
    book(db, student, first["id"])
    assert get_slots(client, h, lab, MONDAY).json()["slots"][0]["free_seats"] == 0


def test_started_slots_are_listed_with_started_true(client, labs, student, auth_headers, set_now):
    # 10:30 Johannesburg: the 08:00, 09:00 and 10:00 slots have started.
    set_now(datetime(2030, 1, 7, 8, 30, tzinfo=timezone.utc))
    slots = get_slots(client, auth_headers(student), labs[0], MONDAY).json()["slots"]
    assert len(slots) == 10
    assert [s["started"] for s in slots] == [True] * 3 + [False] * 7


def test_slot_that_starts_exactly_now_has_started(client, labs, student, auth_headers, set_now):
    set_now(datetime(2030, 1, 7, 7, 0, tzinfo=timezone.utc))  # 09:00 Johannesburg
    slots = get_slots(client, auth_headers(student), labs[0], MONDAY).json()["slots"]
    assert [s["started"] for s in slots] == [True, True] + [False] * 8


def test_closed_lab_and_date(client, db, labs, student, auth_headers):
    db.add(
        Closure(
            lab_id=labs[0].id,
            date=date(2030, 1, 8),
            created_at=datetime(2030, 1, 1),
        )
    )
    db.commit()
    h = auth_headers(student)
    r = get_slots(client, h, labs[0], "2030-01-08")
    assert r.status_code == 200
    assert r.json()["closed"] is True
    assert r.json()["slots"] == []
    # Another date of the same lab, and the same date of another lab, are open.
    assert len(get_slots(client, h, labs[0], "2030-01-09").json()["slots"]) == 10
    other = get_slots(client, h, labs[1], "2030-01-08").json()
    assert other["closed"] is False
    assert len(other["slots"]) == 10


def test_same_ids_on_repeat_and_no_duplicates(client, db, labs, student, auth_headers):
    h = auth_headers(student)
    first = get_slots(client, h, labs[0], MONDAY).json()["slots"]
    second = get_slots(client, h, labs[0], MONDAY).json()["slots"]
    assert [s["id"] for s in first] == [s["id"] for s in second]
    assert db.query(Slot).filter(Slot.lab_id == labs[0].id).count() == 10


def test_concurrent_requests_create_no_duplicates(client, db, labs, student, auth_headers):
    h = auth_headers(student)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: get_slots(client, h, labs[0], MONDAY), range(8)))
    assert all(r.status_code == 200 for r in results)
    id_lists = {tuple(s["id"] for s in r.json()["slots"]) for r in results}
    assert len(id_lists) == 1
    assert len(next(iter(id_lists))) == 10
    assert db.query(Slot).filter(Slot.lab_id == labs[0].id).count() == 10


def test_unknown_lab_gives_404(client, labs, student, auth_headers):
    r = client.get("/labs/9999/slots", params={"date": MONDAY}, headers=auth_headers(student))
    assert r.status_code == 404
    assert r.json()["code"] == "LAB_NOT_FOUND"


def test_inactive_lab_gives_404(client, db, student, auth_headers):
    lab = Lab(name="Old", seats=5, is_active=False)
    db.add(lab)
    db.commit()
    r = get_slots(client, auth_headers(student), lab, MONDAY)
    assert r.status_code == 404
    assert r.json()["code"] == "LAB_NOT_FOUND"
