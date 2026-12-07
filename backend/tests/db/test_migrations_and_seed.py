"""Migration, password hashing and seed script tests."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, inspect, select

from app.db import Base, make_engine
from app.models import Booking, Closure, Lab, Slot, User
from app.passwords import hash_password, verify_password
from app.seed import main as seed_main
from app.seed import run as seed_run

BACKEND_DIR = Path(__file__).resolve().parents[2]
SAMPLE_CSV = BACKEND_DIR / "seed_data" / "accounts.sample.csv"
TABLES = {"users", "labs", "slots", "bookings", "closures", "reset_requests", "reset_links"}


# --- migrations ---------------------------------------------------------------------


def test_upgrade_matches_models(engine):
    assert TABLES <= set(inspect(engine).get_table_names())
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        assert compare_metadata(ctx, Base.metadata) == []


def test_upgrade_creates_every_named_constraint_and_index(engine):
    insp = inspect(engine)
    unique = {
        "users": {"uq_users_student_number"},
        "labs": {"uq_labs_name"},
        "slots": {"uq_slots_lab_start"},
        "closures": {"uq_closures_lab_date"},
    }
    for table, names in unique.items():
        assert names <= {u["name"] for u in insp.get_unique_constraints(table)}
    checks = {
        "labs": {"ck_labs_seats_positive"},
        "slots": {"ck_slots_end_after_start"},
        "bookings": {"ck_bookings_cancelled_by", "ck_bookings_cancel_consistent"},
    }
    for table, names in checks.items():
        assert names <= {c["name"] for c in insp.get_check_constraints(table)}
    indexes = {i["name"]: i for i in insp.get_indexes("bookings")}
    assert {"uq_bookings_user_slot_active", "ix_bookings_slot_active",
            "ix_bookings_user_active"} <= set(indexes)
    assert indexes["uq_bookings_user_slot_active"]["unique"]
    assert "ix_slots_start_time" in {i["name"] for i in insp.get_indexes("slots")}


def test_downgrade_removes_everything(engine, alembic_cfg, db_url):
    command.downgrade(alembic_cfg, "base")
    other = make_engine(db_url)
    try:
        assert set(inspect(other).get_table_names()) <= {"alembic_version"}
        # Indexes go with their tables; nothing is left behind.
        with other.connect() as conn:
            leftovers = conn.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        assert leftovers == []
    finally:
        other.dispose()


def test_upgrade_after_downgrade_works(engine, alembic_cfg):
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")


# --- passwords ----------------------------------------------------------------------


def test_hash_and_verify_password():
    hashed = hash_password("student-pass")
    assert hashed.startswith("$argon2")
    assert "student-pass" not in hashed
    assert verify_password("student-pass", hashed) is True


def test_wrong_password_returns_false():
    hashed = hash_password("student-pass")
    assert verify_password("wrong", hashed) is False
    assert verify_password("", hashed) is False


def test_bad_hash_returns_false():
    assert verify_password("student-pass", "not-a-hash") is False


def test_same_password_gets_different_hashes():
    assert hash_password("pw") != hash_password("pw")


# --- seed ---------------------------------------------------------------------------


def write_csv(path, *rows):
    path.write_text("student_number,password,is_admin\n" + "".join(r + "\n" for r in rows))
    return path


def counts(session):
    return {
        model.__name__: session.scalar(select(func.count()).select_from(model))
        for model in (User, Lab, Slot, Booking, Closure)
    }


def test_seed_creates_three_active_labs_with_30_seats(session_factory, tmp_path):
    assert seed_run(tmp_path / "missing.csv", session_factory) == 0
    with session_factory() as s:
        labs = s.scalars(select(Lab).order_by(Lab.name)).all()
    assert [(lab.name, lab.seats, lab.is_active) for lab in labs] == [
        ("Lab A", 30, True),
        ("Lab B", 30, True),
        ("Lab C", 30, True),
    ]


def test_seed_twice_adds_nothing_and_keeps_inactive_lab(session_factory):
    assert seed_run(SAMPLE_CSV, session_factory) == 0
    with session_factory() as s:
        before = counts(s)
        lab_b = s.scalar(select(Lab).where(Lab.name == "Lab B"))
        lab_b.is_active = False
        lab_b.seats = 12
        s.commit()
    assert seed_run(SAMPLE_CSV, session_factory) == 0
    with session_factory() as s:
        assert counts(s) == before
        lab_b = s.scalar(select(Lab).where(Lab.name == "Lab B"))
        assert lab_b.is_active is False
        assert lab_b.seats == 12


def test_seed_reads_accounts_keeps_leading_zeros_and_stores_only_hashes(
    session_factory, tmp_path, capsys
):
    path = write_csv(
        tmp_path / "accounts.csv",
        "0012345,secret-one,false",
        " 0099999 ,Secret Two,TRUE",
    )
    assert seed_run(path, session_factory) == 0
    with session_factory() as s:
        users = {u.student_number: u for u in s.scalars(select(User))}
    assert set(users) == {"0012345", "0099999"}
    assert users["0012345"].is_admin is False
    assert users["0099999"].is_admin is True
    assert users["0012345"].password_hash.startswith("$argon2")
    assert "secret-one" not in users["0012345"].password_hash
    assert verify_password("secret-one", users["0012345"].password_hash)
    assert verify_password("Secret Two", users["0099999"].password_hash)
    out = capsys.readouterr()
    for text in (out.out, out.err):
        assert "secret-one" not in text and "Secret Two" not in text


def test_seed_keeps_password_of_existing_account_and_follows_is_admin(
    session_factory, tmp_path
):
    path = write_csv(tmp_path / "accounts.csv", "s1,old-pass,false")
    assert seed_run(path, session_factory) == 0
    write_csv(path, "s1,new-pass,true")
    assert seed_run(path, session_factory) == 0
    with session_factory() as s:
        users = s.scalars(select(User)).all()
    assert len(users) == 1
    assert users[0].is_admin is True
    assert verify_password("old-pass", users[0].password_hash)
    assert not verify_password("new-pass", users[0].password_hash)


def test_missing_accounts_file_warns_exits_0_and_seeds_labs(
    session_factory, tmp_path, capsys
):
    missing = tmp_path / "nope.csv"
    assert seed_run(missing, session_factory) == 0
    err = capsys.readouterr().err
    assert "WARNING" in err and "nope.csv" in err
    with session_factory() as s:
        assert counts(s)["Lab"] == 3
        assert counts(s)["User"] == 0


@pytest.mark.parametrize(
    "rows, bad_row",
    [
        (["s1,pw"], 3),  # missing column
        (["s1,pw,false,extra"], 3),  # extra column
        ([",pw,false"], 3),  # empty student number
        (["s1,,false"], 3),  # empty password
        (["s" * 33 + ",pw,false"], 3),  # student number too long
        (["s1," + "p" * 129 + ",false"], 3),  # password too long
        (["s1,pw,maybe"], 3),  # is_admin not true/false
        (["s1,pw,"], 3),  # is_admin empty
    ],
    ids=[
        "missing-column", "extra-column", "empty-student-number", "empty-password",
        "long-student-number", "long-password", "bad-is-admin", "empty-is-admin",
    ],
)
def test_malformed_row_fails_with_row_number_and_saves_no_account(
    session_factory, tmp_path, capsys, rows, bad_row
):
    # Row 2 is fine; the bad one is row 3 (header is row 1).
    path = write_csv(tmp_path / "accounts.csv", "s0,good-pass,false", *rows)
    assert seed_run(path, session_factory) != 0
    err = capsys.readouterr().err
    assert f"row {bad_row}" in err
    with session_factory() as s:
        assert counts(s)["User"] == 0


def test_bad_header_fails(session_factory, tmp_path):
    path = tmp_path / "accounts.csv"
    path.write_text("number,pass,admin\ns1,pw,false\n")
    assert seed_run(path, session_factory) != 0
    with session_factory() as s:
        assert counts(s)["User"] == 0


def test_malformed_file_does_not_change_existing_accounts(session_factory, tmp_path):
    path = write_csv(tmp_path / "accounts.csv", "s1,first-pass,false")
    assert seed_run(path, session_factory) == 0
    write_csv(path, "s1,changed-pass,true", "s2,pw,bogus")
    assert seed_run(path, session_factory) != 0
    with session_factory() as s:
        users = s.scalars(select(User)).all()
    assert len(users) == 1
    assert users[0].is_admin is False
    assert verify_password("first-pass", users[0].password_hash)


def test_sample_csv_has_20_students_and_1_admin():
    lines = SAMPLE_CSV.read_text().splitlines()
    assert lines[0] == "student_number,password,is_admin"
    rows = [line.split(",") for line in lines[1:]]
    assert [r[0] for r in rows if r[2] == "false"] == [f"s{n:07d}" for n in range(1, 21)]
    assert [(r[0], r[1]) for r in rows if r[2] == "true"] == [("admin01", "admin-pass")]
    assert {r[1] for r in rows if r[2] == "false"} == {"student-pass"}


def test_seed_from_sample_csv(session_factory):
    assert seed_run(SAMPLE_CSV, session_factory) == 0
    with session_factory() as s:
        users = {u.student_number: u for u in s.scalars(select(User))}
        assert counts(s)["Lab"] == 3
    assert len(users) == 21
    assert sum(u.is_admin for u in users.values()) == 1
    assert users["admin01"].is_admin
    assert users["s0000001"].student_number == "s0000001"
    assert verify_password("student-pass", users["s0000020"].password_hash)
    assert verify_password("admin-pass", users["admin01"].password_hash)


def test_no_real_accounts_csv_is_committed():
    csvs = {p.name for p in (BACKEND_DIR / "seed_data").glob("*.csv")}
    tracked = subprocess.run(
        ["git", "ls-files", "seed_data"], cwd=BACKEND_DIR, capture_output=True, text=True
    )
    if tracked.returncode == 0 and tracked.stdout:
        assert "seed_data/accounts.csv" not in tracked.stdout.split()
    assert "accounts.sample.csv" in csvs


def test_main_with_accounts_argument(engine, db_url, monkeypatch, tmp_path):
    """`--accounts PATH` is parsed; the real CLI wiring runs against DATABASE_URL."""
    path = write_csv(tmp_path / "custom.csv", "0001,cli-pass,false")
    env = {**os.environ, "DATABASE_URL": db_url}
    result = subprocess.run(
        [sys.executable, "-m", "app.seed", "--accounts", str(path)],
        cwd=BACKEND_DIR, env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "cli-pass" not in result.stdout + result.stderr
    with make_engine(db_url).connect() as conn:
        numbers = conn.exec_driver_sql("SELECT student_number FROM users").scalars().all()
        labs = conn.exec_driver_sql("SELECT count(*) FROM labs").scalar()
    assert numbers == ["0001"]
    assert labs == 3


def test_main_returns_exit_code(monkeypatch, tmp_path):
    called = {}
    monkeypatch.setattr("app.seed.run", lambda p: called.setdefault("path", p) and 7)
    assert seed_main(["--accounts", str(tmp_path / "x.csv")]) == 7
    assert called["path"] == tmp_path / "x.csv"
