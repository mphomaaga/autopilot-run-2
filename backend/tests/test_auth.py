from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends

from app import config
from app.api.deps import get_current_user, require_admin, require_student
from app.main import app
from app.models import User
from app.seed import Account, seed_accounts

# Probe routes for the dependencies. The labs, bookings and admin routers are empty here.
_probe = APIRouter(prefix="/_probe")


@_probe.get("/me")
def _me(user: User = Depends(get_current_user)):
    return {"id": user.id}


@_probe.get("/student")
def _student(user: User = Depends(require_student)):
    return {"id": user.id}


@_probe.get("/admin")
def _admin(user: User = Depends(require_admin)):
    return {"id": user.id}


app.include_router(_probe)

NOT_AUTH = {"detail": "Not authenticated.", "code": "NOT_AUTHENTICATED"}


def login(client, student_number, password):
    return client.post(
        "/auth/login", json={"student_number": student_number, "password": password}
    )


def token_for(user_id, *, is_admin=False, exp=None, secret=None, **extra):
    claims = {
        "sub": str(user_id),
        "is_admin": is_admin,
        "exp": exp or datetime(2099, 1, 1, tzinfo=timezone.utc),
        **extra,
    }
    return jwt.encode(claims, secret or config.JWT_SECRET, algorithm="HS256")


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# --- POST /auth/login ---------------------------------------------------------------


def test_student_logs_in(client, student, make_user):
    make_user("s0000009", password="secret-9")
    r = login(client, "s0000009", "secret-9")
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user"] == {"id": body["user"]["id"], "student_number": "s0000009", "is_admin": False}
    claims = jwt.decode(body["access_token"], config.JWT_SECRET, algorithms=["HS256"])
    assert claims["sub"] == str(body["user"]["id"])
    assert claims["is_admin"] is False


def test_admin_logs_in(client, admin):
    r = login(client, "admin01", "pw")
    assert r.status_code == 200
    assert r.json()["user"]["is_admin"] is True


def test_token_works_on_a_protected_route(client, student):
    token = login(client, "s0000001", "pw").json()["access_token"]
    r = client.get("/_probe/me", headers=bearer(token))
    assert r.status_code == 200
    assert r.json() == {"id": student.id}


def test_spaces_around_student_number_are_ignored(client, student):
    r = login(client, "  s0000001 \t", "pw")
    assert r.status_code == 200
    assert r.json()["user"]["student_number"] == "s0000001"


def test_unknown_number_and_wrong_password_look_the_same(client, student):
    unknown = login(client, "s9999999", "pw")
    wrong = login(client, "s0000001", "not-pw")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()
    assert unknown.json()["code"] == "INVALID_CREDENTIALS"
    assert set(unknown.json()) == {"detail", "code"}


def test_128_character_password(client, make_user):
    make_user("s0000010", password="x" * 128)
    assert login(client, "s0000010", "x" * 128).status_code == 200
    wrong = login(client, "s0000010", "y" * 128)
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "INVALID_CREDENTIALS"
    unknown = login(client, "s0000099", "y" * 128)
    assert unknown.status_code == 401
    assert unknown.json()["code"] == "INVALID_CREDENTIALS"


def test_login_body_is_validated(client):
    for body in (
        {},
        {"student_number": "s1"},
        {"student_number": "", "password": "pw"},
        {"student_number": "s1", "password": "p" * 129},
        {"student_number": "s" * 33, "password": "pw"},
    ):
        r = client.post("/auth/login", json=body)
        assert r.status_code == 422, body
        assert r.json()["code"] == "VALIDATION_ERROR"


# --- get_current_user ---------------------------------------------------------------


def test_missing_token_is_401(client, student):
    r = client.get("/_probe/me")
    assert r.status_code == 401
    assert r.json() == NOT_AUTH


def test_malformed_tokens_are_401(client, student):
    for headers in (
        {"Authorization": "Bearer not-a-jwt"},
        {"Authorization": "Bearer "},
        {"Authorization": "Basic dXNlcjpwdw=="},
        {"Authorization": "garbage"},
    ):
        r = client.get("/_probe/me", headers=headers)
        assert r.status_code == 401, headers
        assert r.json() == NOT_AUTH


def test_wrong_signature_is_401(client, student):
    token = token_for(student.id, secret="another-secret-that-is-long-enough-1234")
    r = client.get("/_probe/me", headers=bearer(token))
    assert r.status_code == 401
    assert r.json() == NOT_AUTH


def test_unsigned_token_is_401(client, student):
    token = jwt.encode(
        {"sub": str(student.id), "exp": datetime(2099, 1, 1, tzinfo=timezone.utc)},
        key=None,
        algorithm="none",
    )
    assert client.get("/_probe/me", headers=bearer(token)).status_code == 401


def test_token_without_sub_or_exp_is_401(client, student):
    no_sub = jwt.encode(
        {"exp": datetime(2099, 1, 1, tzinfo=timezone.utc)}, config.JWT_SECRET, algorithm="HS256"
    )
    no_exp = jwt.encode({"sub": str(student.id)}, config.JWT_SECRET, algorithm="HS256")
    for token in (no_sub, no_exp):
        r = client.get("/_probe/me", headers=bearer(token))
        assert r.status_code == 401
        assert r.json() == NOT_AUTH


def test_expired_token_is_401(client, student, set_now):
    # Log in with the clock in the past: the token's exp is long gone by real time.
    set_now(datetime(2020, 1, 1, 8, 0, tzinfo=timezone.utc))
    token = login(client, "s0000001", "pw").json()["access_token"]
    r = client.get("/_probe/me", headers=bearer(token))
    assert r.status_code == 401
    assert r.json() == NOT_AUTH


def test_token_for_deleted_user_is_401(client, student, db, auth_headers):
    headers = auth_headers(student)
    assert client.get("/_probe/me", headers=headers).status_code == 200
    db.delete(db.get(User, student.id))
    db.commit()
    r = client.get("/_probe/me", headers=headers)
    assert r.status_code == 401
    assert r.json() == NOT_AUTH


# --- role checks --------------------------------------------------------------------


def test_require_student_refuses_admins(client, admin, student, auth_headers):
    r = client.get("/_probe/student", headers=auth_headers(admin))
    assert r.status_code == 403
    assert r.json()["code"] == "STUDENT_ONLY"
    assert client.get("/_probe/student", headers=auth_headers(student)).status_code == 200


def test_require_admin_refuses_students(client, admin, student, auth_headers):
    r = client.get("/_probe/admin", headers=auth_headers(student))
    assert r.status_code == 403
    assert r.json()["code"] == "ADMIN_ONLY"
    assert client.get("/_probe/admin", headers=auth_headers(admin)).status_code == 200


def test_roles_come_from_the_database_not_the_token(client, admin, student):
    # A student whose token claims to be an admin is still a student ...
    forged_admin = token_for(student.id, is_admin=True)
    r = client.get("/_probe/admin", headers=bearer(forged_admin))
    assert r.status_code == 403
    assert r.json()["code"] == "ADMIN_ONLY"
    # ... and an admin whose token claims to be a student is still an admin.
    forged_student = token_for(admin.id, is_admin=False)
    assert client.get("/_probe/admin", headers=bearer(forged_student)).status_code == 200
    r = client.get("/_probe/student", headers=bearer(forged_student))
    assert r.status_code == 403
    assert r.json()["code"] == "STUDENT_ONLY"


def test_role_checks_need_login_first(client):
    for path in ("/_probe/student", "/_probe/admin"):
        r = client.get(path)
        assert r.status_code == 401
        assert r.json() == NOT_AUTH


# --- The wrong-password limit (US-9; rules 5.22, 5.23, 5.27-5.29, 5.31, 5.34) ----------

STUDENT_LOCKED = {
    "detail": "This account is locked. Request a reset link to set a new password.",
    "code": "ACCOUNT_LOCKED",
}
ADMIN_LOCKED = {
    "detail": "This account is locked. Ask whoever runs the server to unlock it.",
    "code": "ADMIN_ACCOUNT_LOCKED",
}
INVALID = {"detail": "Student number or password is incorrect.", "code": "INVALID_CREDENTIALS"}


def wrong(client, student_number="s0000001"):
    return login(client, student_number, "not-pw")


def row(db, user):
    db.expire_all()
    return db.get(User, user.id)


def test_first_two_wrong_passwords_are_401_and_the_third_locks(client, db, student):
    for expected in (1, 2):
        r = wrong(client)
        assert r.status_code == 401
        assert r.json() == INVALID
        assert row(db, student).failed_logins == expected
        assert row(db, student).locked_at is None
    r = wrong(client)
    assert r.status_code == 403
    assert r.json() == STUDENT_LOCKED
    saved = row(db, student)
    assert saved.failed_logins == 3
    assert saved.locked_at == datetime(2030, 1, 7, 5, 0)


def test_locked_student_is_refused_even_with_the_right_password(client, db, student):
    for _ in range(3):
        wrong(client)
    for password in ("pw", "not-pw"):
        r = login(client, "s0000001", password)
        assert r.status_code == 403
        assert r.json() == STUDENT_LOCKED
    assert row(db, student).failed_logins == 3


def test_locked_admin_gets_the_fixed_message(client, db, admin):
    for _ in range(2):
        assert wrong(client, "admin01").status_code == 401
    r = wrong(client, "admin01")
    assert r.status_code == 403
    assert r.json() == ADMIN_LOCKED
    r = login(client, "admin01", "pw")
    assert r.status_code == 403
    assert r.json() == ADMIN_LOCKED
    assert row(db, admin).failed_logins == 3


def test_a_correct_login_resets_the_count(client, db, student):
    wrong(client)
    wrong(client)
    assert row(db, student).failed_logins == 2
    assert login(client, "s0000001", "pw").status_code == 200
    assert row(db, student).failed_logins == 0
    assert wrong(client).status_code == 401
    assert wrong(client).status_code == 401
    assert row(db, student).locked_at is None
    assert row(db, student).failed_logins == 2


def test_unknown_number_is_always_401_and_locks_nothing(client, db, student):
    for _ in range(6):
        r = login(client, "s9999999", "pw")
        assert r.status_code == 401
        assert r.json() == INVALID
    assert db.query(User).filter(User.locked_at.is_not(None)).count() == 0
    assert row(db, student).failed_logins == 0


def test_a_422_is_not_counted(client, db, student):
    for body in ({"student_number": "s0000001"}, {"student_number": "s0000001", "password": ""}):
        for _ in range(4):
            assert client.post("/auth/login", json=body).status_code == 422
    assert row(db, student).failed_logins == 0


def test_a_lock_never_expires(client, db, student, set_now):
    for _ in range(3):
        wrong(client)
    set_now(datetime(2031, 1, 7, 5, 0, tzinfo=timezone.utc))
    r = login(client, "s0000001", "pw")
    assert r.status_code == 403
    assert r.json() == STUDENT_LOCKED
    assert row(db, student).locked_at is not None


def test_wrong_passwords_for_one_account_dont_affect_another(client, db, student, other_student):
    for _ in range(3):
        wrong(client)
    assert login(client, "s0000002", "pw").status_code == 200
    assert row(db, other_student).failed_logins == 0


def test_a_token_from_before_the_lock_still_works(client, student):
    token = login(client, "s0000001", "pw").json()["access_token"]
    for _ in range(3):
        wrong(client)
    assert client.get("/_probe/me", headers=bearer(token)).status_code == 200


def test_parallel_wrong_passwords_cant_get_past_the_limit(client, db, student):
    def attempt(_):
        return wrong(client)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))
    statuses = sorted(r.status_code for r in results)
    assert statuses == [401, 401] + [403] * 6
    assert all(r.json() == STUDENT_LOCKED for r in results if r.status_code == 403)
    saved = row(db, student)
    assert saved.failed_logins == 3
    assert saved.locked_at is not None


def test_whole_flow_lock_request_link_new_password(client, db, student, admin, auth_headers):
    for _ in range(3):
        wrong(client)
    assert login(client, "s0000001", "pw").json() == STUDENT_LOCKED

    r = client.post("/auth/reset-requests", json={"student_number": "s0000001"})
    assert r.status_code == 201
    headers = auth_headers(admin)
    open_ones = client.get("/admin/reset-requests", headers=headers).json()
    assert [o["student_number"] for o in open_ones] == ["s0000001"]
    link = client.post(f"/admin/reset-requests/{open_ones[0]['id']}/link", headers=headers)
    assert link.status_code == 201

    r = client.post(
        "/auth/reset-password",
        json={"token": link.json()["token"], "new_password": "a-new-password"},
    )
    assert r.status_code == 204
    assert login(client, "s0000001", "a-new-password").status_code == 200
    r = login(client, "s0000001", "pw")
    assert r.status_code == 401
    assert r.json() == INVALID
    assert row(db, student).locked_at is None


def test_import_unlocks_a_locked_admin_who_keeps_the_same_password(
    client, db, admin, session_factory
):
    for _ in range(3):
        wrong(client, "admin01")
    assert login(client, "admin01", "pw").status_code == 403

    with session_factory() as session:
        seed_accounts(session, [Account("admin01", "some-other-password", True)])

    r = login(client, "admin01", "pw")
    assert r.status_code == 200
    assert r.json()["user"]["is_admin"] is True
    assert row(db, admin).failed_logins == 0
    assert login(client, "admin01", "some-other-password").status_code == 401
