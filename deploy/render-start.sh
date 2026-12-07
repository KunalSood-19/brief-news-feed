#!/bin/sh
set -eu

export PORT="${PORT:-10000}"
DATA_DIR="${DATA_DIR:-/tmp/brief-data}"
MEDIA_DIR="${MEDIA_DIR:-/tmp/brief-media}"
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

export USER_SERVICE_URL="http://127.0.0.1:8002"
export SOCIAL_GRAPH_SERVICE_URL="http://127.0.0.1:8003"
export POST_SERVICE_URL="http://127.0.0.1:8004"
export FEED_SERVICE_URL="http://127.0.0.1:8005"
export INTERACTION_SERVICE_URL="http://127.0.0.1:8006"
export MEDIA_SERVICE_URL="http://127.0.0.1:8007"
export MODERATION_SERVICE_URL="http://127.0.0.1:8008"

start_service() {
  svc="$1"
  port="$2"
  db_name="$3"
  subscribers="$4"

  DATABASE_URL="sqlite:///${DATA_DIR}/${db_name}"
  export DATABASE_URL
  export EVENT_SUBSCRIBERS="$subscribers"

  echo "Migrating ${svc}..."
  (cd "/srv/services/${svc}" && alembic upgrade head)

  echo "Starting ${svc} on 127.0.0.1:${port}..."
  (cd "/srv/services/${svc}" && uvicorn app.main:app --host 127.0.0.1 --port "$port" --proxy-headers --forwarded-allow-ips="*" --no-access-log) &
}

start_service "auth-service"         8001 "auth.db"         "http://127.0.0.1:8002/internal/events"
start_service "user-service"         8002 "user.db"         ""
start_service "social-graph-service" 8003 "social_graph.db" "http://127.0.0.1:8005/internal/events"
start_service "post-service"         8004 "post.db"         "http://127.0.0.1:8005/internal/events,http://127.0.0.1:8006/internal/events,http://127.0.0.1:8008/internal/events"
start_service "feed-service"         8005 "feed.db"         ""
start_service "interaction-service"  8006 "interaction.db"  ""
start_service "media-service"        8007 "media.db"        ""
start_service "moderation-service"   8008 "moderation.db"   ""

envsubst '${PORT}' < /etc/nginx/render-nginx.conf.template > /etc/nginx/nginx.conf
echo "Starting NGINX gateway on port ${PORT}..."
exec nginx -g "daemon off;"
