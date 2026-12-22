[CmdletBinding()]
param(
    [int]$IntervalSeconds = 60,
    [switch]$Once
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $root "logs"
$logPath = Join-Path $logDir "resource_monitor.jsonl"
New-Item -ItemType Directory -Path $logDir -Force | Out-Null

$script:serviceMap = @{}
$script:systemSnapshot = $null
$script:containerSnapshot = $null
$dockerExe = (Get-Command docker.exe -ErrorAction SilentlyContinue).Source

function Convert-ProcessInfo {
    param($Process, [string]$Services = "")
    $private = 0
    $workingSet = 0
    $handles = 0
    try { $private = [int64]$Process.PrivateMemorySize64 } catch {}
    try { $workingSet = [int64]$Process.WorkingSet64 } catch {}
    try { $handles = [int]$Process.Handles } catch {}
    return [ordered]@{
        pid = [int]$Process.Id
        name = [string]$Process.ProcessName
        private_mb = [math]::Round($private / 1MB, 1)
        working_set_mb = [math]::Round($workingSet / 1MB, 1)
        handles = $handles
        services = $Services
    }
}

function Get-Snapshot {
    param([int]$Cycle)
    $processes = @(Get-Process -ErrorAction SilentlyContinue)
    $python = @(
        $processes |
            Where-Object { $_.ProcessName -match '^python' } |
            Sort-Object PrivateMemorySize64 -Descending |
            Select-Object -First 20 |
            ForEach-Object { Convert-ProcessInfo -Process $_ }
    )
    $chromeAll = @(
        $processes |
            Where-Object { $_.ProcessName -match '^(chrome|chromium)$' }
    )
    $chromeTop = @(
        $chromeAll |
            Sort-Object PrivateMemorySize64 -Descending |
            Select-Object -First 20 |
            ForEach-Object { Convert-ProcessInfo -Process $_ }
    )
    $chromePrivate = ($chromeAll | Measure-Object PrivateMemorySize64 -Sum).Sum
    $chromeHandles = ($chromeAll | Measure-Object Handles -Sum).Sum

    if (($Cycle % 5) -eq 1) {
        $map = @{}
        try {
            Get-CimInstance Win32_Service -ErrorAction SilentlyContinue |
                Where-Object { $_.ProcessId -gt 0 } |
                Group-Object ProcessId |
                ForEach-Object {
                    $map[[int]$_.Name] = (($_.Group | ForEach-Object Name) -join ",")
                }
        }
        catch {}
        $script:serviceMap = $map
        try {
            $os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
            $script:systemSnapshot = [ordered]@{
                free_physical_mb = [math]::Round($os.FreePhysicalMemory / 1KB, 1)
                commit_limit_mb = [math]::Round($os.TotalVirtualMemorySize / 1KB, 1)
                commit_free_mb = [math]::Round($os.FreeVirtualMemory / 1KB, 1)
                commit_used_mb = [math]::Round(
                    ($os.TotalVirtualMemorySize - $os.FreeVirtualMemory) / 1KB, 1
                )
            }
        }
        catch {}
        if ($dockerExe -and (Test-Path -LiteralPath (Join-Path $root "docker-compose.yml"))) {
            try {
                $script:containerSnapshot = [string](
                    & $dockerExe stats --no-stream --no-trunc `
                        --format "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}|{{.PIDs}}" `
                        lingxing-proxy 2>$null
                )
                if (-not $script:containerSnapshot) {
                    $script:containerSnapshot = $null
                }
            }
            catch {
                $script:containerSnapshot = $null
            }
        }
    }

    $svchost = @(
        $processes |
            Where-Object { $_.ProcessName -eq "svchost" } |
            Sort-Object PrivateMemorySize64 -Descending |
            Select-Object -First 20 |
            ForEach-Object {
                Convert-ProcessInfo -Process $_ `
                    -Services ([string]$script:serviceMap[[int]$_.Id])
            }
    )

    return [ordered]@{
        time = (Get-Date).ToString("o")
        machine = $env:COMPUTERNAME
        python = $python
        chrome = [ordered]@{
            count = $chromeAll.Count
            private_mb = [math]::Round($chromePrivate / 1MB, 1)
            handles = [int]$chromeHandles
            top = $chromeTop
        }
        svchost = $svchost
        system = $script:systemSnapshot
        container = $script:containerSnapshot
    }
}

if (-not $Once) {
    $selfPath = $MyInvocation.MyCommand.Path
    $existing = @(
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object {
                $_.ProcessId -ne $PID -and
                $_.Name -match '^(pwsh|powershell)(\.exe)?$' -and
                $_.CommandLine -like "*monitor_resources.ps1*"
            }
    )
    if ($existing.Count -gt 0) {
        exit 0
    }
}

$cycle = 0
while ($true) {
    $cycle++
    try {
        if ((Test-Path -LiteralPath $logPath) -and ((Get-Item -LiteralPath $logPath).Length -gt 20MB)) {
            $backup = "$logPath.1"
            if (Test-Path -LiteralPath $backup) {
                [IO.File]::Delete($backup)
            }
            [IO.File]::Move($logPath, $backup)
        }
        $snapshot = Get-Snapshot -Cycle $cycle
        $json = $snapshot | ConvertTo-Json -Compress -Depth 7
        [IO.File]::AppendAllText(
            $logPath,
            $json + [Environment]::NewLine,
            [Text.UTF8Encoding]::new($false)
        )
    }
    catch {
        try {
            [IO.File]::AppendAllText(
                $logPath,
                (@{
                    time = (Get-Date).ToString("o")
                    error = $_.Exception.Message
                } | ConvertTo-Json -Compress) + [Environment]::NewLine,
                [Text.UTF8Encoding]::new($false)
            )
        }
        catch {}
    }
    if ($Once) {
        break
    }
    Start-Sleep -Seconds ([Math]::Max(15, $IntervalSeconds))
}
