# Brief local development runner (Windows PowerShell).
# Starts all eight FastAPI services with SQLite databases, HTTP event fan-out
# and local filesystem media storage. No Docker, Redis, RabbitMQ or MinIO needed.
#
# Usage:
#   .\scripts\run-local.ps1
#   .\scripts\stop-local.ps1
#   cd frontend; npm run dev
#
# The frontend dev server proxies /api/v1 to these ports.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$dataDir = Join-Path $root ".local\data"
$logDir = Join-Path $root ".local\logs"
$mediaDir = Join-Path $root ".local\media"

if (-not (Test-Path $python)) {
    throw "Python environment not found at $python. Run: python -m venv .venv; .\.venv\Scripts\pip install -e shared/python"
}

New-Item -ItemType Directory -Force -Path $dataDir, $logDir, $mediaDir | Out-Null

$env:ENVIRONMENT = "development"
$env:LOG_LEVEL = "INFO"
$env:JWT_SECRET = "local-dev-jwt-secret-0123456789abcdef0123456789abcdef"
$env:JWT_ISSUER = "brief-auth"
$env:JWT_AUDIENCE = "brief-api"
$env:INTERNAL_TOKEN = "local-dev-internal-token-0123456789abcdef"
$env:CURSOR_SECRET = "local-dev-cursor-secret-0123456789abcdef"
$env:ACCESS_TOKEN_TTL_SECONDS = "900"
$env:CORS_ORIGINS = "http://localhost:5173,http://localhost:8080"
$env:PUBLIC_BASE_URL = "http://localhost:8080"
$env:EVENT_TRANSPORT = "http"
$env:REDIS_URL = ""
$env:RABBITMQ_URL = ""
$env:MEDIA_STORAGE = "local"
$env:MEDIA_LOCAL_DIR = $mediaDir
$env:MAX_UPLOAD_BYTES = "8388608"

$services = @(
    @{ Name = "auth-service";        Port = 8001; Db = "auth.db";        Subscribers = "http://127.0.0.1:8002/internal/events"; Extra = @{ USER_SERVICE_URL = "http://127.0.0.1:8002" } },
    @{ Name = "user-service";        Port = 8002; Db = "user.db";        Subscribers = ""; Extra = @{ SOCIAL_GRAPH_SERVICE_URL = "http://127.0.0.1:8003"; MEDIA_SERVICE_URL = "http://127.0.0.1:8007" } },
    @{ Name = "social-graph-service"; Port = 8003; Db = "social_graph.db"; Subscribers = "http://127.0.0.1:8005/internal/events"; Extra = @{ USER_SERVICE_URL = "http://127.0.0.1:8002" } },
    @{ Name = "post-service";        Port = 8004; Db = "post.db";        Subscribers = "http://127.0.0.1:8005/internal/events,http://127.0.0.1:8006/internal/events,http://127.0.0.1:8008/internal/events"; Extra = @{ SOCIAL_GRAPH_SERVICE_URL = "http://127.0.0.1:8003"; MEDIA_SERVICE_URL = "http://127.0.0.1:8007" } },
    @{ Name = "feed-service";        Port = 8005; Db = "feed.db";        Subscribers = ""; Extra = @{ SOCIAL_GRAPH_SERVICE_URL = "http://127.0.0.1:8003"; POST_SERVICE_URL = "http://127.0.0.1:8004"; USER_SERVICE_URL = "http://127.0.0.1:8002"; INTERACTION_SERVICE_URL = "http://127.0.0.1:8006"; FEED_CACHE_TTL_SECONDS = "30" } },
    @{ Name = "interaction-service"; Port = 8006; Db = "interaction.db"; Subscribers = ""; Extra = @{ POST_SERVICE_URL = "http://127.0.0.1:8004"; USER_SERVICE_URL = "http://127.0.0.1:8002" } },
    @{ Name = "media-service";       Port = 8007; Db = "media.db";       Subscribers = ""; Extra = @{ POST_SERVICE_URL = "http://127.0.0.1:8004" } },
    @{ Name = "moderation-service";  Port = 8008; Db = "moderation.db";  Subscribers = ""; Extra = @{ POST_SERVICE_URL = "http://127.0.0.1:8004"; USER_SERVICE_URL = "http://127.0.0.1:8002" } }
)

$pids = @()

foreach ($service in $services) {
    $dbPath = (Join-Path $dataDir $service.Db).Replace("\", "/")
    $env:DATABASE_URL = "sqlite:///$dbPath"
    $env:EVENT_SUBSCRIBERS = $service.Subscribers
    foreach ($key in $service.Extra.Keys) {
        Set-Item -Path "Env:$key" -Value $service.Extra[$key]
    }

    $dir = Join-Path $root "services\$($service.Name)"
    Write-Host "Migrating $($service.Name) ..."
    Push-Location $dir
    try {
        & $python -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw "Migration failed for $($service.Name)" }
    } finally {
        Pop-Location
    }

    $outLog = Join-Path $logDir "$($service.Name).out.log"
    $errLog = Join-Path $logDir "$($service.Name).err.log"
    Write-Host "Starting $($service.Name) on port $($service.Port) ..."
    $process = Start-Process -FilePath $python `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$($service.Port)", "--no-access-log") `
        -WorkingDirectory $dir `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog `
        -WindowStyle Hidden `
        -PassThru
    $pids += [pscustomobject]@{ name = $service.Name; pid = $process.Id; port = $service.Port }
}

$pids | ConvertTo-Json | Set-Content (Join-Path $root ".local\pids.json")

Write-Host ""
Write-Host "Brief services started:"
foreach ($item in $pids) {
    Write-Host ("  {0,-24} http://127.0.0.1:{1}" -f $item.name, $item.port)
}
Write-Host ""
Write-Host "Next:"
Write-Host "  cd frontend"
Write-Host "  npm run dev"
Write-Host ""
Write-Host "Logs: .local\logs\*.log"
Write-Host "Stop: .\scripts\stop-local.ps1"
