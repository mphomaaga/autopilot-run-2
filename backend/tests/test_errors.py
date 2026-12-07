import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import APIRouter

from app.api import schemas
from app.api.errors import AppError
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]

_probe = APIRouter(prefix="/_errprobe")


@_probe.get("/boom")
def _boom():
    raise AppError(409, "SLOT_FULL", "This slot is full.")


@_probe.get("/number")
def _number(n: int):
    return {"n": n}


app.include_router(_probe)


def test_app_error_body(client):
    r = client.get("/_errprobe/boom")
    assert r.status_code == 409
    assert r.json() == {"detail": "This slot is full.", "code": "SLOT_FULL"}


def test_unknown_error_code_is_refused():
    with pytest.raises(ValueError):
        AppError(400, "NOT_A_CODE", "x")


def test_validation_error_has_the_contract_body(client):
    r = client.get("/_errprobe/number", params={"n": "abc"})
    assert r.status_code == 422
    body = r.json()
    assert set(body) == {"detail", "code"}
    assert body["code"] == "VALIDATION_ERROR"
    assert body["detail"].startswith("n: ")


def test_validation_error_names_the_body_field(client):
    r = client.post("/auth/login", json={"student_number": "s1"})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["detail"].startswith("password: ")


def test_unparseable_body_is_a_validation_error(client):
    r = client.post(
        "/auth/login", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 422
    assert r.json()["code"] == "VALIDATION_ERROR"
    assert isinstance(r.json()["detail"], str)


def test_unknown_path_and_wrong_method_keep_fastapi_defaults(client):
    r = client.get("/no-such-path")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}
    r = client.get("/auth/login")
    assert r.status_code == 405


def test_error_codes_match_the_contract():
    contract = {
        "VALIDATION_ERROR", "INVALID_CREDENTIALS", "NOT_AUTHENTICATED", "STUDENT_ONLY",
        "ADMIN_ONLY", "NOT_OWNER", "LAB_NOT_FOUND", "SLOT_NOT_FOUND", "BOOKING_NOT_FOUND",
        "SLOT_STARTED", "LAB_CLOSED", "TIME_CONFLICT", "DAILY_LIMIT_REACHED", "SLOT_FULL",
        "BOOKING_ALREADY_CANCELLED", "BOOKING_STARTED", "ALREADY_CLOSED",
        "DATE_OUT_OF_WINDOW", "DATE_IN_PAST", "ACCOUNT_LOCKED", "ADMIN_ACCOUNT_LOCKED",
        "RESET_REQUEST_NOT_FOUND", "RESET_LINK_INVALID", "ACCOUNT_NOT_LOCKED",
        "RESET_REQUEST_DONE",
    }  # fmt: skip
    assert {c.value for c in schemas.ErrorCode} == contract


def test_datetimes_are_serialised_with_a_z_suffix():
    slot = schemas.SlotTime(
        id=1,
        start_time=datetime(2030, 1, 7, 6, 0, tzinfo=timezone.utc),
        end_time=datetime(2030, 1, 7, 7, 0, 30, 123456),  # naive, as read from SQLite
    )
    assert slot.model_dump(mode="json") == {
        "id": 1,
        "start_time": "2030-01-07T06:00:00Z",
        "end_time": "2030-01-07T07:00:30Z",
    }


def test_all_routers_are_included():
    paths = set(app.openapi()["paths"])
    assert {"/health", "/auth/login"} <= paths


# --- JWT_SECRET ---------------------------------------------------------------------


def _import_app(**env_changes):
    env = {k: v for k, v in os.environ.items() if k != "JWT_SECRET"}
    env.update(env_changes)
    return subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("env", [{}, {"JWT_SECRET": ""}, {"JWT_SECRET": "   "}])
def test_app_refuses_to_start_without_jwt_secret(env):
    result = _import_app(**env)
    assert result.returncode != 0
    assert "JWT_SECRET is not set" in result.stderr


def test_app_starts_with_jwt_secret():
    result = _import_app(JWT_SECRET="x" * 32)
    assert result.returncode == 0, result.stderr
