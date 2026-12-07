#!/bin/sh
set -eu

python -m brief_common.wait_for_db
alembic upgrade head

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${SERVICE_PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips="*" \
  --no-access-log
