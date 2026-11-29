#!/bin/sh
# Start OneStats in one of two roles, selected by ONESTATS_PROCESS_ROLE (default: web):
#   web    — apply database migrations, then serve the app (API + SPA) on one origin.
#   worker — run ONLY the background worker (research + scheduler + Cricsheet). No HTTP, no migrations
#            (the web role owns migrations). Keeps heavy background work off the web instance.
# Run from the backend dir so alembic.ini's relative script_location resolves.
set -e

cd /app/services/api

ROLE="${ONESTATS_PROCESS_ROLE:-web}"

if [ "$ROLE" = "worker" ]; then
  echo "OneStats: starting background worker (no HTTP, no migrations)..."
  exec python -m onestats.worker_main
fi

# Wait briefly for the database, then migrate to head (idempotent).
echo "OneStats: applying database migrations..."
alembic upgrade head

echo "OneStats: starting server on :${PORT:-8000}"
exec uvicorn onestats.main:app --host 0.0.0.0 --port "${PORT:-8000}"
