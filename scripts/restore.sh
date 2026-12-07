#!/usr/bin/env bash
# Restore a backup produced by scripts/backup.sh. Destructive.
#   ./scripts/restore.sh .local/backups/20261207-120000 [--force]
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [[ $# -lt 1 ]]; then
  echo "usage: $0 <backup-dir> [--force]" >&2
  exit 1
fi
backup="$(cd "$1" && pwd)"
force="${2:-}"

[[ -f "$backup/mysql-all.sql" ]] || { echo "mysql-all.sql not found in $backup" >&2; exit 1; }
if [[ "$force" != "--force" ]]; then
  read -r -p "This replaces every Brief database. Type 'restore' to continue: " answer
  [[ "$answer" == "restore" ]] || { echo "cancelled"; exit 1; }
fi

command -v docker >/dev/null 2>&1 || { echo "docker not found" >&2; exit 1; }

echo "Copying the dump into the mysql container..."
docker compose cp "$backup/mysql-all.sql" mysql:/tmp/brief-restore.sql

echo "Restoring databases..."
docker compose exec -T mysql sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" < /tmp/brief-restore.sql'
docker compose exec -T mysql rm -f /tmp/brief-restore.sql >/dev/null

if [[ -d "$backup/media" ]]; then
  echo "Restoring the media bucket..."
  docker compose run --rm -T -v "$backup/media:/backup" --entrypoint sh minio-init -c \
    'mc alias set brief http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc mirror --overwrite /backup "brief/$S3_BUCKET"'
fi

echo "Restore complete. Start application services, verify /health, then reopen traffic."
