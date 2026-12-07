from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends

from app import config
from app.api.deps import get_current_user, require_admin, require_student
from app.main import app
from app.models import User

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
