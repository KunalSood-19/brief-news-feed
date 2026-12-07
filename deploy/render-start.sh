#!/bin/sh
set -eu

export PORT="${PORT:-10000}"
export DATA_DIR="${DATA_DIR:-/tmp/brief-data}"
export MEDIA_DIR="${MEDIA_DIR:-/tmp/brief-media}"
mkdir -p "$DATA_DIR" "$MEDIA_DIR"

export ENVIRONMENT="${ENVIRONMENT:-development}"
export LOG_LEVEL="${LOG_LEVEL:-INFO}"
export JWT_ISSUER="${JWT_ISSUER:-brief-auth}"
export JWT_AUDIENCE="${JWT_AUDIENCE:-brief-api}"
export ACCESS_TOKEN_TTL_SECONDS="${ACCESS_TOKEN_TTL_SECONDS:-900}"
export REFRESH_TOKEN_TTL_DAYS="${REFRESH_TOKEN_TTL_DAYS:-30}"
export EVENT_TRANSPORT="${EVENT_TRANSPORT:-http}"
export MEDIA_STORAGE="${MEDIA_STORAGE:-local}"
export MEDIA_LOCAL_DIR="$MEDIA_DIR"
export MAX_UPLOAD_BYTES="${MAX_UPLOAD_BYTES:-8388608}"
export ALLOW_SQLITE_IN_PRODUCTION="${ALLOW_SQLITE_IN_PRODUCTION:-true}"
export ALLOW_UNVERIFIED_REGISTRATION="${ALLOW_UNVERIFIED_REGISTRATION:-true}"

export JWT_SECRET="${JWT_SECRET:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')}"
export INTERNAL_TOKEN="${INTERNAL_TOKEN:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')}"
export CURSOR_SECRET="${CURSOR_SECRET:-$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')}"

BASE_URL="http://127.0.0.1:${PORT}"
export USER_SERVICE_URL="$BASE_URL"
export SOCIAL_GRAPH_SERVICE_URL="$BASE_URL"
export POST_SERVICE_URL="$BASE_URL"
export FEED_SERVICE_URL="$BASE_URL"
export INTERACTION_SERVICE_URL="$BASE_URL"
export MEDIA_SERVICE_URL="$BASE_URL"
export MODERATION_SERVICE_URL="$BASE_URL"

migrate_service() {
  svc="$1"
  db_name="$2"
  DATABASE_URL="sqlite:///${DATA_DIR}/${db_name}"
  export DATABASE_URL
  echo "Migrating ${svc}..."
  (cd "/srv/services/${svc}" && alembic upgrade head)
}

migrate_service "auth-service" "auth.db"
migrate_service "user-service" "user.db"
migrate_service "social-graph-service" "social_graph.db"
migrate_service "post-service" "post.db"
migrate_service "feed-service" "feed.db"
migrate_service "interaction-service" "interaction.db"
migrate_service "media-service" "media.db"
migrate_service "moderation-service" "moderation.db"

echo "Starting unified Brief ASGI server on 0.0.0.0:${PORT}..."
cd /srv/deploy
exec uvicorn render_app:app \
  --host 0.0.0.0 \
  --port "$PORT" \
  --proxy-headers \
  --forwarded-allow-ips="*" \
  --no-access-log
