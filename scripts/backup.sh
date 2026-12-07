#!/usr/bin/env bash
# Back up all eight databases and the media bucket from a running Compose stack.
#   ./scripts/backup.sh [output-dir]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

command -v docker >/dev/null 2>&1 || { echo "docker not found" >&2; exit 1; }

stamp="$(date -u +%Y%m%d-%H%M%S)"
out="${1:-$root/.local/backups/$stamp}"
mkdir -p "$out/media"

databases="brief_auth_db brief_user_db brief_social_graph_db brief_post_db brief_feed_db brief_interaction_db brief_media_db brief_moderation_db"

echo "Dumping databases..."
docker compose exec -T mysql sh -c \
  "mysqldump -uroot -p\"\$MYSQL_ROOT_PASSWORD\" --single-transaction --routines --triggers --databases $databases > /tmp/brief-backup.sql"
docker compose cp mysql:/tmp/brief-backup.sql "$out/mysql-all.sql"
docker compose exec -T mysql rm -f /tmp/brief-backup.sql >/dev/null

echo "Mirroring the media bucket..."
docker compose run --rm -T -v "$out/media:/backup" --entrypoint sh minio-init -c \
  'mc alias set brief http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc mirror --overwrite "brief/$S3_BUCKET" /backup'

cat > "$out/manifest.json" <<EOF
{
  "created_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "databases": ["brief_auth_db", "brief_user_db", "brief_social_graph_db", "brief_post_db", "brief_feed_db", "brief_interaction_db", "brief_media_db", "brief_moderation_db"],
  "mysql_dump": "mysql-all.sql",
  "media_dir": "media",
  "note": "Restore with scripts/restore.sh. Stop application services first."
}
EOF

du -sh "$out" 2>/dev/null || true
echo "Backup complete: $out"
