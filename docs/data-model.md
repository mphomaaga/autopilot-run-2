# Data model

Source: `docs/spec.md` (spec v5 of plan issue #1). "Rule 5.N" is a number from the rule
index in `docs/architecture.md`.

Database: SQLite through SQLAlchemy 2.x, schema managed by Alembic (spec section 8).
`0001_initial` creates the five original tables; `0002_login_lock_and_resets` adds the lock
columns on `users`, `reset_requests` and `reset_links` (see "Migrations").

## Conventions

- **Times.** Every `DATETIME` column holds **UTC** as a naive datetime (SQLite has no
  time zone type). Code converts to timezone-aware UTC when reading and serialises with
  a `Z` suffix in the API. Africa/Johannesburg appears only in the API's `date` values
  and in the frontend display (rule 5.20).
- **Dates.** `closures.date` is a calendar date in **Africa/Johannesburg**, the same
  meaning as the API's `date` parameters.
- **"Not-cancelled booking"** means `bookings.cancelled_at IS NULL`. Everything that
  counts seats or bookings uses this.
- **Foreign keys** are enforced: `backend/app/db.py` runs `PRAGMA foreign_keys=ON` on
  every new SQLite connection, and the engine uses `check_same_thread=False` because
  FastAPI moves requests between threads. Nothing is deleted in normal use, so foreign keys
  block deletes (no `ON DELETE` clause, no cascade). The one exception is
  `reset_links.created_by_id`, which is `ON DELETE SET NULL`.
- **Primary keys** are `INTEGER` autoincrement `id` columns.
- Table names are plural snake_case. Model classes: `User`, `Lab`, `Slot`, `Booking`,
  `Closure`, `ResetRequest`, `ResetLink`, one module each in `backend/app/models/`, all exported from
  `backend/app/models/__init__.py` and sharing `Base` from `backend/app/db.py`.

## Tables

### `users`

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `student_number` | VARCHAR(32) | no | | Login name. Admins log in with one too. Stored stripped of surrounding whitespace |
| `password_hash` | VARCHAR(255) | no | | Argon2 hash, never the password (spec section 6, section 8) |
| `is_admin` | BOOLEAN | no | `false` | Marks admins (US-1) |
| `failed_logins` | INTEGER | no | `0` | Wrong passwords in a row (rule 5.22). 3 on a locked account |
| `locked_at` | DATETIME | yes | `NULL` | UTC. When the account was locked; `NULL` = not locked. Nothing clears it by age (rule 5.23) |

Constraints and indexes:
- `uq_users_student_number` UNIQUE (`student_number`): one account per student number,
  so login identifies exactly one person (US-1).
- `password_hash` NOT NULL: every account logs in with a password (section 8, login method).
- `failed_logins` NOT NULL with a server default, so accounts that already exist start at 0
  and unlocked after the migration. There is no CHECK on either column: adding one would
  mean rebuilding `users` (see "Migrations").

Only three things write the lock columns: login (rules 5.22, 5.29), setting a new password
through a link (rule 5.33), and the account import for admins (rule 5.21).

### `labs`

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `name` | VARCHAR(64) | no | | e.g. `Lab A` |
| `seats` | INTEGER | no | | Seat count, not individual computers (rule 5.4) |
| `is_active` | BOOLEAN | no | `true` | `false` hides the lab and blocks booking (rule 5.18). No screen changes it |

Constraints and indexes:
- `uq_labs_name` UNIQUE (`name`): the seed finds labs by name (rule 5.3).
- `ck_labs_seats_positive` CHECK (`seats > 0`).

### `slots`

One row per lab per one-hour period. Rows are created on demand by the backend the first
time `GET /labs/{lab_id}/slots` is called for a lab and date inside the booking window
(get-or-create, safe to repeat). Nothing pre-generates them and nothing deletes them.

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `lab_id` | INTEGER | no | | FK `labs.id` |
| `start_time` | DATETIME | no | | UTC. On the hour, 08:00-17:00 Africa/Johannesburg = 06:00-15:00 UTC, Monday to Friday (rule 5.1) |
| `end_time` | DATETIME | no | | UTC, `start_time + 1 hour` (rule 5.2) |

Constraints and indexes:
- `uq_slots_lab_start` UNIQUE (`lab_id`, `start_time`): one slot per lab per hour, so
  get-or-create can't make duplicates and every booking of the same hour shares one
  seat count (rules 5.2, 5.4).
- `ck_slots_end_after_start` CHECK (`end_time > start_time`).
- `ix_slots_start_time` on (`start_time`): finding slots by date and by time across labs
  (rules 5.6, 5.7).
- Opening hours and the 1-hour length are enforced by the code that creates slots
  (`backend/app/services/timeutils.py`), not by the database.

### `bookings`

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `slot_id` | INTEGER | no | | FK `slots.id` |
| `user_id` | INTEGER | no | | FK `users.id` |
| `created_at` | DATETIME | no | | UTC, set by the backend when booking |
| `cancelled_at` | DATETIME | yes | `NULL` | UTC. `NULL` = not cancelled |
| `cancelled_by` | VARCHAR(16) | yes | `NULL` | `student` or `admin` (spec section 6, rule 5.15) |

There is no seat or computer column: a booking takes one of the lab's seats in that slot,
not a named computer (rule 5.4, section 9).

Constraints and indexes:
- `ck_bookings_cancelled_by` CHECK (`cancelled_by IS NULL OR cancelled_by IN ('student', 'admin')`).
- `ck_bookings_cancel_consistent` CHECK (`(cancelled_at IS NULL) = (cancelled_by IS NULL)`):
  a cancelled booking always says who cancelled it, so "Cancelled by admin" can be shown
  (rule 5.15).
- `uq_bookings_user_slot_active` UNIQUE (`user_id`, `slot_id`) **WHERE `cancelled_at IS NULL`**
  (partial index; SQLAlchemy `Index(..., unique=True, sqlite_where=...)`): a student can't
  hold two not-cancelled bookings for the same slot (rule 5.7). Cancelled rows don't
  count, so a student can rebook a slot after cancelling it. Holding two bookings at the
  same hour **in different labs** can't be expressed as a constraint here; the backend
  enforces it (`TIME_CONFLICT`).
- `ix_bookings_slot_active` on (`slot_id`, `cancelled_at`): free-seat counts (rules 5.4, 5.11).
- `ix_bookings_user_active` on (`user_id`, `cancelled_at`): the 2-per-day and same-hour
  checks and My bookings (rules 5.5, 5.6, 5.7).

Enforced by the backend, not the database (in one transaction per request, see
`docs/architecture.md`, "Concurrency"):
- Slot full: not-cancelled bookings for the slot < `labs.seats` (rules 5.4, 5.11).
- At most 2 not-cancelled bookings per student per Africa/Johannesburg date, across labs,
  including bookings already over (rules 5.5, 5.6).
- At most one not-cancelled booking per student per `start_time` across labs (rule 5.7).
- Only slots whose `start_time` is after now and whose date is in the window can be
  booked (rules 5.8, 5.9). Only bookings whose slot hasn't started can be cancelled by
  the student (rule 5.10).

### `closures`

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `lab_id` | INTEGER | no | | FK `labs.id` |
| `date` | DATE | no | | Africa/Johannesburg calendar date the lab is closed |
| `created_at` | DATETIME | no | | UTC, set by the backend |

Constraints and indexes:
- `uq_closures_lab_date` UNIQUE (`lab_id`, `date`): one closure per lab and date (spec
  section 6). Closing an already-closed lab-date is a 409 `ALREADY_CLOSED` (rule 5.13);
  the backend checks first and also maps an `IntegrityError` on this index to the same 409.
- There is no way to delete a closure (no reopening, spec section 9).

### `reset_requests`

One row each time a locked student asks for a reset link (US-10). Rows are never deleted.

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `user_id` | INTEGER | no | | FK `users.id`: the student |
| `requested_at` | DATETIME | no | | UTC, set by the backend |
| `status` | VARCHAR(8) | no | `open` | `open`, then `done` once an admin has created a link from it (rule 5.30) |

Constraints and indexes:
- `ck_reset_requests_status` CHECK (`status IN ('open', 'done')`).
- `uq_reset_requests_user_open` UNIQUE (`user_id`) **WHERE `status = 'open'`** (partial
  index): one open request per student (rule 5.30).
- `ix_reset_requests_status_requested` on (`status`, `requested_at`): the admin's list.

Enforced by the backend, not the database: only a locked student account can make a request
(rules 5.30, 5.31).

### `reset_links`

One row per link an admin creates (US-11). Rows are never deleted.

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | INTEGER | no | autoincrement | PK |
| `request_id` | INTEGER | no | | FK `reset_requests.id`: the request it was created from |
| `user_id` | INTEGER | no | | FK `users.id`: the student, same as the request's |
| `token_hash` | VARCHAR(64) | no | | SHA-256 of the token, lowercase hex. The token itself is never stored, so a copy of the database can't be used to reset passwords |
| `created_by_id` | INTEGER | yes | | FK `users.id` **ON DELETE SET NULL**: the admin who created it. Always set on creation; becomes `NULL` if that admin account is removed, which rule 5.21 tells people to do for a forgotten admin password |
| `created_at` | DATETIME | no | | UTC |
| `expires_at` | DATETIME | no | | UTC, `created_at + 24 hours` (rule 5.26) |
| `used_at` | DATETIME | yes | `NULL` | UTC. Set when the new password is saved (rule 5.33) |
| `replaced_at` | DATETIME | yes | `NULL` | UTC. Set on an unused link when a newer one is created for the same student, even if it had already expired (rule 5.32) |

Constraints and indexes:
- `uq_reset_links_token_hash` UNIQUE (`token_hash`): a token finds exactly one link.
- `uq_reset_links_request` UNIQUE (`request_id`): one link per request (rule 5.32).
- `uq_reset_links_user_current` UNIQUE (`user_id`) **WHERE `used_at IS NULL AND replaced_at
  IS NULL`** (partial index): at most one link per student can still work (rule 5.32). Set
  `replaced_at` on the old link, and flush, before inserting the new one.
- `ck_reset_links_expires_after_created` CHECK (`expires_at > created_at`).
- `ck_reset_links_used_or_replaced` CHECK (`used_at IS NULL OR replaced_at IS NULL`).

A link is valid when `used_at` and `replaced_at` are both `NULL`, now is before `expires_at`,
and its user has `is_admin = false` (section 9: no reset links for admin accounts).

## Relationships

```
users 1 ──< bookings >── 1 slots >── 1 labs
                                       1
labs 1 ──< closures                    │
labs 1 ──< slots ──────────────────────┘

users 1 ──< reset_requests 1 ──0..1 reset_links
users 1 ──< reset_links      (user_id: the student)
users 0..1 ──< reset_links   (created_by_id: the admin)
```

SQLAlchemy relationships (for convenience, no cascades): `Booking.user`, `Booking.slot`,
`Slot.lab`, `Closure.lab`, and the reverse lists `User.bookings`, `Slot.bookings`,
`Lab.slots`, `Lab.closures`. Also `ResetRequest.user`, `ResetLink.request` and
`ResetLink.user` (with `foreign_keys=[user_id]`, because `reset_links` has two foreign keys to
`users`). These three have no reverse lists, so `User` needs no new relationships.

## Seed data

`backend/app/seed.py`, run as `python -m app.seed [--accounts PATH]` from `backend/`.
It is safe to run again: a second run adds no rows and changes no passwords. Containers run
it on every start, so restarting one also unlocks the admins in the file.

1. **Labs** (rule 5.3, 5.18): insert each one whose `name` doesn't exist yet. Never change
   an existing lab, or a restart would undo `is_active = false` set in the database:

   | name | seats | is_active |
   |---|---|---|
   | Lab A | 30 | true |
   | Lab B | 30 | true |
   | Lab C | 30 | true |

2. **Accounts** (rules 5.17, 5.21): read the CSV at `--accounts` (default
   `seed_data/accounts.csv`, relative to `backend/`). Header row
   `student_number,password,is_admin`; `is_admin` is `true` or `false`
   (case-insensitive). Each row is matched by `student_number`:
   - **No such account:** create it, with the password hashed with Argon2, `is_admin` from
     the file, and not locked.
   - **The account exists:** never change `password_hash`, so a password set through a
     reset link survives. Set `is_admin` from the file, as before. Then, if the account is
     an admin, set `failed_logins = 0` and `locked_at = NULL`. If it is a student, leave
     both alone.

   Accounts that aren't in the file aren't touched. The plain password is never stored or
   printed.
   - If the file doesn't exist, the script seeds the labs, prints a warning naming the
     missing file and the sample file, and exits 0 (so containers start without it).
   - A malformed row (missing column, empty student number or password, student number
     over 32 or password over 128 characters, `is_admin` not true/false) stops the script with a non-zero exit and the row number; nothing from
     the file is committed.
   - It prints a summary: labs created, accounts created, accounts that already existed,
     and how many locked admin accounts it unlocked.
3. **Sample accounts** (rule 5.17, 5.19): `backend/seed_data/accounts.sample.csv` is
   committed (the real `accounts.csv` is git-ignored). It holds the 20 pilot students and
   one admin, with throwaway passwords for development and tests only:

   | student_number | password | is_admin |
   |---|---|---|
   | `s0000001` … `s0000020` | `student-pass` | false |
   | `admin01` | `admin-pass` | true |

No slots, bookings, closures, reset requests or reset links are seeded.

## Migrations

- `backend/alembic.ini` and `backend/alembic/` (with `env.py` reading `DATABASE_URL`,
  default `sqlite:///./lab_booking.db`, and `target_metadata = Base.metadata`).
- `0001_initial` creates the five original tables with their constraints and indexes.
  Databases already use it, so it never changes.
- `0002_login_lock_and_resets` (`down_revision = "0001_initial"`) adds
  `users.failed_logins` and `users.locked_at`, then creates `reset_requests` and
  `reset_links` with every constraint and index above. It keeps every existing row.
  - **Don't use `batch_alter_table` on `users`, in either direction.** A batch rebuild
    drops the table, and with foreign keys on that fails as soon as one booking exists. It
    still passes on an empty test database. Use plain `op.add_column`
    (`server_default="0"` for `failed_logins`) and plain `op.drop_column`, which SQLite
    supports directly.
  - The downgrade drops the two new tables, then the two columns.
- `alembic downgrade base` drops every table.
- `alembic upgrade head` on an empty database must give a schema identical to
  `Base.metadata` (no autogenerate diff).
