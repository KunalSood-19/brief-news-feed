# Stop all services started by scripts/run-local.ps1.
$ErrorActionPreference = "Continue"

$root = Split-Path -Parent $PSScriptRoot
$pidFile = Join-Path $root ".local\pids.json"

if (-not (Test-Path $pidFile)) {
    Write-Host "No .local\pids.json found. Nothing to stop."
    exit 0
}

$pids = Get-Content $pidFile -Raw | ConvertFrom-Json
foreach ($item in $pids) {
    try {
        $process = Get-Process -Id $item.pid -ErrorAction Stop
        Stop-Process -Id $process.Id -Force
        Write-Host "Stopped $($item.name) (PID $($item.pid))."
    } catch {
        Write-Host "$($item.name) was not running."
    }
}

Remove-Item $pidFile -Force
