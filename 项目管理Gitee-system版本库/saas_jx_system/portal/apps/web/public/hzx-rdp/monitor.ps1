param([string]$MonitorData)

$MonitorVersion = '3.0.0'
$ErrorActionPreference = 'Continue'
$logDir = Join-Path $env:LOCALAPPDATA 'hzx-rdp'
$logFile = Join-Path $logDir 'connector.log'
if (-not (Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

function Write-MonitorLog([string]$message) {
    try {
        $line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $MonitorVersion, $message
        Add-Content -Path $logFile -Value $line -Encoding UTF8
    } catch {}
}

function Invoke-Callback([string]$callbackUrl, [string]$name) {
    if (-not $callbackUrl) { return $false }
    try {
        $headers = @{}
        if ($sessionToken) { $headers['X-Session-Token'] = $sessionToken }
        Invoke-RestMethod -Method Post -Uri $callbackUrl -Headers $headers -TimeoutSec 8 | Out-Null
        Write-MonitorLog "$name callback ok"
        return $true
    } catch {
        Write-MonitorLog "$name callback failed: $($_.Exception.Message)"
        return $false
    }
}

try {
    $json = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($MonitorData))
    $info = $json | ConvertFrom-Json
    $sessionToken = [string]$info.sessionToken
    $hostName = [string]$info.hostName
    $port = [int]$info.port
    $processId = [int]$info.processId
    $callbackBase = ([string]$info.callbackBase).TrimEnd('/')
    $heartbeatUrl = "$callbackBase/heartbeat"
    $endUrl = "$callbackBase/end"
} catch {
    Write-MonitorLog "invalid monitor data: $($_.Exception.Message)"
    exit 1
}

Write-MonitorLog "monitor start host=$hostName port=$port pid=$processId"
[void](Invoke-Callback $heartbeatUrl 'heartbeat')

$startedAt = Get-Date
$lastHeartbeat = Get-Date
$lastTcpCheck = Get-Date
$lastConnectedAt = $null
$seenConnection = $false
$process = if ($processId -gt 0) { Get-Process -Id $processId -ErrorAction SilentlyContinue } else { $null }

try {
    while ($true) {
        Start-Sleep -Seconds 2
        $now = Get-Date
        $processAlive = $false
        if ($process) {
            try { $process.Refresh(); $processAlive = -not $process.HasExited } catch {}
        }

        $tcpAlive = $false
        if (($now - $lastTcpCheck).TotalSeconds -ge 4) {
            $lastTcpCheck = $now
            try {
                $connections = @(Get-NetTCPConnection -State Established -RemotePort $port -ErrorAction SilentlyContinue |
                    Where-Object { $_.RemoteAddress -eq $hostName })
                $tcpAlive = $connections.Count -gt 0
            } catch {}
        }

        if ($tcpAlive) {
            if (-not $seenConnection) { Write-MonitorLog 'RDP TCP connection established' }
            $seenConnection = $true
            $lastConnectedAt = $now
        }

        if (($now - $lastHeartbeat).TotalSeconds -ge 30) {
            [void](Invoke-Callback $heartbeatUrl 'heartbeat')
            $lastHeartbeat = $now
        }

        if ($tcpAlive) { continue }
        if ($seenConnection) {
            $offlineSeconds = if ($lastConnectedAt) { ($now - $lastConnectedAt).TotalSeconds } else { 0 }
            if (-not $processAlive -or $offlineSeconds -ge 15) {
                Write-MonitorLog "RDP disconnected processAlive=$processAlive offlineSeconds=$offlineSeconds"
                break
            }
            continue
        }

        $elapsed = ($now - $startedAt).TotalSeconds
        if (-not $processAlive -and $elapsed -ge 30) {
            Write-MonitorLog "mstsc exited before TCP was observed elapsed=$elapsed"
            break
        }
        if ($elapsed -ge 180) {
            Write-MonitorLog 'RDP connection was not observed within 180 seconds'
            break
        }
    }
} catch {
    Write-MonitorLog "monitor error: $($_.Exception.Message)"
} finally {
    [void](Invoke-Callback $endUrl 'end')
    Write-MonitorLog 'monitor finished'
}
