[CmdletBinding()]
param(
    [int]$Port = 0,
    [switch]$NoBrowser,
    [switch]$ShowBrowser,
    [switch]$SkipServiceStart,
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Stop-WithError([string]$Message) {
    Write-Host ""
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

function Test-TcpPort([string]$HostName, [int]$PortNumber, [int]$TimeoutMs = 1000) {
    $client = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $task = $client.ConnectAsync($HostName, $PortNumber)
        if ($task.Wait($TimeoutMs) -and $client.Connected) {
            return $true
        }
    }
    catch {
        return $false
    }
    finally {
        if ($null -ne $client) {
            $client.Close()
        }
    }
    return $false
}

function Start-MatchingServices([string]$Pattern, [string]$Label) {
    $services = @(
        Get-Service -ErrorAction SilentlyContinue |
            Where-Object {
                $_.Name -match $Pattern -or $_.DisplayName -match $Pattern
            }
    )

    if ($services.Count -eq 0) {
        Write-Host "No Windows service matched $Label. A TCP check will still be performed." -ForegroundColor Yellow
        return
    }

    foreach ($service in $services) {
        if ($service.Status -eq "Running") {
            Write-Host "$Label service already running: $($service.Name)"
            continue
        }

        Write-Host "Starting $Label service: $($service.Name)"
        try {
            Start-Service -Name $service.Name -ErrorAction Stop
        }
        catch {
            Write-Host "Could not start $($service.Name): $($_.Exception.Message)" -ForegroundColor Yellow
            Write-Host "Run this launcher as Administrator or start the service manually." -ForegroundColor Yellow
        }
    }
}

function Wait-ForPort([string]$HostName, [int]$PortNumber, [int]$Seconds = 20) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-TcpPort -HostName $HostName -PortNumber $PortNumber -TimeoutMs 500) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

$envPath = Join-Path $root ".env"
$templatePath = Join-Path $root ".env.native.example"

if (-not (Test-Path -LiteralPath $envPath)) {
    if (-not (Test-Path -LiteralPath $templatePath)) {
        Stop-WithError "Missing .env and .env.native.example."
    }

    Copy-Item -LiteralPath $templatePath -Destination $envPath
    Write-Host "Created a new .env from .env.native.example." -ForegroundColor Yellow
    Write-Host "Replace CHANGE_ME with the PostgreSQL password, then run this launcher again."
    Start-Process notepad.exe -ArgumentList $envPath
    exit 2
}

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $venvPython) {
    $python = $venvPython
}
else {
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($null -eq $pythonCommand) {
        Stop-WithError "Python was not found. Install Python or create .venv first."
    }
    $python = $pythonCommand.Source
}

Write-Step "Checking Python dependencies"
$dependencyCode = "import modules, flask, flask_cors, redis, playwright, sqlalchemy, psycopg2, dotenv, jwt, cryptography; print('ok')"
$dependencyOutput = & $python -c $dependencyCode 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Step "Installing missing Python dependencies"
    & $python -m pip install --disable-pip-version-check -r (Join-Path $root "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "Python dependencies could not be installed from requirements.txt."
    }
    $dependencyOutput = & $python -c $dependencyCode 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host ($dependencyOutput | Out-String) -ForegroundColor Red
        Stop-WithError "Python dependencies are still unavailable after installation."
    }
}

Write-Step "Loading native configuration"
$configCode = @'
import json
from urllib.parse import urlparse
from modules import config

db = urlparse(config.DATABASE_URL)
db_host = db.hostname or "localhost"
db_port = db.port or 5432
db_database = (db.path or "").lstrip("/")
needs_edit = "CHANGE_ME" in config.DATABASE_URL

print(json.dumps({
    "app_host": config.HOST,
    "app_port": config.PORT,
    "redis_host": config.REDIS_HOST,
    "redis_port": config.REDIS_PORT,
    "db_host": db_host,
    "db_port": db_port,
    "db_database": db_database,
    "needs_edit": needs_edit,
    "profile_dir": config.BROWSER_PROFILE_DIR,
    "storage_fallback_enabled": config.STORAGE_FALLBACK_ENABLED,
    "data_migration_on_startup": config.DATA_MIGRATION_ON_STARTUP,
    "data_retention_days": config.DATA_RETENTION_DAYS,
    "data_external_threshold_bytes": config.DATA_EXTERNAL_THRESHOLD_BYTES,
}, ensure_ascii=False))
'@

$configOutput = & $python -c $configCode 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host ($configOutput | Out-String) -ForegroundColor Red
    Stop-WithError "Could not load .env through modules/config.py."
}

$cfg = $configOutput | ConvertFrom-Json
if ($cfg.needs_edit) {
    Start-Process notepad.exe -ArgumentList $envPath
    Stop-WithError "DATABASE_URL still contains CHANGE_ME. Update .env before starting."
}

$appPort = if ($Port -gt 0) { $Port } else { [int]$cfg.app_port }
$appProbeHost = "127.0.0.1"
if ($cfg.app_host -and $cfg.app_host -ne "0.0.0.0" -and $cfg.app_host -ne "::") {
    $appProbeHost = $cfg.app_host
}
$localUrl = "http://127.0.0.1:$appPort/"

$profileDir = [string]$cfg.profile_dir
if (-not [System.IO.Path]::IsPathRooted($profileDir)) {
    $profileDir = Join-Path $root $profileDir
}
New-Item -ItemType Directory -Path $profileDir -Force | Out-Null

if (-not $SkipServiceStart) {
    Write-Step "Starting native Redis/PostgreSQL services if available"
    Start-MatchingServices -Pattern "memurai|redis" -Label "Redis"
    Start-MatchingServices -Pattern "postgres" -Label "PostgreSQL"
}

Write-Step "Checking native storage ports"
if (-not (Wait-ForPort -HostName $cfg.redis_host -PortNumber ([int]$cfg.redis_port) -Seconds 20)) {
    if ($cfg.storage_fallback_enabled) {
        Write-Host "Redis is not reachable at $($cfg.redis_host):$($cfg.redis_port); continuing with persistent SQLite fallback." -ForegroundColor Yellow
    }
    else {
        Stop-WithError "Redis is not reachable at $($cfg.redis_host):$($cfg.redis_port)."
    }
}
if (-not (Wait-ForPort -HostName $cfg.db_host -PortNumber ([int]$cfg.db_port) -Seconds 20)) {
    Stop-WithError "PostgreSQL is not reachable at $($cfg.db_host):$($cfg.db_port)."
}

Write-Step "Authenticating Redis"
$redisCode = @'
from modules import config, storage
if not storage.is_redis_available():
    raise SystemExit("Redis authentication or PING failed")
print("redis ok")
'@
$redisOutput = & $python -c $redisCode 2>&1
if ($LASTEXITCODE -ne 0) {
    if ($cfg.storage_fallback_enabled) {
        Write-Host "Redis authentication failed; continuing with persistent SQLite fallback." -ForegroundColor Yellow
    }
    else {
        Write-Host ($redisOutput | Out-String) -ForegroundColor Red
        Stop-WithError "Redis is reachable but the configured password/database is invalid."
    }
}

Write-Step "Authenticating PostgreSQL"
$databaseCode = @'
from modules import config
from sqlalchemy import create_engine, text

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
with engine.connect() as connection:
    connection.execute(text("SELECT 1"))
print("postgres ok")
'@
$databaseOutput = & $python -c $databaseCode 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host ($databaseOutput | Out-String) -ForegroundColor Red
    Stop-WithError "PostgreSQL connection failed. Check DATABASE_URL, database, user and password."
}

if (Test-TcpPort -HostName $appProbeHost -PortNumber $appPort -TimeoutMs 800) {
    $healthUrl = $localUrl.TrimEnd("/") + "/health"
    try {
        $existingHealth = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 3
    }
    catch {
        $existingHealth = $null
    }

    if ($null -ne $existingHealth -and $existingHealth.service -eq "LingXing Proxy (Multi-User)") {
        Write-Host "The proxy service is already running: $localUrl" -ForegroundColor Green
        if (-not $NoBrowser -and -not $CheckOnly) {
            Start-Process $localUrl
        }
        exit 0
    }

    Stop-WithError "Port $appPort is occupied by another process. Use -Port 7799 or stop the existing process."
}

if ($CheckOnly) {
    Write-Host ""
    Write-Host "All native preflight checks passed." -ForegroundColor Green
    Write-Host "Start URL: $localUrl"
    exit 0
}

$monitorScript = Join-Path $root "monitor_resources.ps1"
if (Test-Path -LiteralPath $monitorScript) {
    try {
        $monitorShell = (Get-Command pwsh.exe -ErrorAction SilentlyContinue).Source
        if (-not $monitorShell) {
            $monitorShell = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
        }
        if ($monitorShell) {
            Start-Process -FilePath $monitorShell `
                -ArgumentList @(
                    "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", $monitorScript
                ) `
                -WorkingDirectory $root `
                -WindowStyle Hidden | Out-Null
        }
    }
    catch {
        Write-Host "Could not start resource monitor: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

if ($cfg.data_migration_on_startup) {
    Write-Step "Applying response retention and NAS migration"
    & $python .\migration_tools\maintain_data_store.py `
        --cleanup `
        --migrate `
        --vacuum `
        --apply `
        --days ([int]$cfg.data_retention_days) `
        --threshold-bytes ([int]$cfg.data_external_threshold_bytes)
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "Response retention or NAS migration failed. Proxy was not started."
    }
}

$env:PYTHONUNBUFFERED = "1"
$env:PORT = [string]$appPort
if ($ShowBrowser) {
    $env:BROWSER_HEADLESS = "false"
    Write-Host "Browser mode: visible (diagnostic)" -ForegroundColor Yellow
}

$browserJob = $null
if (-not $NoBrowser) {
    $browserJob = Start-Job -ArgumentList $localUrl -ScriptBlock {
        param($Url)
        $healthUrl = $Url.TrimEnd("/") + "/health"
        for ($i = 0; $i -lt 40; $i++) {
            Start-Sleep -Milliseconds 500
            try {
                $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
                if ($health.success) {
                    Start-Process $Url
                    return
                }
            }
            catch {
            }
        }
    }
}

Write-Step "Starting LingXing API proxy"
Write-Host "URL: $localUrl"
Write-Host "Browser profile: $profileDir"
Write-Host "Press Ctrl+C to stop the service."

$appExitCode = 0
try {
    & $python -u proxy_service.py
    $appExitCode = $LASTEXITCODE
}
finally {
    if ($null -ne $browserJob) {
        Stop-Job -Job $browserJob -ErrorAction SilentlyContinue
        Remove-Job -Job $browserJob -Force -ErrorAction SilentlyContinue
    }
}

exit $appExitCode
