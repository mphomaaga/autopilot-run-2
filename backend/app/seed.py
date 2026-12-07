"""Seed the labs and the accounts: ``python -m app.seed [--accounts PATH]``.

Safe to run again. Labs that already exist are never changed (rule 5.18). Accounts come
only from a CSV file (rule 5.17); passwords are hashed and never printed. An account that
already exists keeps its password (rule 5.21); admins in the file are unlocked.
"""

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db import SessionLocal
from app.models import Lab, User
from app.passwords import hash_password

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ACCOUNTS = Path("seed_data/accounts.csv")
SAMPLE_ACCOUNTS = "seed_data/accounts.sample.csv"

LABS = [("Lab A", 30), ("Lab B", 30), ("Lab C", 30)]
COLUMNS = ["student_number", "password", "is_admin"]
MAX_STUDENT_NUMBER = 32
MAX_PASSWORD = 128


class MalformedAccounts(Exception):
    """A row of the accounts file is not valid. ``row`` is the line number in the file."""

    def __init__(self, row: int, problem: str):
        super().__init__(f"row {row}: {problem}")
        self.row = row
        self.problem = problem


@dataclass(frozen=True)
class Account:
    student_number: str
    password: str
    is_admin: bool


def read_accounts(path: Path) -> list[Account]:
    """Read and check every row. Raises MalformedAccounts on the first bad row."""
    accounts: list[Account] = []
    # newline="" is what the csv module wants; utf-8-sig drops a spreadsheet's BOM.
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None or [h.strip() for h in header] != COLUMNS:
            raise MalformedAccounts(
                reader.line_num or 1,
                f"header must be {','.join(COLUMNS)}",
            )
        for values in reader:
            row = reader.line_num
            if not values:  # blank line
                continue
            if len(values) != len(COLUMNS):
                raise MalformedAccounts(
                    row, f"expected {len(COLUMNS)} columns, found {len(values)}"
                )
            student_number = values[0].strip()
            password = values[1]
            is_admin_text = values[2].strip().lower()
            if not student_number:
                raise MalformedAccounts(row, "student_number is empty")
            if len(student_number) > MAX_STUDENT_NUMBER:
                raise MalformedAccounts(
                    row, f"student_number is longer than {MAX_STUDENT_NUMBER} characters"
                )
            if not password:
                raise MalformedAccounts(row, "password is empty")
            if len(password) > MAX_PASSWORD:
                raise MalformedAccounts(
                    row, f"password is longer than {MAX_PASSWORD} characters"
                )
            if is_admin_text not in ("true", "false"):
                raise MalformedAccounts(row, "is_admin must be true or false")
            accounts.append(Account(student_number, password, is_admin_text == "true"))
    return accounts


def seed_labs(session: Session) -> int:
    """Insert the labs whose name doesn't exist yet. Existing labs are left alone."""
    existing = set(session.scalars(select(Lab.name)))
    created = 0
    for name, seats in LABS:
        if name not in existing:
            session.add(Lab(name=name, seats=seats, is_active=True))
            created += 1
    session.commit()
    return created


def seed_accounts(session: Session, accounts: list[Account]) -> tuple[int, int, int]:
    """Add the accounts that are missing, in one transaction.

    Returns (created, already_existed, admins_unlocked). An account that exists keeps its
    password (rule 5.21), so a password set through a reset link survives a restart.
    ``is_admin`` follows the file. An admin in the file is unlocked; a student's lock
    columns are never touched.
    """
    created = existing = unlocked = 0
    try:
        for account in accounts:
            user = session.scalar(
                select(User).where(User.student_number == account.student_number)
            )
            if user is None:
                session.add(
                    User(
                        student_number=account.student_number,
                        password_hash=hash_password(account.password),
                        is_admin=account.is_admin,
                        failed_logins=0,
                        locked_at=None,
                    )
                )
                session.flush()
                created += 1
            else:
                user.is_admin = account.is_admin
                if user.is_admin:
                    if user.locked_at is not None:
                        unlocked += 1
                    user.failed_logins = 0
                    user.locked_at = None
                existing += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return created, existing, unlocked


def run(accounts_path: Path, session_factory: sessionmaker = SessionLocal) -> int:
    """Seed the labs, then the accounts. Returns the process exit code."""
    with session_factory() as session:
        labs_created = seed_labs(session)
        print(f"Labs created: {labs_created}")

        if not accounts_path.exists():
            print(
                f"WARNING: accounts file {accounts_path} not found, so no accounts were "
                f"seeded. Copy {SAMPLE_ACCOUNTS} to {DEFAULT_ACCOUNTS} and edit it, or "
                "pass --accounts PATH.",
                file=sys.stderr,
            )
            return 0

        try:
            accounts = read_accounts(accounts_path)
        except MalformedAccounts as e:
            print(f"ERROR: {accounts_path}: {e}. No accounts were saved.", file=sys.stderr)
            return 1

        created, existing, unlocked = seed_accounts(session, accounts)
        print(
            f"Accounts created: {created}, already existed: {existing}, "
            f"locked admin accounts unlocked: {unlocked}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.seed", description=__doc__)
    parser.add_argument(
        "--accounts",
        type=Path,
        default=DEFAULT_ACCOUNTS,
        help=f"accounts CSV (default: {DEFAULT_ACCOUNTS}, relative to backend/)",
    )
    args = parser.parse_args(argv)
    return run(args.accounts)


if __name__ == "__main__":
    sys.exit(main())
