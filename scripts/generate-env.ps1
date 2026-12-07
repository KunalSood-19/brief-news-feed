# Generate a .env with fresh secrets and matching MySQL user passwords.
#
#   powershell -ExecutionPolicy Bypass -File scripts\generate-env.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\generate-env.ps1 -Production -Domain brief.example.com
#
# The generated file is git-ignored. For Docker, the script also writes
# infra\mysql\init\02-generated.sql (git-ignored) so the MySQL users created on
# first boot match the URLs in .env. If the MySQL volume already exists, the
# init scripts will not re-run: recreate the volume or rotate the users by hand.

param(
    [switch]$Production,
    [string]$Domain = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$templatePath = Join-Path $root ".env.example"
$envPath = Join-Path $root ".env"
$sqlPath = Join-Path $root "infra\mysql\init\02-generated.sql"

if (-not (Test-Path $templatePath)) {
    throw ".env.example was not found at $templatePath"
}
if ((Test-Path $envPath) -and -not $Force) {
    throw ".env already exists. Pass -Force to overwrite it."
}
if ($Production -and -not $Domain) {
    throw "-Domain is required with -Production (for example -Domain brief.example.com)."
}

$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
function New-Secret([int]$bytes = 48) {
    $buffer = New-Object byte[] $bytes
    $rng.GetBytes($buffer)
    return [Convert]::ToBase64String($buffer).Replace('+', '-').Replace('/', '_').TrimEnd('=')
}
function New-DbPassword {
    $alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    $buffer = New-Object byte[] 32
    $rng.GetBytes($buffer)
    return -join ($buffer | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

function Set-EnvValue {
    param([string[]]$Lines, [string]$Key, [string]$Value)
    $next = New-Object System.Collections.Generic.List[string]
    $found = $false
    foreach ($line in $Lines) {
        if ($line -match "^$([regex]::Escape($Key))=") {
            $next.Add("$Key=$Value")
            $found = $true
        } else {
            $next.Add($line)
        }
    }
    if (-not $found) { $next.Add("$Key=$Value") }
    return $next.ToArray()
}

$lines = [System.IO.File]::ReadAllLines($templatePath)

$jwt = New-Secret 64
$internal = New-Secret 48
$cursor = New-Secret 48
$rootPassword = New-Secret 32
$redisPassword = New-Secret 32
$rabbitPassword = New-Secret 32
$minioPassword = New-Secret 32
$grafanaPassword = New-Secret 32

$db = @{
    AUTH        = New-DbPassword
    USER        = New-DbPassword
    SOCIAL      = New-DbPassword
    POST        = New-DbPassword
    FEED        = New-DbPassword
    INTERACTION = New-DbPassword
    MEDIA       = New-DbPassword
    MODERATION  = New-DbPassword
}

$lines = Set-EnvValue $lines "JWT_SECRET" $jwt
$lines = Set-EnvValue $lines "INTERNAL_TOKEN" $internal
$lines = Set-EnvValue $lines "CURSOR_SECRET" $cursor
$lines = Set-EnvValue $lines "MYSQL_ROOT_PASSWORD" $rootPassword
$lines = Set-EnvValue $lines "REDIS_PASSWORD" $redisPassword
$lines = Set-EnvValue $lines "RABBITMQ_DEFAULT_PASS" $rabbitPassword
$lines = Set-EnvValue $lines "MINIO_ROOT_PASSWORD" $minioPassword
$lines = Set-EnvValue $lines "GRAFANA_ADMIN_PASSWORD" $grafanaPassword
$lines = Set-EnvValue $lines "REDIS_URL" "redis://:$redisPassword@redis:6379/0"
$lines = Set-EnvValue $lines "RABBITMQ_URL" "amqp://brief:$rabbitPassword@rabbitmq:5672/%2F"
$lines = Set-EnvValue $lines "S3_SECRET_KEY" $minioPassword

$dbSpecs = @(
    @{ Key = "AUTH_DATABASE_URL"; User = "brief_auth"; Db = "brief_auth_db"; Password = $db.AUTH },
    @{ Key = "USER_DATABASE_URL"; User = "brief_user"; Db = "brief_user_db"; Password = $db.USER },
    @{ Key = "SOCIAL_DATABASE_URL"; User = "brief_social"; Db = "brief_social_graph_db"; Password = $db.SOCIAL },
    @{ Key = "POST_DATABASE_URL"; User = "brief_post"; Db = "brief_post_db"; Password = $db.POST },
    @{ Key = "FEED_DATABASE_URL"; User = "brief_feed"; Db = "brief_feed_db"; Password = $db.FEED },
    @{ Key = "INTERACTION_DATABASE_URL"; User = "brief_interaction"; Db = "brief_interaction_db"; Password = $db.INTERACTION },
    @{ Key = "MEDIA_DATABASE_URL"; User = "brief_media"; Db = "brief_media_db"; Password = $db.MEDIA },
    @{ Key = "MODERATION_DATABASE_URL"; User = "brief_moderation"; Db = "brief_moderation_db"; Password = $db.MODERATION }
)
foreach ($spec in $dbSpecs) {
    $url = "mysql+pymysql://$($spec.User):$($spec.Password)@mysql:3306/$($spec.Db)?charset=utf8mb4"
    $lines = Set-EnvValue $lines $spec.Key $url
}

if ($Production) {
    $origin = "https://$Domain"
    $lines = Set-EnvValue $lines "ENVIRONMENT" "production"
    $lines = Set-EnvValue $lines "PUBLIC_BASE_URL" $origin
    $lines = Set-EnvValue $lines "CORS_ORIGINS" $origin
    $lines = Set-EnvValue $lines "BRIEF_DOMAIN" $Domain
    $lines = Set-EnvValue $lines "REQUIRE_EMAIL_VERIFICATION" "true"
    $lines = Set-EnvValue $lines "ALLOW_UNVERIFIED_REGISTRATION" "false"
    $lines = Set-EnvValue $lines "EMAIL_TRANSPORT" "smtp"
} else {
    $lines = Set-EnvValue $lines "ENVIRONMENT" "development"
    $lines = Set-EnvValue $lines "BRIEF_DOMAIN" "localhost"
    $lines = Set-EnvValue $lines "PUBLIC_BASE_URL" "http://localhost:8080"
    $lines = Set-EnvValue $lines "CORS_ORIGINS" "http://localhost:8080,http://localhost:5173"
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($envPath, $lines, $utf8)

$sql = New-Object System.Collections.Generic.List[string]
$sql.Add("-- Generated by scripts/generate-env.ps1. Git-ignored. Do not commit.")
$sql.Add("-- Runs after 01-databases.sql on first boot and rotates the application users.")
$sql.Add("")
foreach ($spec in $dbSpecs) {
    $sql.Add("ALTER USER '$($spec.User)'@'%' IDENTIFIED BY '$($spec.Password)';")
}
$sql.Add("")
$sql.Add("FLUSH PRIVILEGES;")
[System.IO.File]::WriteAllLines($sqlPath, $sql.ToArray(), $utf8)

$rng.Dispose()

Write-Host "Wrote $envPath" -ForegroundColor Green
Write-Host "Wrote $sqlPath (git-ignored)" -ForegroundColor Green
Write-Host ""
if ($Production) {
    Write-Host "Production values set for https://$Domain." -ForegroundColor Yellow
    Write-Host "Before starting, fill SMTP_HOST, SMTP_USERNAME and SMTP_PASSWORD in .env" -ForegroundColor Yellow
    Write-Host "and point BRIEF_DOMAIN's DNS at this host. Then use docker-compose.prod.yml." -ForegroundColor Yellow
    Write-Host "If the MySQL volume already exists, recreate it (-v) or rotate users manually." -ForegroundColor Yellow
} else {
    Write-Host "Development values generated. Start with: docker compose up --build" -ForegroundColor Yellow
    Write-Host "If the MySQL volume already exists, recreate it (-v) or rotate users manually." -ForegroundColor Yellow
}
