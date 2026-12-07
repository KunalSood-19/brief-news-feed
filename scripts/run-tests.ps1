# Run every Brief verification suite.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1 -Stack
#
# Default: all eight backend pytest suites, frontend Vitest, and the production
# build. -Stack additionally runs the Playwright journey and the full-stack HTTP
# smoke test, which require scripts\run-local.ps1 to be running (and the frontend
# dev server for Playwright, which Playwright starts itself).

param(
    [switch]$Stack
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$failures = @()

if (-not (Test-Path $python)) {
    throw "Python environment not found. Create it first: python -m venv .venv"
}

$services = @(
    "auth-service",
    "user-service",
    "social-graph-service",
    "post-service",
    "feed-service",
    "interaction-service",
    "media-service",
    "moderation-service"
)

Write-Host "== Backend tests =="
foreach ($service in $services) {
    Write-Host ""
    Write-Host "--- $service ---"
    Push-Location (Join-Path $root "services\$service")
    try {
        & $python -m pytest -q
        if ($LASTEXITCODE -ne 0) { $failures += $service }
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "== Frontend unit tests =="
Push-Location (Join-Path $root "frontend")
try {
    & npm run test
    if ($LASTEXITCODE -ne 0) { $failures += "frontend unit" }
    Write-Host ""
    Write-Host "== Frontend type-check and build =="
    & npm run build
    if ($LASTEXITCODE -ne 0) { $failures += "frontend build" }

    if ($Stack) {
        Write-Host ""
        Write-Host "== Playwright end-to-end =="
        & npm run e2e
        if ($LASTEXITCODE -ne 0) { $failures += "playwright" }
    }
} finally {
    Pop-Location
}

if ($Stack) {
    Write-Host ""
    Write-Host "== Full-stack HTTP smoke test =="
    Push-Location $root
    try {
        & $python scripts\smoke_test.py
        if ($LASTEXITCODE -ne 0) { $failures += "smoke test" }
    } finally {
        Pop-Location
    }
}

Write-Host ""
if ($failures.Count -gt 0) {
    Write-Host "FAILED: $($failures -join ', ')" -ForegroundColor Red
    exit 1
}

Write-Host "All selected test suites passed." -ForegroundColor Green
