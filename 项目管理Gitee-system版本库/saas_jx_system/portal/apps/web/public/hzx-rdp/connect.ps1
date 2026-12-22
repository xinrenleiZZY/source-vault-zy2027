param($url)

$ConnectorVersion = '3.0.0'
$ErrorActionPreference = 'Continue'
$logDir = Join-Path $env:LOCALAPPDATA 'hzx-rdp'
$logFile = Join-Path $logDir 'connector.log'
$monitorPath = Join-Path $logDir 'monitor.ps1'
if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

function Write-ConnectorLog([string]$message) {
    try {
        $line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $ConnectorVersion, $message
        Add-Content -Path $logFile -Value $line -Encoding UTF8
    } catch {}
}

if (-not $url) {
    Write-ConnectorLog 'missing URI argument'
    Write-Host 'The hzxrdp protocol did not provide a connection URI.' -ForegroundColor Red
    Write-Host 'Run the latest deploy.bat and try again.' -ForegroundColor Yellow
    Start-Sleep -Seconds 5
    exit 1
}

$uri = [System.Uri]$url
$hostName = $uri.Host
$port = 3389
$user = $null
$pass = $null
$sid = $null
$sessionToken = $null
$callbackBase = $null

$query = $uri.Query.TrimStart('?')
if ($query) {
    foreach ($pair in $query -split '&') {
        $kv = $pair -split '=',2
        if ($kv.Count -eq 2) {
            $key = [System.Uri]::UnescapeDataString($kv[0])
            $value = [System.Uri]::UnescapeDataString($kv[1])
            if ($key -eq 'user') { $user = $value }
            if ($key -eq 'port') { [void][int]::TryParse($value, [ref]$port) }
            if ($key -eq 'sid') { $sid = $value }
            if ($key -eq 'session_token') { $sessionToken = $value }
            if ($key -eq 'callback') { $callbackBase = $value }
        }
    }
}

Write-Host "[$ConnectorVersion] Starting RDP connection..." -ForegroundColor Cyan
Write-ConnectorLog "launch host=$hostName port=$port sid=$sid"

if ($sid -and $sessionToken -and $callbackBase) {
    try {
        Write-Host "[$ConnectorVersion] Loading RDP credentials..." -ForegroundColor Cyan
        $rdpUrl = "$($callbackBase.TrimEnd('/'))/rdp"
        $rdpConfig = Invoke-RestMethod -Method Post -Uri $rdpUrl -Headers @{
            'X-Session-Token' = $sessionToken
        } -TimeoutSec 10
        $hostName = [string]$rdpConfig.ip
        $port = [int]$rdpConfig.port
        $user = [string]$rdpConfig.username
        $pass = [string]$rdpConfig.password
    } catch {
        Write-ConnectorLog "credential request failed: $($_.Exception.Message)"
        Write-Host 'Could not load RDP credentials; mstsc will show its login prompt.' -ForegroundColor Yellow
    }
}

if ($user -and $pass) {
    & cmdkey "/generic:TERMSRV/$hostName" "/user:$user" "/pass:$pass" | Out-Null
    if ($port -ne 3389) {
        & cmdkey "/generic:TERMSRV/$hostName`:$port" "/user:$user" "/pass:$pass" | Out-Null
    }
}

$remoteTarget = $hostName
if ($port -ne 3389) { $remoteTarget = "$hostName`:$port" }

Write-Host "[$ConnectorVersion] Opening mstsc /v:$remoteTarget ..." -ForegroundColor Cyan
$rdpProcess = Start-Process mstsc -ArgumentList @("/v:$remoteTarget", '/f') -PassThru
if (-not $rdpProcess) {
    Write-ConnectorLog 'mstsc start failed'
    Write-Host 'Failed to start mstsc.' -ForegroundColor Red
    Start-Sleep -Seconds 5
    exit 2
}

Write-ConnectorLog "mstsc started pid=$($rdpProcess.Id)"

if (Test-Path $monitorPath) {
    $monitorData = @{
        callbackBase = $callbackBase
        sessionToken = $sessionToken
        hostName = $hostName
        port = $port
        processId = $rdpProcess.Id
        launcherVersion = $ConnectorVersion
    } | ConvertTo-Json -Compress
    $encodedMonitorData = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($monitorData))
    $monitorArgs = '-NoLogo -NonInteractive -NoProfile -ExecutionPolicy Bypass -File "' + $monitorPath + '" -MonitorData "' + $encodedMonitorData + '"'
    Start-Process powershell.exe -WindowStyle Hidden -ArgumentList $monitorArgs | Out-Null
    Write-ConnectorLog 'hidden monitor started'
}

Start-Sleep -Seconds 1
Write-ConnectorLog 'launcher finished'
