# Architecture

Lab booking pilot. Spec: `docs/spec.md` (spec v5 of plan issue #1). API contract:
`docs/api.yaml`. Tables: `docs/data-model.md`. This file says where code lives, who owns
it, how to run it, and the conventions every builder follows. Builders never edit `docs/`;
if the design is wrong or silent, comment on your issue and stop.

## Stack

| Part | Choice | Source |
|---|---|---|
| Backend | Python 3.12, FastAPI, uvicorn | spec 8 |
| Database | SQLite, SQLAlchemy 2.x, Alembic | spec 8 |
| Auth | Student number + password, Argon2 hashes (argon2-cffi), HS256 JWT (PyJWT) | spec 8 |
| Frontend | React 19 + Vite + TypeScript, react-router-dom | spec 8 |
| Tests | pytest + FastAPI TestClient (httpx) for the backend; Playwright e2e comes later (QA) | spec 8 |
| Packaging | Docker + docker compose; CI builds both images | spec 8 |
| CI | GitHub Actions on every PR and on push to `main` | spec 8 |

Packages are fixed by the scaffold issue (see "Dependencies"). A builder who needs a new
package comments on their issue and stops; only infra edits `backend/pyproject.toml` and
`frontend/package.json`.

## Rule index

"Rule 5.N" in issues, docs and code comments is a number from this table. The numbers never
change, so comments written for spec v3 stay right. Spec v5 added a bullet in the middle of
section 5, so from 5.18 the number is no longer always the bullet's position; "v5 bullet"
gives the position where the two differ.

| Rule | Short name |
|---|---|
| 5.1 | Open 08:00-18:00, Monday-Friday |
| 5.2 | 1-hour slots, 10 per lab per day |
| 5.3 | Lab A, B, C with 30 seats each |
| 5.4 | Seats are counted, not assigned |
| 5.5 | At most 2 bookings per student per day |
| 5.6 | What counts toward the 2 |
| 5.7 | At most one booking per student per time slot across labs |
| 5.8 | Booking window: today + 6 days, Africa/Johannesburg |
| 5.9 | No booking in the past; start time must be in the future |
| 5.10 | Cancel only before the booking starts |
| 5.11 | Double booking (full slot) returns 409 |
| 5.12 | Closing a lab for a date cancels its bookings |
| 5.13 | Closure dates: today or later; already closed returns 409 |
| 5.14 | Closing today also cancels started bookings |
| 5.15 | Admin-cancelled bookings shown as "Cancelled by admin"; no notifications |
| 5.16 | Admins can't book or cancel (403) |
| 5.17 | Accounts only from the seed script's CSV |
| 5.18 | Inactive labs not listed and not bookable (v5 bullet 19) |
| 5.19 | Pilot size: 20 students (v5 bullet 20) |
| 5.20 | Store UTC, display Africa/Johannesburg (v5 bullet 21) |
| 5.21 | Re-running the account import: never changes a password, unlocks admins only (v5 bullet 18) |
| 5.22 | 3 wrong passwords in a row lock the account; a correct login before that resets the count |
| 5.23 | No automatic unlock |
| 5.24 | Locked: the login page shows "Request a reset link"; the request appears on the admin screen |
| 5.25 | The admin creates the link and sends it outside the app |
| 5.26 | A reset link works once and expires after 24 hours |
| 5.27 | Admins have the same limit, but are unlocked by the import, not by a link |
| 5.28 | Accepted risk: anyone who knows a student number can lock that student out |
| 5.29 | Locked accounts are refused even with the right password; unknown numbers get the normal 401 and never lock |
| 5.30 | Reset requests: locked students only, student number only, one open per student, open or done |
| 5.31 | Locked admins get only the fixed message; no request is created |
| 5.32 | Links come from an open request only, are shown in full once, and replace earlier unused links |
| 5.33 | Setting a new password: typed twice, at least 8 characters, unlocks, uses up the link, goes to login |
| 5.34 | A lock or a reset doesn't end logins that already exist |

## Folder layout

```
.
├── .env.example                 infra   every env var, with dev values
├── .gitignore                   infra
├── docker-compose.yml           infra
├── .github/workflows/ci.yml     infra
├── docs/                        architect (read-only for builders)
├── backend/
│   ├── pyproject.toml           infra   deps, dev extras, pytest config
│   ├── Dockerfile               infra
│   ├── .dockerignore            infra
│   ├── docker-entrypoint.sh     infra   migrate, seed, start uvicorn
│   ├── alembic.ini              db
│   ├── alembic/                 db      env.py, versions/0001_initial.py, 0002_login_lock_and_resets.py
│   ├── seed_data/
│   │   └── accounts.sample.csv  db      (accounts.csv is git-ignored)
│   ├── app/
│   │   ├── __init__.py          backend
│   │   ├── main.py              backend FastAPI app, error handlers, routers
│   │   ├── config.py            backend env settings
│   │   ├── db.py                db      Base, engine, SessionLocal, SQLite pragmas
│   │   ├── passwords.py         db      hash_password / verify_password (Argon2)
│   │   ├── seed.py              db
│   │   ├── models/              db      user.py, lab.py, slot.py, booking.py, closure.py, reset_request.py, reset_link.py
│   │   ├── api/                 backend
│   │   │   ├── deps.py          get_db, get_now, get_current_user, require_student, require_admin
│   │   │   ├── errors.py        AppError + exception handlers
│   │   │   ├── schemas.py       Pydantic models for every schema in api.yaml
│   │   │   ├── auth.py          /auth/login, /auth/reset-requests, /auth/reset-links/check, /auth/reset-password
│   │   │   ├── labs.py          /labs, /labs/{lab_id}/slots
│   │   │   ├── bookings.py      /bookings, /bookings/{booking_id}, /me/bookings
│   │   │   └── admin.py         /admin/bookings, /admin/labs/{lab_id}/closures, /admin/reset-requests...
│   │   └── services/            backend
│   │       ├── timeutils.py     window, opening hours, UTC <-> Johannesburg
│   │       ├── common.py        shared queries and the write lock
│   │       ├── auth.py          authenticate, wrong-password limit, create/decode JWT
│   │       ├── resets.py        reset requests, reset links, set new password
│   │       ├── slots.py         slot get-or-create and free seats
│   │       ├── bookings.py      create, cancel, list mine
│   │       └── admin.py         admin booking list, close lab
│   └── tests/                   backend (tests/db/ is db's)
│       ├── conftest.py          shared fixtures (owned by the backend foundation issue)
│       ├── test_health.py
│       ├── test_timeutils.py, test_auth.py, test_labs.py, test_bookings.py, test_admin.py, test_resets.py
│       └── db/                  db      test_migrations_and_seed.py
└── frontend/
    ├── package.json, package-lock.json      infra
    ├── tsconfig*.json, vite.config.ts       infra
    ├── Dockerfile, nginx.conf, .dockerignore infra
    ├── index.html                frontend
    └── src/                      frontend
        ├── main.tsx, App.tsx, index.css, vite-env.d.ts
        ├── api/        types.ts, client.ts, errors.ts, mock.ts, http.ts, index.ts
        ├── auth/       AuthContext.tsx, RequireRole.tsx
        ├── lib/        time.ts
        ├── components/ Layout.tsx, student/, admin/
        └── pages/      LoginPage.tsx, SlotsPage.tsx, MyBookingsPage.tsx, AdminBookingsPage.tsx,
                        ResetRequestsPage.tsx, SetPasswordPage.tsx
```

## Ownership

| Path | Owner |
|---|---|
| `backend/app/models/`, `backend/app/db.py`, `backend/app/passwords.py`, `backend/app/seed.py`, `backend/alembic/`, `backend/alembic.ini`, `backend/seed_data/`, `backend/tests/db/` | db |
| `backend/app/__init__.py`, `backend/app/main.py`, `backend/app/config.py`, `backend/app/api/`, `backend/app/services/`, `backend/tests/` (except `tests/db/`) | backend |
| `frontend/index.html`, `frontend/src/`, `frontend/public/` | frontend |
| `Dockerfile`s, `.dockerignore`s, `backend/docker-entrypoint.sh`, `docker-compose.yml`, `.github/workflows/`, `.env.example`, `.gitignore`, `backend/pyproject.toml`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig*.json`, `frontend/vite.config.ts`, `frontend/nginx.conf` | infra |
| `e2e/` | qa (later) |
| `docs/` | architect |

**Bootstrap exception.** The infra scaffold issue runs first and alone (every other
issue is blocked by it). It creates the first, minimal version of a few files other
agents own, so CI has something to test and build: `backend/app/__init__.py`,
`backend/app/main.py` (only `GET /health`), `backend/tests/test_health.py`,
`frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/App.tsx`,
`frontend/src/vite-env.d.ts`. After it merges, those files belong to the owners above.

Each build issue's **Files** section is the final word on what it may touch.
`backend/tests/conftest.py` belongs to the backend foundation issue; later issues
define extra fixtures in their own test files, unless their **Files** section lists it.

## Backend

### Layers

- `api/*.py` routers: parse input with `api/schemas.py`, call one service function,
  return a schema. Role checks come from `api/deps.py`. No queries in routers.
- `services/*.py`: business rules and queries. Functions take `db: Session` and
  `now: datetime` (timezone-aware UTC) as arguments, never call `datetime.now()`
  themselves, and raise `AppError` for every rule failure.
- `models/`: SQLAlchemy 2.x typed models (`Mapped[...]`), as in `docs/data-model.md`.
- `main.py`: creates the app, registers the error handlers from `api/errors.py`, and
  includes the routers from `api/auth.py`, `api/labs.py`, `api/bookings.py` and
  `api/admin.py`. The backend foundation issue creates the last three with an empty
  `router`, so later issues never touch `main.py`. Routers have no prefix beyond what
  `api.yaml` shows (e.g. `/labs`, `/me/bookings`). There is no `/api` prefix and no CORS:
  the browser only talks to the frontend's own origin, which forwards `/api`.
- `config.py`: reads env vars once (see "Environment variables"). If `JWT_SECRET` is
  missing or empty, importing the app raises a clear error.

### Time handling (rules 5.1, 5.2, 5.8, 5.20)

All in `services/timeutils.py`, with `TZ = ZoneInfo("Africa/Johannesburg")` (the `tzdata`
package is a dependency so this works in slim images):
- `local_today(now) -> date`
- `window_dates(now) -> list[date]`: 7 dates, `local_today(now)` to `+6 days`.
- `in_window(d, now) -> bool`
- `slot_starts(d) -> list[datetime]`: UTC starts of the 10 slots (08:00-17:00 local) on a
  weekday, `[]` on Saturday and Sunday.
- `local_day_bounds(d) -> (start_utc, end_utc)`: the UTC range of a local date, for
  "slots on date d" queries.
- `to_utc_naive(dt)` / `from_db(dt)`: convert between aware UTC and the naive UTC stored
  in SQLite.

API datetimes are serialised by a shared annotated type in `api/schemas.py` as
`YYYY-MM-DDTHH:MM:SSZ`.

### Shared helpers (`services/common.py`)

- `get_active_lab(db, lab_id) -> Lab`, raising 404 `LAB_NOT_FOUND` if missing or inactive.
- `is_lab_closed(db, lab_id, d) -> bool`.
- `active_booking_count(db, slot_id) -> int` (bookings with `cancelled_at IS NULL`).
- `booking_status(booking) -> "active" | "cancelled_by_student" | "cancelled_by_admin"`.
- `write_lock`: a module-level `threading.Lock`.

### Concurrency

The app runs as **one uvicorn process with one worker** (the pilot has 20 students,
rule 5.19). `POST /bookings`, `DELETE /bookings/{id}` and
`POST /admin/labs/{lab_id}/closures` hold `common.write_lock` around their checks, their
writes and the commit, so two requests can't both take the last seat or both pass the
2-per-day check. The partial unique index on `bookings` and the unique index on
`closures` back this up; an `IntegrityError` on them maps to 409 `TIME_CONFLICT` and
409 `ALREADY_CLOSED` respectively. Slot get-or-create also relies on
`uq_slots_lab_start` (insert, and on `IntegrityError` roll back and re-read).

Login and the three reset endpoints that write (`POST /auth/reset-requests`,
`POST /auth/reset-password` and `POST /admin/reset-requests/{request_id}/link`) hold the same
lock around their checks, writes and commit. Argon2 is slow, so hash and verify passwords
**outside** the lock, then re-read the rows inside it (`db.refresh`) before deciding. That
way parallel guesses can't get past the limit, and a link can't be used twice.

### Auth

- `POST /auth/login` looks the user up by stripped `student_number` and checks the
  password with `passwords.verify_password`. Failure: 401 `INVALID_CREDENTIALS`, or a 403
  if the account is locked. `docs/api.yaml` gives the order of the checks.
- Wrong-password limit: `MAX_FAILED_LOGINS = 3` in `services/auth.py`. The third wrong
  password locks the account and already gets the locked response. Commit the new count
  **before** raising the error, or it is lost when the session closes.
- `deps.get_current_user` never looks at `locked_at` (rule 5.34).
- Token: HS256, claims `sub` (user id as string), `is_admin`, `exp`
  (`get_now()` + `JWT_EXPIRES_MINUTES`). PyJWT checks `exp` against the real clock, so a
  test gets an expired token by logging in with `set_now` in the past. Access decisions use
  `is_admin` from the database, not the claim.
- `deps.get_current_user` uses `HTTPBearer(auto_error=False)`; any missing or bad token
  gives 401 `NOT_AUTHENTICATED` (never FastAPI's default 403). It reloads the user from
  the database.
- `deps.require_student`: 403 `STUDENT_ONLY` for admins. `deps.require_admin`: 403
  `ADMIN_ONLY` for students.
- `deps.get_now`: returns `datetime.now(timezone.utc)`. Tests override it.

### Password resets (`services/resets.py`)

1. A locked student presses "Request a reset link": `POST /auth/reset-requests`.
2. An admin presses "Create link" on the Reset requests page. The backend makes a token with
   `secrets.token_urlsafe(32)`, stores only its SHA-256 hash, and returns the token once.
3. The admin copies the full link and sends it to the student outside the app (rule 5.25).
4. The student opens it and sets a new password, which unlocks the account.

The whole flow is for student accounts only. If the import turns a student into an admin,
their open request is no longer listed and their link stops working (section 9).

If a link is lost or expires, the student tries to log in again, gets the locked response
and requests another one. An open request stays open until an admin creates a link from it,
even if the student has got back in with an earlier link in the meantime (rule 5.30).

## Error format

Every error the contract lists has this JSON body:

```json
{"detail": "This slot is full.", "code": "SLOT_FULL"}
```

- `api/errors.py` defines `AppError(status_code: int, code: str, detail: str)` and
  registers handlers for it and for `RequestValidationError` (422, code
  `VALIDATION_ERROR`, `detail` = `"<field>: <message>"` from the first error).
- `code` is one of `ErrorCode` in `docs/api.yaml`; status codes are exactly as listed
  there. `detail` is plain English that the frontend may show as-is.
- Unknown paths and wrong methods keep FastAPI's default 404/405 body; they're not part of
  the contract.

## Frontend

- `src/api/types.ts`: TypeScript types for every schema in `api.yaml`, same field names.
- `src/api/client.ts`: the `ApiClient` interface (one method per operation in `api.yaml`:
  `login`, `listLabs`, `listSlots`, `createBooking`, `cancelBooking`,
  `listMyBookings`, `adminListBookings`, `closeLab`, `requestResetLink`, `checkResetLink`,
  `resetPassword`, `adminListResetRequests`, `createResetLink`) and `ApiError` (`status`,
  `code`, `detail`).
- `src/api/mock.ts`: an in-memory `ApiClient` that follows the contract, including the
  rules and error codes, using the browser clock. Mock accounts match the sample CSV:
  `s0000001`…`s0000020` / `student-pass`, `admin01` / `admin-pass`. Built from
  `api.yaml`, so screens can be built before the backend exists. Opening a reset link
  reloads the page, which would wipe the mock's memory, so the mock keeps its reset state
  (student passwords, wrong-password counts and locks, reset requests and links) in
  `sessionStorage` under `lab-booking.mock-resets`. A link therefore works when pasted into
  the same tab, and closing the tab starts over. The admin's count and lock stay in memory
  only: reloading the page stands in for re-running the account import. Bookings and
  closures stay in memory too, as before. If `sessionStorage` isn't available, everything
  stays in memory.
- `src/api/http.ts`: the real `ApiClient` using `fetch` on `/api/...` (same origin, so it
  works from a phone on the network too) and the bearer token. Login, `requestResetLink`,
  `checkResetLink` and `resetPassword` go out without the token.
- `src/api/index.ts`: exports `api`: the real client, unless `VITE_USE_MOCK=true`. Vite's
  dev server forwards `/api` to `http://localhost:8000` with the prefix removed
  (`vite.config.ts`).
- `src/api/errors.ts`: `messageFor(error)` gives the message to show for an `ApiError`
  (the `detail`, or a fallback per `code`).
- `src/auth/AuthContext.tsx`: the login response's token and user, kept in `sessionStorage`
  under `lab-booking.auth` and read back on reload. Closing the tab ends the session. Any
  401 `NOT_AUTHENTICATED` clears it and sends the user to `/login`. `Layout` shows the
  username and a "Log out" button at the top right of every logged-in page, on the same row
  as "Lab booking". `logout()` clears the stored session and the user straight away, without
  calling the API, and `Layout` then opens `/login` (replacing the history entry), so the
  route guards send Back, a reload or a typed address to `/login` too. Pages unmount, so the
  next person to log in in that tab sees none of the previous user's data. Logging out ends
  the login in the browser only: the API can't revoke tokens, so a copied token works until
  it expires. `/login` always shows the form, and logging in again replaces the session.
- `src/lib/time.ts`: everything shown to users is in Africa/Johannesburg via
  `Intl.DateTimeFormat(..., { timeZone: "Africa/Johannesburg" })`, 24-hour clock
  (rule 5.20). Also `todayJoburg()` and `windowDates()` (7 dates, rule 5.8).
- Routes (`src/App.tsx`):

  | Path | Who | Page |
  |---|---|---|
  | `/login` | anyone | `LoginPage` |
  | `/` | logged in | redirect: student to `/slots`, admin to `/admin` |
  | `/slots` | student | `SlotsPage` (lab and slot picker, book) |
  | `/my-bookings` | student | `MyBookingsPage` |
  | `/admin` | admin | `AdminBookingsPage` |
  | `/admin/reset-requests` | admin | `ResetRequestsPage` (open requests, create link) |
  | `/reset-password/:token` | anyone, logged in or not | `SetPasswordPage` |

  Not logged in: redirect to `/login`. Wrong role: redirect to that role's home.
  `Layout` gives admins links to Bookings (`/admin`) and Reset requests.
- Login page when locked: the button depends on the error `code`, not on the text.
  `ACCOUNT_LOCKED` shows the API's message and "Request a reset link"; pressing it sends the
  student number that was refused. Editing the student number hides the button again.
  `ADMIN_ACCOUNT_LOCKED` shows only the message.
- Reset link: the frontend builds `${window.location.origin}/reset-password/${token}`, so the
  admin must have the app open at the address students use, not at `localhost`. The link is
  kept only in component state (shown once). **Copy button:** `navigator.clipboard` doesn't
  exist on plain `http://` except on `localhost`, so the link sits in a read-only text field
  and the button falls back to selecting it and calling `document.execCommand("copy")`. If
  that fails too, the text stays selected and the page says to copy it by hand.
- Styling: plain CSS. `src/index.css` (global, owned by the shell issue) plus CSS modules
  (`*.module.css`) next to each screen's components. Phone first: every screen works at
  360 px wide without horizontal scrolling, and buttons are at least 44 px tall.

## Environment variables

All listed in `.env.example` at the repo root (copy to `.env`; never commit `.env`).

| Variable | Used by | Default | Notes |
|---|---|---|---|
| `JWT_SECRET` | backend | none: required | App won't start without it. Use at least 32 characters: `openssl rand -hex 32` |
| `JWT_EXPIRES_MINUTES` | backend | `480` | Token lifetime |
| `DATABASE_URL` | backend, alembic, seed | `sqlite:///./lab_booking.db` | Compose sets `sqlite:////data/lab_booking.db` (volume) |
| `VITE_USE_MOCK` | frontend (build time) | unset | `true` = in-memory mock API |

## Dependencies

`backend/pyproject.toml` (setuptools, package `app`, `requires-python = ">=3.12"`):
- runtime: `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `alembic`, `pyjwt`,
  `argon2-cffi`, `tzdata`
- `dev` extra: `pytest`, and the HTTP client FastAPI's `TestClient` needs (`httpx`, or
  `httpx2` if the installed Starlette asks for it)
- `[tool.setuptools.packages.find]`: `include = ["app*"]`, because `backend/` has other
  top-level folders. `backend/alembic/` has no `__init__.py`, or it would hide the package
- `[tool.pytest.ini_options]`: `testpaths = ["tests"]`, `pythonpath = ["."]`,
  `addopts = "--import-mode=importlib"`

`frontend/package.json`: `react`, `react-dom`, `react-router-dom`; dev: `typescript`,
`vite`, `@vitejs/plugin-react`, `@types/react`, `@types/react-dom`. Scripts: `dev`,
`build` (`tsc -b && vite build`), `preview`. `package-lock.json` is committed.

## How to run

### Backend, without Docker

```bash
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export JWT_SECRET=local-dev-secret-at-least-32-chars
alembic upgrade head                    # creates ./lab_booking.db
python -m app.seed --accounts seed_data/accounts.sample.csv   # labs + sample accounts
uvicorn app.main:app --reload --port 8000
```

Smoke test: `curl localhost:8000/health`, then
`curl -X POST localhost:8000/auth/login -H 'Content-Type: application/json' -d '{"student_number":"s0000001","password":"student-pass"}'`,
then `GET /labs` with `Authorization: Bearer <access_token>`.

Real accounts: put the CSV at `backend/seed_data/accounts.csv` (git-ignored) and run
`python -m app.seed` (rule 5.17). Running it again adds new accounts and never changes the
password of an existing one (rule 5.21).

### Locked admin, or forgotten admin password (rules 5.21, 5.27)

- **Locked:** run the import again (`python -m app.seed`, or
  `docker compose exec backend python -m app.seed`). The admin must be in the accounts file.
  Their password doesn't change. Restarting the backend container does the same.
- **Forgotten password:** put the new password in the accounts file, remove the account,
  then run the import. Remove it through the app's own database code, which has foreign keys
  switched on (without Docker, run `python - <<'PY'` in `backend/`):

  ```bash
  docker compose exec -T backend python - <<'PY'
  from sqlalchemy import delete
  from app.db import SessionLocal
  from app.models import User
  with SessionLocal() as s:
      gone = s.execute(delete(User).where(User.student_number == "admin01", User.is_admin))
      s.commit()
      print("removed:", gone.rowcount)
  PY
  ```

### Frontend, without Docker

```bash
cd frontend
npm ci
npm run dev           # http://localhost:5173, forwards /api to localhost:8000
VITE_USE_MOCK=true npm run dev   # no backend needed
npm run build         # type-check and production build (what CI runs)
```

### Docker

```bash
cp .env.example .env   # set JWT_SECRET
docker compose up --build
```

- `backend`: port 8000, with a healthcheck on `/health`. `docker-entrypoint.sh` runs `alembic upgrade head`, then
  `python -m app.seed` (labs, plus `seed_data/accounts.csv` if present), then
  `exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`. The first two steps
  are skipped if `alembic.ini` / `app/seed.py` don't exist yet (only true before the db
  issue merges). Volume `db-data` at `/data`; `./backend/seed_data` is mounted read-only
  at `/app/seed_data`.
- `frontend`: multi-stage build (Node 24 builds, nginx serves `dist/` with SPA fallback to
  `index.html` and forwards `/api/` to `http://backend:8000/`), port 8080. Starts once the
  backend is healthy. To try it on a phone, open `http://<computer's IP>:8080`.
- `backend/.dockerignore` excludes `seed_data/`, so real passwords never end up in an image.
- Load real accounts into a running stack:
  `docker compose exec backend python -m app.seed`.
- `docker compose build` must work without a `.env` file and without `JWT_SECRET`.

## Tests

- Backend: `cd backend && pip install -e ".[dev]" && pytest`. Every backend issue adds
  tests for each acceptance criterion it can test, including the error cases and codes.
- `backend/tests/conftest.py` (backend foundation issue) provides:
  - a temporary SQLite file database, built **once per session with `alembic upgrade head`**
    (so every run also checks the migration), with all rows deleted before each test that
    uses it (not autouse, so `tests/db/` isn't affected). `reset_links` and
    `reset_requests` go first, because they point at `users`;
  - `client`: a `TestClient` with `get_db` and `get_now` overridden;
  - `set_now(dt)`: changes the clock seen by the app. The default is **Monday
    2030-01-07 07:00 Africa/Johannesburg (05:00 UTC)**, before the first slot;
  - `make_user(student_number, password="pw", is_admin=False)`, `auth_headers(user)`,
    `student`, `other_student`, `admin` fixtures;
  - `labs`: Lab A, Lab B, Lab C with 30 seats, active;
  - sets `JWT_SECRET` for the test run before the app is imported.
- `backend/tests/db/` (db issue): migration and seed tests, self-contained (they don't
  use the conftest fixtures).
- Frontend: `cd frontend && npm ci && npm run build` (type-check + build). No unit test
  framework in the pilot.
- End-to-end (Playwright, `e2e/`) is a later QA step.

## CI (`.github/workflows/ci.yml`)

On every pull request and on push to `main`, three jobs:
1. **backend**: Python 3.12, `pip install -e ".[dev]"` in `backend/`, `pytest`.
2. **frontend**: Node 24, `npm ci` and `npm run build` in `frontend/`.
3. **docker**: `docker compose build`, then `docker compose up -d --wait` with a throwaway
   `JWT_SECRET`, then `curl -f http://localhost:8080/api/health`. Agents' machines may have
   no Docker, so this is where the images are proven to build and start.
