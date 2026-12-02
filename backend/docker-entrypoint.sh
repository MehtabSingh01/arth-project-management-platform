#!/bin/sh
set -e
# Apply database migrations (idempotent) before serving traffic.
echo "Running database migrations..."
alembic upgrade head
exec "$@"
