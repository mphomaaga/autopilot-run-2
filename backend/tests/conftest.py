"""Shared fixtures (owned by the backend foundation issue).

Later issues define any extra fixtures in their own test files.
"""

import os

# Must happen before the app is imported: the app refuses to start without it.
os.environ.setdefault("JWT_SECRET", "test-secret-at-least-32-characters-long")

from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.api.deps import get_db, get_now  # noqa: E402
from app.db import make_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Booking, Closure, Lab, ResetLink, ResetRequest, Slot, User  # noqa: E402
from app.passwords import hash_password  # noqa: E402
from app.services.auth import create_access_token  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Monday 2030-01-07 07:00 Africa/Johannesburg, before the first slot of the day.
DEFAULT_NOW = datetime(2030, 1, 7, 5, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def db_engine(tmp_path_factory):
    """A temporary SQLite file, built once per session with `alembic upgrade head`."""
    url = f"sqlite:///{tmp_path_factory.mktemp('db') / 'test.db'}"
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(cfg, "head")
    engine = make_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def session_factory(db_engine):
    return sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def db(db_engine, session_factory):
    """A session on the test database, with every row deleted first."""
    with db_engine.begin() as conn:
        for table in (ResetLink, ResetRequest, Booking, Closure, Slot, Lab, User):
            conn.execute(delete(table))
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def clock():
    """The clock the app sees, as a one-item dict so it can be changed."""
    return {"now": DEFAULT_NOW}


@pytest.fixture
def set_now(clock):
    """`set_now(dt)` changes the clock the app sees. Default: Monday 2030-01-07 07:00 Joburg."""

    def _set_now(value: datetime) -> None:
        if value.tzinfo is None:
            raise ValueError("set_now needs a timezone-aware datetime")
        clock["now"] = value.astimezone(timezone.utc)

    return _set_now


@pytest.fixture
def client(db, session_factory, clock):
    """A TestClient with `get_db` and `get_now` overridden."""

    def _get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_now] = lambda: clock["now"]
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_now, None)


@pytest.fixture
def make_user(db):
    """`make_user(student_number, password="pw", is_admin=False)` adds a user."""

    def _make_user(student_number: str, password: str = "pw", is_admin: bool = False) -> User:
        user = User(
            student_number=student_number,
            password_hash=hash_password(password),
            is_admin=is_admin,
        )
        db.add(user)
        db.commit()
        return user

    return _make_user


@pytest.fixture
def auth_headers(clock):
    """`auth_headers(user)` is the Authorization header for a token issued at the test clock."""

    def _auth_headers(user: User) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(user, clock['now'])}"}

    return _auth_headers


@pytest.fixture
def student(make_user):
    return make_user("s0000001")


@pytest.fixture
def other_student(make_user):
    return make_user("s0000002")


@pytest.fixture
def admin(make_user):
    return make_user("admin01", is_admin=True)


@pytest.fixture
def labs(db):
    """Lab A, Lab B and Lab C: 30 seats each, active."""
    rows = [Lab(name=f"Lab {letter}", seats=30, is_active=True) for letter in "ABC"]
    db.add_all(rows)
    db.commit()
    return rows
