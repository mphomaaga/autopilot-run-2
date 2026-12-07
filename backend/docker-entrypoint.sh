#!/bin/sh
set -e

# These two steps are skipped until the db issue adds alembic.ini and app/seed.py.
if [ -f alembic.ini ]; then
    alembic upgrade head
fi
if [ -f app/seed.py ]; then
    python -m app.seed
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
