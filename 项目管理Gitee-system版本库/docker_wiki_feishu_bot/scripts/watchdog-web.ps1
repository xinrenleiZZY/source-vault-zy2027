param(
    [int]$ProbeTimeoutSeconds = 8,
    [int]$RecoveryCooldownMinutes = 10,
    [switch]$DryRun,
    [switch]$SelfTest
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $ProjectRoot "log"
$LogFile = Join-Path $LogDir "jxspace-web-watchdog.log"
$StateFile = Join-Path $LogDir "jxspace-web-watchdog-state.json"
$DockerExe = (Get-Command docker.exe -ErrorAction SilentlyContinue).Source
if (-not $DockerExe) {
    $DockerCandidates = @(
        "C:\Program Files\Docker\Docker\resources\bin\docker.exe",
        "C:\ProgramData\DockerDesktop\version-bin\docker.exe"
    )
    $DockerExe = $DockerCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

if (-not $DockerExe) {
    Write-Output "docker.exe not found"
    exit 1
}

function Write-WatchdogLog {
    param([string]$Message)
    $line = "{0} {1}" -f (Get-Date).ToString("yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8
}

function Test-HostPort {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $task = $client.ConnectAsync("127.0.0.1", 7500)
        if (-not $task.Wait([Math]::Max(1, $ProbeTimeoutSeconds) * 1000)) {
            return $false
        }
        return $client.Connected
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function Test-HostHttp {
    try {
        $response = Invoke-WebRequest `
            -Uri "http://127.0.0.1:7500/dashboard" `
            -UseBasicParsing `
            -MaximumRedirection 3 `
            -TimeoutSec ([Math]::Max(1, $ProbeTimeoutSeconds))
        return ($response.StatusCode -ge 200 -and $response.StatusCode -lt 400)
    }
    catch {
        return $false
    }
}

function Test-ContainerHttp {
    $nodeScript = "fetch('http://127.0.0.1:3000/dashboard').then(r=>process.exit(r.status>=200&&r.status<500?0:1)).catch(()=>process.exit(1))"
    try {
        $output = & $DockerExe exec jxspace-web node -e $nodeScript 2>&1
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

function Get-LastRecovery {
    if (-not (Test-Path -LiteralPath $StateFile)) {
        return $null
    }
    try {
        $state = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json
        if ($state.last_recovery_at) {
            return [datetime]::Parse($state.last_recovery_at)
        }
    }
    catch {
        Write-WatchdogLog "WARN state file is invalid: $($_.Exception.Message)"
    }
    return $null
}

function Set-LastRecovery {
    $state = @{
        last_recovery_at = (Get-Date).ToString("o")
        reason = "host_port_reachable_http_failed_container_healthy"
    }
    $state | ConvertTo-Json | Set-Content -LiteralPath $StateFile -Encoding UTF8
}

if ($SelfTest) {
    $hostPortOk = Test-HostPort
    $hostHttpOk = Test-HostHttp
    $containerHttpOk = Test-ContainerHttp
    Write-WatchdogLog "SELFTEST host_port=$hostPortOk host_http=$hostHttpOk container_http=$containerHttpOk"
    if ($hostPortOk -and $hostHttpOk -and $containerHttpOk) {
        exit 0
    }
    exit 1
}

try {
    if (-not (Test-HostPort)) {
        Write-WatchdogLog "ERROR host port 7500 is not reachable; recovery skipped"
        exit 1
    }

    if (Test-HostHttp) {
        exit 0
    }

    if (-not (Test-ContainerHttp)) {
        Write-WatchdogLog "ERROR host HTTP and container HTTP both failed; recovery skipped"
        exit 1
    }

    $lastRecovery = Get-LastRecovery
    if ($lastRecovery -and ((Get-Date) - $lastRecovery).TotalMinutes -lt $RecoveryCooldownMinutes) {
        Write-WatchdogLog "WARN stale port proxy detected; recovery skipped during cooldown"
        exit 0
    }

    if ($DryRun) {
        Write-WatchdogLog "WARN stale port proxy detected; DryRun enabled, recovery not executed"
        exit 0
    }

    Write-WatchdogLog "WARN stale port proxy detected; recreating jxspace-web"
    Push-Location $ProjectRoot
    try {
        $recoveryOutput = & $DockerExe compose up -d --force-recreate --no-deps jxspace-web 2>&1
        $recoveryExitCode = $LASTEXITCODE
        foreach ($line in $recoveryOutput) {
            Write-WatchdogLog "RECOVERY $line"
        }
    }
    finally {
        Pop-Location
    }

    if ($recoveryExitCode -ne 0) {
        Write-WatchdogLog "ERROR jxspace-web recreation failed with exit code $recoveryExitCode"
        exit 1
    }

    Set-LastRecovery

    for ($attempt = 1; $attempt -le 5; $attempt++) {
        Start-Sleep -Seconds 3
        if (Test-HostPort -and (Test-HostHttp)) {
            Write-WatchdogLog "OK jxspace-web port proxy recovered on attempt $attempt"
            exit 0
        }
    }

    Write-WatchdogLog "ERROR jxspace-web was recreated but host HTTP is still unavailable"
    exit 1
}
catch {
    Write-WatchdogLog "ERROR unexpected watchdog failure: $($_.Exception.Message)"
    exit 1
}
