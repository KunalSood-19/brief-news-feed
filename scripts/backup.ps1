# Back up all eight service databases and the media bucket from a running
# Docker Compose stack.
#
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -OutDir D:\brief-backups
#
# Output layout:
#   <out>\mysql-all.sql     logical dump of every service database
#   <out>\media\...         mirror of the MinIO bucket
#   <out>\manifest.json     timestamp and contents
#
# The dump uses --single-transaction. Restoring is a whole-cluster operation;
# see scripts\restore.ps1.

param(
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "docker was not found on PATH."
}

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
if (-not $OutDir) {
    $OutDir = Join-Path $root ".local\backups\$stamp"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$mediaDir = Join-Path $OutDir "media"
New-Item -ItemType Directory -Force -Path $mediaDir | Out-Null

$databases = @(
    "brief_auth_db",
    "brief_user_db",
    "brief_social_graph_db",
    "brief_post_db",
    "brief_feed_db",
    "brief_interaction_db",
    "brief_media_db",
    "brief_moderation_db"
) -join " "

Write-Host "Dumping databases..."
& docker compose exec -T mysql sh -c "mysqldump -uroot -p`"`$MYSQL_ROOT_PASSWORD`" --single-transaction --routines --triggers --databases $databases > /tmp/brief-backup.sql"
if ($LASTEXITCODE -ne 0) {
    throw "mysqldump failed. Is the mysql service running and healthy?"
}
$dumpPath = Join-Path $OutDir "mysql-all.sql"
& docker compose cp "mysql:/tmp/brief-backup.sql" $dumpPath
if ($LASTEXITCODE -ne 0) {
    throw "Could not copy the dump out of the mysql container."
}
& docker compose exec -T mysql rm -f /tmp/brief-backup.sql | Out-Null

Write-Host "Mirroring the media bucket..."
$mirror = 'mc alias set brief http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc mirror --overwrite "brief/$S3_BUCKET" /backup'
& docker compose run --rm -T -v "${mediaDir}:/backup" --entrypoint sh minio-init -c $mirror
if ($LASTEXITCODE -ne 0) {
    throw "Media mirror failed. Is the minio service running?"
}

$manifest = [ordered]@{
    created_at = (Get-Date).ToUniversalTime().ToString("o")
    databases  = $databases.Split(" ")
    mysql_dump = "mysql-all.sql"
    media_dir  = "media"
    note       = "Restore with scripts/restore.ps1. Stop application services first."
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 (Join-Path $OutDir "manifest.json")

$sizeMb = [math]::Round(((Get-ChildItem -Recurse $OutDir | Measure-Object Length -Sum).Sum / 1MB), 1)
Write-Host ""
Write-Host "Backup complete: $OutDir ($sizeMb MB)" -ForegroundColor Green
