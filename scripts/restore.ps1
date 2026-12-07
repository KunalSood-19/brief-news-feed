# Restore a backup produced by scripts\backup.ps1 into a running Docker Compose
# stack. This is destructive: every Brief database is replaced.
#
#   powershell -ExecutionPolicy Bypass -File scripts\restore.ps1 -BackupDir .local\backups\20261207-120000
#
# Stop the application services first so they do not write during the restore.
# MySQL and MinIO must stay up:
#   docker compose stop auth-service user-service social-graph-service post-service `
#     feed-service interaction-service media-service moderation-service gateway

param(
    [Parameter(Mandatory = $true)]
    [string]$BackupDir,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$BackupDir = (Resolve-Path $BackupDir).Path
$dumpPath = Join-Path $BackupDir "mysql-all.sql"
$mediaDir = Join-Path $BackupDir "media"

if (-not (Test-Path $dumpPath)) {
    throw "mysql-all.sql was not found in $BackupDir"
}
if (-not $Force) {
    $answer = Read-Host "This replaces every Brief database. Type 'restore' to continue"
    if ($answer -ne "restore") {
        throw "Restore cancelled."
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "docker was not found on PATH."
}

Write-Host "Copying the dump into the mysql container..."
& docker compose cp $dumpPath "mysql:/tmp/brief-restore.sql"
if ($LASTEXITCODE -ne 0) {
    throw "Could not copy the dump into the mysql container."
}

Write-Host "Restoring databases..."
& docker compose exec -T mysql sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" < /tmp/brief-restore.sql'
if ($LASTEXITCODE -ne 0) {
    throw "mysql restore failed."
}
& docker compose exec -T mysql rm -f /tmp/brief-restore.sql | Out-Null

if (Test-Path $mediaDir) {
    Write-Host "Restoring the media bucket..."
    if (-not (Test-Path (Join-Path $mediaDir "media"))) {
        # mc mirrors the bucket contents directly into the mount root.
    }
    $restore = 'mc alias set brief http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc mirror --overwrite /backup "brief/$S3_BUCKET"'
    & docker compose run --rm -T -v "${mediaDir}:/backup" --entrypoint sh minio-init -c $restore
    if ($LASTEXITCODE -ne 0) {
        throw "Media restore failed."
    }
}

Write-Host ""
Write-Host "Restore complete. Start the application services again:" -ForegroundColor Green
Write-Host "  docker compose up -d"
Write-Host "Then verify /health and the feed before reopening traffic." -ForegroundColor Yellow
