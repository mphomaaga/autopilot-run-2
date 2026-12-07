"""Revision 0002: lock columns, reset tables, and an import that keeps passwords."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db import Base, make_engine
from app.models import ResetLink, ResetRequest, User
from app.passwords import hash_password, verify_password
from app.seed import run as seed_run

NOW = datetime(2030, 1, 7, 8, 0)
LATER = NOW + timedelta(hours=24)
VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


# --- migration ----------------------------------------------------------------------


def test_upgrade_matches_models_and_names_every_constraint(engine):
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        assert compare_metadata(ctx, Base.metadata) == []
    insp = inspect(engine)
    assert {"failed_logins", "locked_at"} <= {c["name"] for c in insp.get_columns("users")}
    assert {"ck_reset_requests_status"} == {
        c["name"] for c in insp.get_check_constraints("reset_requests")
    }
    indexes = {i["name"]: i for i in insp.get_indexes("reset_requests")}
    assert set(indexes) == {"uq_reset_requests_user_open", "ix_reset_requests_status_requested"}
    assert indexes["uq_reset_requests_user_open"]["unique"]
    assert {"ck_reset_links_expires_after_created", "ck_reset_links_used_or_replaced"} == {
        c["name"] for c in insp.get_check_constraints("reset_links")
    }
    assert {"uq_reset_links_token_hash", "uq_reset_links_request"} == {
        u["name"] for u in insp.get_unique_constraints("reset_links")
    }
    link_indexes = {i["name"]: i for i in insp.get_indexes("reset_links")}
    assert set(link_indexes) == {"uq_reset_links_user_current"}
    assert link_indexes["uq_reset_links_user_current"]["unique"]
    on_delete = {
        fk["constrained_columns"][0]: fk["options"].get("ondelete")
        for fk in insp.get_foreign_keys("reset_links")
        if fk["referred_table"] == "users"
    }
    assert on_delete == {"user_id": None, "created_by_id": "SET NULL"}


def test_migration_keeps_existing_rows_and_downgrade_works(db_url, alembic_cfg):
    command.upgrade(alembic_cfg, "0001_initial")
    engine = make_engine(db_url)  # foreign keys on
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO labs (name, seats) VALUES ('Lab A', 30), ('Lab B', 30)"
            )
            conn.exec_driver_sql(
                "INSERT INTO users (student_number, password_hash, is_admin) VALUES "
                "('s1', 'h1', 0), ('s2', 'h2', 0), ('admin', 'h3', 1)"
            )
            conn.exec_driver_sql(
                "INSERT INTO slots (lab_id, start_time, end_time) "
                "VALUES (1, '2030-01-07 06:00:00', '2030-01-07 07:00:00')"
            )
            conn.exec_driver_sql(
                "INSERT INTO bookings (slot_id, user_id, created_at) "
                "VALUES (1, 1, '2030-01-01 10:00:00')"
            )

        command.upgrade(alembic_cfg, "head")
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            users = [
                tuple(r)
                for r in conn.exec_driver_sql(
                    "SELECT student_number, password_hash, is_admin, failed_logins, "
                    "locked_at FROM users ORDER BY id"
                )
            ]
            assert users == [
                ("s1", "h1", 0, 0, None),
                ("s2", "h2", 0, 0, None),
                ("admin", "h3", 1, 0, None),
            ]
            assert conn.exec_driver_sql("SELECT count(*) FROM labs").scalar() == 2
            assert conn.exec_driver_sql("SELECT count(*) FROM slots").scalar() == 1
            assert conn.exec_driver_sql("SELECT count(*) FROM bookings").scalar() == 1

        command.downgrade(alembic_cfg, "0001_initial")
        insp = inspect(engine)
        assert {"reset_requests", "reset_links"}.isdisjoint(insp.get_table_names())
        assert {c["name"] for c in insp.get_columns("users")} == {
            "id", "student_number", "password_hash", "is_admin",
        }
        with engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT count(*) FROM users").scalar() == 3
            assert conn.exec_driver_sql("SELECT count(*) FROM bookings").scalar() == 1
    finally:
        engine.dispose()


def test_revision_chain_and_no_batch_on_users():
    source = (VERSIONS / "0002_login_lock_and_resets.py").read_text(encoding="utf-8")
    assert 'down_revision = "0001_initial"' in source
    assert "op.batch_alter_table" not in source
    assert "reset_" not in (VERSIONS / "0001_initial.py").read_text(encoding="utf-8")


# --- constraints --------------------------------------------------------------------


def add_user(session, number, is_admin=False):
    user = User(student_number=number, password_hash="x", is_admin=is_admin)
    session.add(user)
    session.commit()
    return user


def add_request(session, user, status="open"):
    req = ResetRequest(user_id=user.id, requested_at=NOW, status=status)
    session.add(req)
    session.commit()
    return req


def add_link(session, req, token="t1", admin=None, **kwargs):
    link = ResetLink(
        request_id=req.id,
        user_id=req.user_id,
        token_hash=token,
        created_by_id=admin.id if admin else None,
        created_at=NOW,
        expires_at=LATER,
        **kwargs,
    )
    session.add(link)
    session.commit()
    return link


def test_user_lock_columns_default_to_zero_and_null(session):
    user = add_user(session, "s1")
    assert user.failed_logins == 0
    assert user.locked_at is None


def test_request_status_defaults_to_open_and_must_be_known(session):
    user = add_user(session, "s1")
    req = ResetRequest(user_id=user.id, requested_at=NOW)
    session.add(req)
    session.commit()
    assert req.status == "open"
    other = add_user(session, "s2")
    with pytest.raises(IntegrityError):
        add_request(session, other, status="closed")


def test_second_open_request_refused_but_done_ones_dont_count(session):
    user = add_user(session, "s1")
    first = add_request(session, user)
    with pytest.raises(IntegrityError):
        add_request(session, user)
    session.rollback()
    first.status = "done"
    session.commit()
    add_request(session, user)  # a new open one is fine once the first is done
    add_request(session, user, status="done")  # and any number of done ones


def test_second_link_from_one_request_refused(session):
    user = add_user(session, "s1")
    req = add_request(session, user)
    add_link(session, req, "t1", replaced_at=NOW)
    with pytest.raises(IntegrityError):
        add_link(session, req, "t2")


def test_duplicate_token_hash_refused(session):
    a, b = add_user(session, "s1"), add_user(session, "s2")
    add_link(session, add_request(session, a), "same")
    with pytest.raises(IntegrityError):
        add_link(session, add_request(session, b), "same")


def test_second_current_link_for_a_student_refused_until_old_is_closed(session):
    user = add_user(session, "s1")
    req1 = add_request(session, user, status="done")
    req2 = add_request(session, user)
    link1 = add_link(session, req1, "t1")
    with pytest.raises(IntegrityError):
        add_link(session, req2, "t2")
    session.rollback()
    link1.replaced_at = NOW + timedelta(hours=1)
    session.commit()
    add_link(session, req2, "t2")


def test_used_link_does_not_count_as_current(session):
    user = add_user(session, "s1")
    req1 = add_request(session, user, status="done")
    add_link(session, req1, "t1", used_at=NOW + timedelta(hours=1))
    add_link(session, add_request(session, user), "t2")


def test_link_checks(session):
    user = add_user(session, "s1")
    req = add_request(session, user)
    with pytest.raises(IntegrityError):  # expires_at must be after created_at
        session.add(
            ResetLink(
                request_id=req.id, user_id=user.id, token_hash="t", created_at=NOW,
                expires_at=NOW,
            )
        )
        session.commit()
    session.rollback()
    with pytest.raises(IntegrityError):  # used and replaced together
        add_link(session, req, "t", used_at=NOW, replaced_at=NOW)


def test_deleting_the_admin_who_created_a_link_nulls_created_by(session):
    admin = add_user(session, "admin", is_admin=True)
    user = add_user(session, "s1")
    link = add_link(session, add_request(session, user), "t1", admin=admin)
    assert link.created_by_id == admin.id
    session.execute(text("DELETE FROM users WHERE id = :i"), {"i": admin.id})
    session.commit()
    session.refresh(link)
    assert link.created_by_id is None


def test_deleting_a_student_with_a_request_is_refused(session):
    user = add_user(session, "s1")
    add_request(session, user)
    with pytest.raises(IntegrityError):
        session.execute(text("DELETE FROM users WHERE id = :i"), {"i": user.id})
        session.commit()


# --- import -------------------------------------------------------------------------


def write_csv(path, *rows):
    path.write_text("student_number,password,is_admin\n" + "".join(r + "\n" for r in rows))
    return path


def users_by_number(session_factory):
    with session_factory() as s:
        return {u.student_number: u for u in s.scalars(select(User))}


def test_import_never_changes_a_changed_password(session_factory, tmp_path):
    path = write_csv(tmp_path / "a.csv", "s1,file-pass,false", "admin,admin-file,true")
    assert seed_run(path, session_factory) == 0
    with session_factory() as s:
        for u in s.scalars(select(User)):
            u.password_hash = hash_password("changed-" + u.student_number)
        s.commit()
    assert seed_run(path, session_factory) == 0
    users = users_by_number(session_factory)
    assert verify_password("changed-s1", users["s1"].password_hash)
    assert verify_password("changed-admin", users["admin"].password_hash)
    assert not verify_password("file-pass", users["s1"].password_hash)


def test_import_unlocks_admins_but_leaves_locked_students(session_factory, tmp_path, capsys):
    path = write_csv(tmp_path / "a.csv", "s1,pw,false", "admin,pw,true", "admin2,pw,true")
    assert seed_run(path, session_factory) == 0
    locked_at = datetime(2030, 1, 5, 9, 30)
    with session_factory() as s:
        for u in s.scalars(select(User).where(User.student_number.in_(["s1", "admin"]))):
            u.failed_logins = 3
            u.locked_at = locked_at
        s.commit()
    capsys.readouterr()
    assert seed_run(path, session_factory) == 0
    users = users_by_number(session_factory)
    assert (users["admin"].failed_logins, users["admin"].locked_at) == (0, None)
    assert (users["admin2"].failed_logins, users["admin2"].locked_at) == (0, None)
    assert (users["s1"].failed_logins, users["s1"].locked_at) == (3, locked_at)
    assert "unlocked: 1" in capsys.readouterr().out


def test_import_resets_failed_count_of_an_unlocked_admin(session_factory, tmp_path):
    path = write_csv(tmp_path / "a.csv", "admin,pw,true")
    assert seed_run(path, session_factory) == 0
    with session_factory() as s:
        s.scalar(select(User)).failed_logins = 2
        s.commit()
    assert seed_run(path, session_factory) == 0
    assert users_by_number(session_factory)["admin"].failed_logins == 0


def test_import_creates_missing_accounts_unlocked_and_prints_no_password(
    session_factory, tmp_path, capsys
):
    path = write_csv(tmp_path / "a.csv", "s1,secret-one,false", "admin,secret-two,true")
    assert seed_run(path, session_factory) == 0
    users = users_by_number(session_factory)
    assert users["s1"].is_admin is False and users["admin"].is_admin is True
    for u in users.values():
        assert (u.failed_logins, u.locked_at) == (0, None)
    assert verify_password("secret-one", users["s1"].password_hash)
    out = capsys.readouterr()
    assert "secret-one" not in out.out + out.err
    assert "secret-two" not in out.out + out.err


def test_malformed_file_changes_nothing_including_locks(session_factory, tmp_path):
    path = write_csv(tmp_path / "a.csv", "admin,pw,true")
    assert seed_run(path, session_factory) == 0
    with session_factory() as s:
        admin = s.scalar(select(User))
        admin.failed_logins, admin.locked_at = 3, NOW
        s.commit()
    write_csv(path, "admin,pw,true", "s2,pw,bogus")
    assert seed_run(path, session_factory) != 0
    admin = users_by_number(session_factory)["admin"]
    assert (admin.failed_logins, admin.locked_at) == (3, NOW)
