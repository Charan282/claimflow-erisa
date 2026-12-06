#!/bin/sh

set -eu

umask 077

cd /app/backend

echo "Applying database migrations..."
python -m alembic upgrade head

echo "Initializing demonstration data..."
python -m app.cli.bootstrap_demo

echo "Starting ClaimFlow..."

exec python -m uvicorn app.main:app \
    --host 0.0.0.0 \
    --port "${PORT:-8000}" \
    --workers 1
