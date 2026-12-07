# Create the eight Brief databases and their least-privilege users on a MySQL
# instance you already run (for example a project-local server on port 3307).
#
#   powershell -ExecutionPolicy Bypass -File scripts/bootstrap-mysql.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/bootstrap-mysql.ps1 -Port 3306 -User root -Password "secret"
#
# The SQL mirrors infra/mysql/init/01-databases.sql, which Docker Compose runs
# automatically the first time the MySQL volume is created.

param(
    [string]$HostName = "127.0.0.1",
    [int]$Port = 3307,
    [string]$User = "root",
    [string]$Password = "",
    [string]$MySql = "mysql"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$sqlFile = Join-Path $root "infra\mysql\init\01-databases.sql"

if (-not (Test-Path $sqlFile)) {
    throw "Missing $sqlFile"
}

# mysql treats `-p` with an empty value as "no password prompt".
$args = @("--host=$HostName", "--port=$Port", "--user=$User", "--protocol=TCP")
if ($Password -ne "") {
    $args += "--password=$Password"
}
$args += "--execute=source $($sqlFile -replace '\\','/')"

Write-Host "Applying $sqlFile to ${HostName}:${Port} ..."
& $MySql @args
if ($LASTEXITCODE -ne 0) {
    throw "mysql exited with $LASTEXITCODE"
}

Write-Host "Databases and users are ready."
Write-Host "Point each DATABASE_URL at 127.0.0.1:$Port using the credentials in .env.example."
