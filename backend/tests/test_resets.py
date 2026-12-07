"""Reset requests, reset links and setting a new password (US-10, US-11, US-12)."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import ResetLink, ResetRequest, User

LINK_INVALID = {
    "detail": "This link is no longer valid. Ask an admin for a new one",
    "code": "RESET_LINK_INVALID",
}
ADMIN_LOCKED = {
    "detail": "This account is locked. Ask whoever runs the server to unlock it.",
    "code": "ADMIN_ACCOUNT_LOCKED",
}
NOT_LOCKED = {
    "detail": "This account isn't locked. Try logging in.",
    "code": "ACCOUNT_NOT_LOCKED",
}
T0 = datetime(2030, 1, 7, 5, 0, tzinfo=timezone.utc)  # the default test clock


@pytest.fixture
def lock(db):
    """`lock(user)` locks the account directly in the database, as three wrong passwords would."""

    def _lock(user, when=T0):
        row = db.get(User, user.id)
        row.failed_logins = 3
        row.locked_at = when.replace(tzinfo=None)
        db.commit()
        return row

    return _lock


@pytest.fixture
def locked_student(student, lock):
    return lock(student)


def request_reset(client, student_number="s0000001"):
    return client.post("/auth/reset-requests", json={"student_number": student_number})


def list_requests(client, headers):
    return client.get("/admin/reset-requests", headers=headers)


def create_link(client, headers, request_id):
    return client.post(f"/admin/reset-requests/{request_id}/link", headers=headers)


def check(client, token):
    return client.post("/auth/reset-links/check", json={"token": token})


def set_password(client, token, new_password="brand-new-pw"):
    return client.post(
        "/auth/reset-password", json={"token": token, "new_password": new_password}
    )


def login(client, student_number, password):
    return client.post("/auth/login", json={"student_number": student_number, "password": password})


@pytest.fixture
def issue_link(client, admin, auth_headers):
    """`issue_link(student_number)` requests a reset and creates the link. Returns the link JSON."""

    def _issue(student_number="s0000001"):
        assert request_reset(client, student_number).status_code in (200, 201)
        open_ones = list_requests(client, auth_headers(admin)).json()
        request_id = next(r["id"] for r in open_ones if r["student_number"] == student_number)
        r = create_link(client, auth_headers(admin), request_id)
        assert r.status_code == 201
        return r.json()

    return _issue


# --- POST /auth/reset-requests ------------------------------------------------------


def test_locked_student_gets_201_and_appears_on_the_admin_list(
    client, db, admin, locked_student, auth_headers
):
    r = request_reset(client)
    assert r.status_code == 201
    assert r.json() == {"status": "open", "requested_at": "2030-01-07T05:00:00Z"}

    listed = list_requests(client, auth_headers(admin))
    assert listed.status_code == 200
    assert listed.json() == [
        {
            "id": db.query(ResetRequest).one().id,
            "student_number": "s0000001",
            "status": "open",
            "requested_at": "2030-01-07T05:00:00Z",
        }
    ]


def test_asking_again_while_open_gives_200_and_no_second_request(
    client, db, locked_student, set_now
):
    first = request_reset(client)
    set_now(T0 + timedelta(hours=1))
    again = request_reset(client)
    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json() == first.json()  # the original, unchanged
    assert db.query(ResetRequest).count() == 1


def test_spaces_around_the_student_number_are_ignored(client, db, locked_student):
    assert request_reset(client, "  s0000001\t ").status_code == 201
    assert request_reset(client, " s0000001 ").status_code == 200
    assert db.query(ResetRequest).count() == 1


def test_unknown_and_unlocked_accounts_get_the_same_409(client, db, student, other_student, lock):
    lock(other_student)
    unknown = request_reset(client, "s9999999")
    unlocked = request_reset(client, "s0000001")  # `student` exists but isn't locked
    assert unknown.status_code == unlocked.status_code == 409
    assert unknown.json() == unlocked.json() == NOT_LOCKED
    assert db.query(ResetRequest).count() == 0


def test_locked_admin_gets_403_and_no_request(client, db, admin, lock):
    lock(admin)
    r = request_reset(client, "admin01")
    assert r.status_code == 403
    assert r.json() == ADMIN_LOCKED
    assert db.query(ResetRequest).count() == 0


def test_unlocked_admin_gets_the_same_409_as_anyone_unlocked(client, admin):
    r = request_reset(client, "admin01")
    assert r.status_code == 409
    assert r.json() == NOT_LOCKED


def test_request_needs_no_login_and_validates_the_body(client):
    assert request_reset(client, "").status_code == 422
    assert request_reset(client, "x" * 33).status_code == 422
    assert client.post("/auth/reset-requests", json={}).json()["code"] == "VALIDATION_ERROR"


# --- GET /admin/reset-requests ------------------------------------------------------


def test_list_has_only_open_requests_oldest_first(
    client, db, admin, make_user, lock, auth_headers, set_now
):
    people = [make_user(f"s00000{n}") for n in (11, 12, 13)]
    for p in people:
        lock(p)
    # Ask out of id order: the newest student asks first.
    for p, hours in ((people[2], 0), (people[0], 1), (people[1], 2)):
        set_now(T0 + timedelta(hours=hours))
        assert request_reset(client, p.student_number).status_code == 201

    headers = auth_headers(admin)
    assert [r["student_number"] for r in list_requests(client, headers).json()] == [
        "s0000013",
        "s0000011",
        "s0000012",
    ]

    first_id = list_requests(client, headers).json()[0]["id"]
    assert create_link(client, headers, first_id).status_code == 201
    assert [r["student_number"] for r in list_requests(client, headers).json()] == [
        "s0000011",
        "s0000012",
    ]


def test_list_leaves_out_requests_of_accounts_that_are_now_admins(
    client, db, admin, locked_student, auth_headers
):
    request_reset(client)
    row = db.get(User, locked_student.id)
    row.is_admin = True
    db.commit()
    assert list_requests(client, auth_headers(admin)).json() == []


def test_admin_endpoints_refuse_students_and_anonymous_callers(
    client, locked_student, auth_headers
):
    request_reset(client)
    student_headers = auth_headers(locked_student)
    for r in (
        list_requests(client, student_headers),
        create_link(client, student_headers, 1),
    ):
        assert r.status_code == 403
        assert r.json() == {"detail": "Only admins can do this.", "code": "ADMIN_ONLY"}
    for r in (client.get("/admin/reset-requests"), client.post("/admin/reset-requests/1/link")):
        assert r.status_code == 401
        assert r.json()["code"] == "NOT_AUTHENTICATED"


# --- POST /admin/reset-requests/{id}/link -------------------------------------------


def test_create_link_returns_the_token_once_and_stores_only_its_hash(
    client, db, admin, locked_student, auth_headers
):
    request_reset(client)
    request_id = db.query(ResetRequest).one().id
    r = create_link(client, auth_headers(admin), request_id)
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"student_number", "token", "expires_at"}
    assert body["student_number"] == "s0000001"
    assert len(body["token"]) == 43
    assert body["expires_at"] == "2030-01-08T05:00:00Z"  # exactly 24 hours after now

    db.expire_all()
    request = db.query(ResetRequest).one()
    assert request.status == "done"
    link = db.query(ResetLink).one()
    assert link.token_hash == hashlib.sha256(body["token"].encode()).hexdigest()
    assert link.expires_at == link.created_at + timedelta(hours=24)
    assert link.created_by_id == admin.id
    assert link.user_id == locked_student.id and link.request_id == request_id
    # Nothing in the database holds the token itself.
    assert all(body["token"] not in str(v) for v in vars(link).values())


def test_a_request_can_only_be_used_once_and_must_exist(
    client, db, admin, locked_student, auth_headers
):
    request_reset(client)
    request_id = db.query(ResetRequest).one().id
    headers = auth_headers(admin)
    assert create_link(client, headers, request_id).status_code == 201

    done = create_link(client, headers, request_id)
    assert done.status_code == 409
    assert done.json() == {
        "detail": "A link was already created for this request.",
        "code": "RESET_REQUEST_DONE",
    }
    assert db.query(ResetLink).count() == 1

    missing = create_link(client, headers, 9999)
    assert missing.status_code == 404
    assert missing.json() == {
        "detail": "Reset request not found.",
        "code": "RESET_REQUEST_NOT_FOUND",
    }
    assert create_link(client, headers, 0).status_code == 422


def test_request_of_an_account_that_is_now_an_admin_is_not_found(
    client, db, admin, locked_student, auth_headers
):
    request_reset(client)
    request_id = db.query(ResetRequest).one().id
    row = db.get(User, locked_student.id)
    row.is_admin = True
    db.commit()
    r = create_link(client, auth_headers(admin), request_id)
    assert r.status_code == 404
    assert r.json()["code"] == "RESET_REQUEST_NOT_FOUND"
    assert db.query(ResetLink).count() == 0


def test_a_new_request_and_link_replace_the_earlier_unused_one(
    client, db, admin, locked_student, issue_link, set_now
):
    first = issue_link()
    assert check(client, first["token"]).status_code == 204

    # The student lost the link, asks again, and an admin creates a new one (rule 5.32).
    set_now(T0 + timedelta(hours=1))
    second = issue_link()
    assert second["token"] != first["token"]
    assert check(client, first["token"]).status_code == 404
    assert check(client, second["token"]).status_code == 204
    assert db.query(ResetRequest).count() == 2
    assert db.query(ResetLink).count() == 2


def test_a_new_link_replaces_an_expired_unused_one_too(client, db, locked_student, issue_link, set_now):
    first = issue_link()
    set_now(T0 + timedelta(days=3))
    issue_link()
    db.expire_all()
    old = db.query(ResetLink).filter(ResetLink.token_hash == hashlib.sha256(first["token"].encode()).hexdigest()).one()
    assert old.replaced_at is not None and old.used_at is None


def test_a_student_who_got_back_in_can_still_have_the_open_request_served(
    client, admin, locked_student, auth_headers, set_now, db
):
    # Rule 5.30: an open request stays open until an admin creates a link from it.
    request_reset(client)
    row = db.get(User, locked_student.id)
    row.locked_at = None
    row.failed_logins = 0
    db.commit()
    assert len(list_requests(client, auth_headers(admin)).json()) == 1


# --- POST /auth/reset-password ------------------------------------------------------


def test_reset_password_sets_the_password_unlocks_and_uses_up_the_link(
    client, db, admin, locked_student, issue_link, auth_headers
):
    # A token from before the lock (login now refuses the locked account).
    old_token = auth_headers(locked_student)["Authorization"].removeprefix("Bearer ")
    link = issue_link()

    r = set_password(client, link["token"], "a-new-password")
    assert r.status_code == 204
    assert r.content == b""

    db.expire_all()
    user = db.get(User, locked_student.id)
    assert user.locked_at is None
    assert user.failed_logins == 0
    assert db.query(ResetLink).one().used_at is not None

    assert login(client, "s0000001", "a-new-password").status_code == 200
    assert login(client, "s0000001", "pw").status_code == 401
    # A login that already existed keeps working (rule 5.34).
    me = client.get("/labs", headers={"Authorization": f"Bearer {old_token}"})
    assert me.status_code == 200

    # The link is used up.
    again = set_password(client, link["token"], "another-password")
    assert again.status_code == 404
    assert again.json() == LINK_INVALID
    assert check(client, link["token"]).status_code == 404
    assert login(client, "s0000001", "a-new-password").status_code == 200


@pytest.mark.parametrize("length,status", [(7, 422), (8, 204), (128, 204), (129, 422)])
def test_password_length_limits(client, db, locked_student, issue_link, length, status):
    link = issue_link()
    r = set_password(client, link["token"], "p" * length)
    assert r.status_code == status
    if status == 422:
        assert r.json()["code"] == "VALIDATION_ERROR"
        # The link isn't used up and the account is still locked.
        assert check(client, link["token"]).status_code == 204
        db.expire_all()
        assert db.get(User, locked_student.id).locked_at is not None
    else:
        assert login(client, "s0000001", "p" * length).status_code == 200


def test_password_is_used_exactly_as_typed(client, locked_student, issue_link):
    link = issue_link()
    assert set_password(client, link["token"], "  spaces kept  ").status_code == 204
    assert login(client, "s0000001", "  spaces kept  ").status_code == 200
    assert login(client, "s0000001", "spaces kept").status_code == 401


def test_empty_token_is_a_422_and_a_long_one_is_just_invalid(client):
    assert check(client, "").status_code == 422
    assert set_password(client, "").status_code == 422
    assert check(client, "x" * 5000).json() == LINK_INVALID
    assert set_password(client, "x" * 5000).json() == LINK_INVALID


# --- Invalid links: both endpoints, same answer, nothing changes ----------------------


def _snapshot(db, user_id):
    db.expire_all()
    user = db.get(User, user_id)
    links = [
        (l.id, l.used_at, l.replaced_at, l.expires_at)
        for l in db.query(ResetLink).order_by(ResetLink.id)
    ]
    return user.password_hash, user.failed_logins, user.locked_at, links


def _assert_invalid_and_unchanged(client, db, user_id, token):
    before = _snapshot(db, user_id)
    c = check(client, token)
    p = set_password(client, token, "new-password-1")
    for r in (c, p):
        assert r.status_code == 404
        assert r.json() == LINK_INVALID
    assert _snapshot(db, user_id) == before


def test_unknown_link(client, db, locked_student, issue_link):
    issue_link()
    _assert_invalid_and_unchanged(client, db, locked_student.id, "not-a-real-token")


def test_used_link(client, db, locked_student, issue_link):
    link = issue_link()
    assert set_password(client, link["token"], "first-new-pw").status_code == 204
    _assert_invalid_and_unchanged(client, db, locked_student.id, link["token"])


def test_replaced_link(client, db, locked_student, issue_link, set_now):
    first = issue_link()
    set_now(T0 + timedelta(minutes=5))
    issue_link()
    _assert_invalid_and_unchanged(client, db, locked_student.id, first["token"])


def test_link_for_an_account_that_is_now_an_admin(client, db, locked_student, issue_link):
    link = issue_link()
    row = db.get(User, locked_student.id)
    row.is_admin = True
    db.commit()
    _assert_invalid_and_unchanged(client, db, locked_student.id, link["token"])


def test_link_is_valid_just_before_24_hours_and_invalid_exactly_at_24_hours(
    client, db, locked_student, issue_link, set_now
):
    link = issue_link()
    expires = datetime(2030, 1, 8, 5, 0, tzinfo=timezone.utc)
    assert link["expires_at"] == "2030-01-08T05:00:00Z"

    set_now(expires - timedelta(seconds=1))
    assert check(client, link["token"]).status_code == 204

    set_now(expires)
    _assert_invalid_and_unchanged(client, db, locked_student.id, link["token"])

    set_now(expires + timedelta(days=30))
    _assert_invalid_and_unchanged(client, db, locked_student.id, link["token"])


def test_a_link_just_before_24_hours_still_sets_the_password(
    client, locked_student, issue_link, set_now
):
    link = issue_link()
    set_now(T0 + timedelta(hours=24) - timedelta(seconds=1))
    assert set_password(client, link["token"]).status_code == 204
    assert login(client, "s0000001", "brand-new-pw").status_code == 200


def test_check_changes_nothing_and_can_be_repeated(client, db, locked_student, issue_link):
    link = issue_link()
    before = _snapshot(db, locked_student.id)
    for _ in range(3):
        r = check(client, link["token"])
        assert r.status_code == 204
        assert r.content == b""
    assert _snapshot(db, locked_student.id) == before


def test_reset_links_of_other_students_are_independent(
    client, db, make_user, lock, issue_link
):
    a, b = make_user("s0000021"), make_user("s0000022")
    lock(a)
    lock(b)
    link_a, link_b = issue_link("s0000021"), issue_link("s0000022")
    assert set_password(client, link_a["token"]).status_code == 204
    assert check(client, link_b["token"]).status_code == 204
    db.expire_all()
    assert db.get(User, b.id).locked_at is not None


# --- Concurrency and login --------------------------------------------------------------


def test_two_parallel_uses_of_one_link_only_one_succeeds(
    client, locked_student, issue_link, clock
):
    link = issue_link()

    def use(password):
        # Separate clients: a TestClient isn't meant to be shared between threads.
        with TestClient(app) as c:
            return set_password(c, link["token"], password).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(use, ["first-password", "second-password"]))
    assert results == [204, 404]


def test_two_parallel_requests_make_one_open_request(client, db, locked_student):
    def ask(_):
        with TestClient(app) as c:
            return request_reset(c).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = sorted(pool.map(ask, range(4)))
    assert results == [200, 200, 200, 201]
    assert db.query(ResetRequest).count() == 1


def test_login_still_works_as_before(client, student, admin):
    assert login(client, "s0000001", "pw").status_code == 200
    assert login(client, "admin01", "pw").status_code == 200
    assert login(client, "s0000001", "wrong").json()["code"] == "INVALID_CREDENTIALS"
