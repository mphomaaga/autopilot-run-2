#!/usr/bin/env bash
# Start the whole app locally, without Docker.
#
#   ./run.sh           install what is missing, then start the backend and the frontend
#   ./run.sh --reset   delete the local database first, for a clean start
#
# The app opens at http://localhost:5173, or the next free port if that one is busy: the
# script prints the address. API_PORT and WEB_PORT choose the ports. Stop it with Ctrl+C.
set -euo pipefail

DEFAULT_API_PORT=8000
DEFAULT_WEB_PORT=5173
PORT_TRIES=21   # the default port and the 20 above it

usage() {
    cat <<'USAGE'
Usage: ./run.sh [--reset]

  (no argument)  install what is missing, then start the app
  --reset        delete the local database first, so only the sample data is loaded

Needs Python 3.12 or newer, Node 20.19 or newer, and npm.
The app uses port 5173 and the backend 8000, or the next free ports if those are busy.
Set WEB_PORT and API_PORT to choose them (then a busy port is an error).
USAGE
}

RESET=0
if [ $# -gt 1 ]; then usage; exit 2; fi
if [ $# -eq 1 ]; then
    case "$1" in
        --reset) RESET=1 ;;
        -h | --help) usage; exit 0 ;;
        *) usage; exit 2 ;;
    esac
fi

die() {
    echo "ERROR: $*" >&2
    exit 1
}

# Work from the repo root, wherever the script was started from.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
RUN_DIR="$ROOT/.run"
VENV="$BACKEND/.venv"
mkdir -p "$RUN_DIR"

# ---------------------------------------------------------------- requirements

py_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; }

SYS_PY=""
for candidate in python3.12 python3.13 python3.14 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && py_ok "$candidate"; then
        SYS_PY="$(command -v "$candidate")"
        break
    fi
done

missing=()
[ -n "$SYS_PY" ] || missing+=("Python 3.12 or newer (python3.12, or a python3 that is 3.12+)")
if ! command -v node >/dev/null 2>&1; then
    missing+=("node (20.19 or newer)")
else
    node_version="$(node -v | sed 's/^v//')"
    node_major="${node_version%%.*}"
    node_minor="${node_version#*.}"
    node_minor="${node_minor%%.*}"
    if [ "$((node_major * 1000 + node_minor))" -lt 20019 ]; then
        missing+=("node 20.19 or newer (found $node_version)")
    fi
fi
command -v npm >/dev/null 2>&1 || missing+=("npm")
if [ "${#missing[@]}" -gt 0 ]; then
    {
        echo "ERROR: cannot start, this is missing:"
        for item in "${missing[@]}"; do echo "  - $item"; done
    } >&2
    exit 1
fi

# ---------------------------------------------------------------------- ports

port_in_use() {
    "$SYS_PY" - "$1" <<'PY'
import socket, sys
port = int(sys.argv[1])
for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
    try:
        with socket.socket(family) as s:
            s.settimeout(1)
            if s.connect_ex((host, port)) == 0:
                sys.exit(0)  # something answers
    except OSError:
        pass
try:
    with socket.socket(socket.AF_INET) as s:
        # Like the servers do, so connections that are just closing don't count.
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
except OSError:
    sys.exit(0)  # bound, even if it doesn't answer
sys.exit(1)
PY
}

# ------------------------------------------------------------------ settings

# Read KEY=VALUE lines from a root .env. A value already set in the environment wins.
load_env_file() {
    local line key value
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        line="${line#"${line%%[![:space:]]*}"}"
        case "$line" in "" | "#"*) continue ;; esac
        line="${line#export }"
        case "$line" in *=*) ;; *) continue ;; esac
        key="${line%%=*}"
        value="${line#*=}"
        key="${key%"${key##*[![:space:]]}"}"
        [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        value="${value#"${value%%[![:space:]]*}"}"
        if [[ "$value" == \"*\" && ${#value} -ge 2 ]]; then
            value="${value:1:${#value}-2}"
        elif [[ "$value" == \'*\' && ${#value} -ge 2 ]]; then
            value="${value:1:${#value}-2}"
        else
            value="${value%%[[:space:]]#*}"
            value="${value%"${value##*[![:space:]]}"}"
        fi
        if [ -z "${!key:-}" ]; then
            export "$key=$value"
        fi
    done <"$1"
}

if [ -f "$ROOT/.env" ]; then
    load_env_file "$ROOT/.env"
fi

if [ -z "${JWT_SECRET:-}" ]; then
    JWT_SECRET="$("$SYS_PY" -c 'import secrets; print(secrets.token_hex(32))')"
    echo "No JWT_SECRET set: using a random one for this run (people will have to log in again next time)."
fi
export JWT_SECRET
export DATABASE_URL="${DATABASE_URL:-sqlite:///./lab_booking.db}"

# ---------------------------------------------------------------- choose ports

# choose_port NAME DEFAULT LABEL: use NAME from the environment (stop if that port is busy),
# or else the default port, or the next free one above it. Sets the variable NAME.
choose_port() {
    local name="$1" default="$2" label="$3" want port i
    want="${!name:-}"
    if [ -n "$want" ]; then
        if ! [[ "$want" =~ ^[0-9]+$ ]] || [ "$want" -lt 1 ] || [ "$want" -gt 65535 ]; then
            die "$name must be a port number, got '$want'."
        fi
        if port_in_use "$want"; then
            die "port $want ($name) is already in use, so nothing was started. Stop whatever is using it, or pick another port."
        fi
        return
    fi
    for ((i = 0; i < PORT_TRIES; i++)); do
        port=$((default + i))
        [ "$port" -le 65535 ] || break
        # The backend is not running yet, so keep the app off the port it is about to use.
        if [ "$name" = WEB_PORT ] && [ "$port" = "$API_PORT" ]; then continue; fi
        if ! port_in_use "$port"; then
            if [ "$i" -gt 0 ]; then
                PORT_NOTES+="Port $default is busy: using port $port for the $label instead."$'\n'
            fi
            printf -v "$name" '%s' "$port"
            return
        fi
    done
    die "no free port from $default to $((default + PORT_TRIES - 1)) for the $label. Stop whatever is using them and run this again."
}

API_PORT="${API_PORT:-}"
WEB_PORT="${WEB_PORT:-}"
if [ -n "$API_PORT" ] && [ "$API_PORT" = "$WEB_PORT" ]; then
    die "API_PORT and WEB_PORT are both $API_PORT: they must differ."
fi
PORT_NOTES="" # said once both ports are chosen, so a later failure doesn't follow a "using" message
choose_port API_PORT "$DEFAULT_API_PORT" backend
choose_port WEB_PORT "$DEFAULT_WEB_PORT" app
printf %s "$PORT_NOTES"
export API_PORT # the frontend's /api proxy (vite.config.ts) reads it
URL="http://localhost:$WEB_PORT"

# --------------------------------------------------------------------- reset

if [ "$RESET" -eq 1 ]; then
    case "$DATABASE_URL" in
        sqlite:///:memory: | sqlite://) die "--reset: DATABASE_URL is an in-memory database, so there is nothing to delete." ;;
        sqlite:///*)
            db_path="${DATABASE_URL#sqlite:///}"
            db_path="${db_path%%\?*}"
            case "$db_path" in /*) ;; *) db_path="$BACKEND/${db_path#./}" ;; esac
            if [ -e "$db_path" ]; then
                rm -f "$db_path" "$db_path-journal" "$db_path-wal" "$db_path-shm"
                echo "Reset: deleted the local database ($db_path)."
            else
                echo "Reset: there was no local database to delete ($db_path)."
            fi
            ;;
        *) die "--reset only knows how to delete a SQLite database, and DATABASE_URL is not one." ;;
    esac
fi

# ------------------------------------------------------------------- install

# Run a command quietly, and show the end of its output if it fails.
quiet() {
    local log="$1"
    shift
    if ! "$@" >"$log" 2>&1; then
        tail -n 25 "$log" >&2
        die "this command failed: $* (full output: $log)"
    fi
}

echo "Backend: checking Python packages..."
if [ -x "$VENV/bin/python" ] && ! py_ok "$VENV/bin/python"; then
    echo "Backend: the virtual environment is not usable, making a new one."
    rm -rf "$VENV"
fi
if [ ! -x "$VENV/bin/python" ]; then
    rm -rf "$VENV"
    quiet "$RUN_DIR/venv.log" "$SYS_PY" -m venv "$VENV"
fi
PY="$VENV/bin/python"
PYPROJECT_STAMP="$VENV/.pyproject.installed"
if [ -f "$PYPROJECT_STAMP" ] && cmp -s "$BACKEND/pyproject.toml" "$PYPROJECT_STAMP"; then
    echo "Backend: packages are up to date."
else
    echo "Backend: installing packages (the first time takes a minute)..."
    rm -f "$PYPROJECT_STAMP"
    quiet "$RUN_DIR/pip.log" "$PY" -m pip install --disable-pip-version-check -e "$BACKEND"
    cp "$BACKEND/pyproject.toml" "$PYPROJECT_STAMP"
fi

echo "Frontend: checking Node packages..."
LOCK_STAMP="$FRONTEND/node_modules/.package-lock.run-sh"
if [ -d "$FRONTEND/node_modules" ] && [ -f "$LOCK_STAMP" ] && cmp -s "$FRONTEND/package-lock.json" "$LOCK_STAMP"; then
    echo "Frontend: packages are up to date."
else
    echo "Frontend: installing packages (npm ci)..."
    rm -f "$LOCK_STAMP"
    quiet "$RUN_DIR/npm-ci.log" npm --prefix "$FRONTEND" ci --no-audit --no-fund
    cp "$FRONTEND/package-lock.json" "$LOCK_STAMP"
fi
echo "Frontend: building..."
quiet "$RUN_DIR/build.log" npm --prefix "$FRONTEND" run build

# ------------------------------------------------------------------ database

echo "Database: migrating..."
if [ -f "$BACKEND/seed_data/accounts.csv" ]; then
    ACCOUNTS="seed_data/accounts.csv"
    SAMPLE=0
else
    ACCOUNTS="seed_data/accounts.sample.csv"
    SAMPLE=1
fi
(
    cd "$BACKEND"
    quiet "$RUN_DIR/migrate.log" "$VENV/bin/alembic" upgrade head
    echo "Database: importing accounts from backend/$ACCOUNTS..."
    "$PY" -m app.seed --accounts "$ACCOUNTS" || exit 1
) || die "the database step failed (see above)."

# ------------------------------------------------------------------- servers

API_PID=""
WEB_PID=""

stop_server() {
    local pid="$1"
    [ -n "$pid" ] || return 0
    # Each server runs in its own process group (job control is on), so stop the group.
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq 1 20); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.25
    done
    if kill -0 "$pid" 2>/dev/null; then
        kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
    fi
    wait "$pid" 2>/dev/null || true
}

cleanup() {
    trap - EXIT INT TERM HUP
    stop_server "$WEB_PID"
    stop_server "$API_PID"
    WEB_PID=""
    API_PID=""
}
trap cleanup EXIT
trap 'echo; echo "Stopping..."; exit 130' INT
trap 'echo; echo "Stopping..."; exit 143' TERM HUP

fail_with_log() {
    # $1 = what happened, $2 = log file to show
    echo >&2
    echo "ERROR: $1" >&2
    if [ -f "$2" ]; then
        echo "Last lines of $2:" >&2
        tail -n 20 "$2" >&2
    fi
    exit 1
}

check_alive() {
    if ! kill -0 "$API_PID" 2>/dev/null; then
        fail_with_log "the backend stopped." "$RUN_DIR/api.log"
    fi
    if ! kill -0 "$WEB_PID" 2>/dev/null; then
        fail_with_log "the frontend server stopped." "$RUN_DIR/web.log"
    fi
}

: >"$RUN_DIR/api.log"
: >"$RUN_DIR/web.log"

set -m
(
    cd "$BACKEND"
    exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" --workers 1
) >"$RUN_DIR/api.log" 2>&1 &
API_PID=$!
(
    cd "$FRONTEND"
    exec "$FRONTEND/node_modules/.bin/vite" preview --port "$WEB_PORT" --strictPort
) >"$RUN_DIR/web.log" 2>&1 &
WEB_PID=$!
set +m

echo "Starting the servers..."
healthy() {
    "$PY" - "$URL/api/health" <<'PY' >/dev/null 2>&1
import sys, urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=2) as r:
        sys.exit(0 if r.status == 200 else 1)
except Exception:
    sys.exit(1)
PY
}

deadline=$((SECONDS + 60))
until healthy; do
    check_alive
    if [ "$SECONDS" -ge "$deadline" ]; then
        fail_with_log "the app did not answer at $URL/api/health within 60 seconds." "$RUN_DIR/api.log"
    fi
    sleep 1
done

check_alive  # the answer must come from our own servers

# --------------------------------------------------------------------- ready

echo
echo "=============================================================="
echo " The app is running: $URL"
echo " Stop it with Ctrl+C."
echo "=============================================================="
if [ "$SAMPLE" -eq 1 ]; then
    echo
    echo "Sample logins:"
    echo "  students: s0000001 ... s0000020   password: student-pass"
    echo "  admin:    admin01                 password: admin-pass"
fi
echo
echo "Logs: .run/api.log (backend) and .run/web.log (frontend)"
echo
echo "A locked admin account? Run ./run.sh again: it unlocks the admin."
echo
echo "To open it on a phone, in another terminal (needs cloudflared installed):"
echo "  cloudflared tunnel --url http://localhost:$WEB_PORT --http-host-header localhost"
echo

while true; do
    check_alive
    sleep 1
done
