#!/usr/bin/env bash
# Production start script for Render: run migrations, seed first admin, then serve.
set -e

echo "Running database migrations..."
alembic upgrade head

echo "Seeding first admin user (idempotent)..."
python -m app.seed

echo "Starting API server on 0.0.0.0:${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
