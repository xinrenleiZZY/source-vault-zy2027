[CmdletBinding()]
param(
    [int]$Port = 7788,
    [int]$WaitSeconds = 120
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root

function Test-ProxyHealth {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
        return [bool]$health.success
    }
    catch {
        return $false
    }
}

function Wait-ProxyHealth {
    param([int]$Seconds)
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-ProxyHealth) {
            return $true
        }
        Start-Sleep -Milliseconds 750
    }
    return $false
}

function Start-DetachedProcess {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$WorkingDirectory
    )
    $quote = {
        param($value)
        '"' + ([string]$value).Replace('"', '\"') + '"'
    }
    $quotedArgs = @($Arguments | ForEach-Object { & $quote $_ })
    $commandLine = (& $quote $FilePath) + " " + ($quotedArgs -join " ")
    $shell = New-Object -ComObject WScript.Shell
    $shell.CurrentDirectory = $WorkingDirectory
    $code = $shell.Run($commandLine, 0, $false)
    if ($code -ne 0) {
        throw "Detached process launch failed: $FilePath (code=$code)"
    }
}

function Start-ResourceMonitor {
    $script = Join-Path $root "monitor_resources.ps1"
    if (-not (Test-Path -LiteralPath $script)) {
        return $false
    }
    $running = @(
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object {
                $_.Name -match '^(pwsh|powershell)(\.exe)?$' -and
                $_.CommandLine -like "*monitor_resources.ps1*"
            }
    )
    if ($running.Count -gt 0) {
        return $true
    }
    $pwsh = (Get-Command pwsh.exe -ErrorAction SilentlyContinue).Source
    if (-not $pwsh) {
        $pwsh = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
    }
    if (-not $pwsh) {
        return $false
    }
    Start-DetachedProcess -FilePath $pwsh `
        -Arguments @(
            "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", $script
        ) `
        -WorkingDirectory $root
    return $true
}

function Start-NativeProxy {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        throw "Missing .venv Python: $python"
    }

    & $python -m py_compile `
        (Join-Path $root "proxy_service.py") `
        (Join-Path $root "modules\config.py") `
        (Join-Path $root "modules\proxy_engine.py") `
        (Join-Path $root "modules\data_store.py") `
        (Join-Path $root "modules\account_browser.py") `
        (Join-Path $root "modules\browser_auth.py")
    if ($LASTEXITCODE -ne 0) {
        throw "Python source check failed"
    }

    $processes = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue
    $proxyProcesses = @(
        $processes | Where-Object {
            $_.Name -match '^python(\.exe)?$' -and
            $_.CommandLine -match 'proxy_service\.py'
        }
    )
    foreach ($process in $proxyProcesses) {
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }

    $profileRoot = (Join-Path $root "browser_profiles").ToLowerInvariant()
    $dedicatedChrome = @(
        $processes | Where-Object {
            $_.Name -match '^(chrome|chromium)(\.exe)?$' -and
            $_.CommandLine -match '--remote-debugging-port=' -and
            $_.CommandLine.ToLowerInvariant().Contains($profileRoot)
        }
    )
    foreach ($process in $dedicatedChrome) {
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2

    $pwsh = (Get-Command pwsh.exe -ErrorAction SilentlyContinue).Source
    if (-not $pwsh) {
        $pwsh = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
    }
    $nativeStart = Join-Path $root "native_start.ps1"
    Start-DetachedProcess -FilePath $pwsh `
        -Arguments @(
            "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", $nativeStart, "-NoBrowser"
        ) `
        -WorkingDirectory $root

    if (-not (Wait-ProxyHealth -Seconds $WaitSeconds)) {
        throw "Native proxy did not become healthy within ${WaitSeconds}s"
    }

    $remaining = @(
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
            Where-Object {
                $_.Name -match '^python(\.exe)?$' -and
                $_.CommandLine -match 'proxy_service\.py'
            }
    )
    return [ordered]@{
        mode = "native"
        stopped_proxy = $proxyProcesses.Count
        stopped_chrome = $dedicatedChrome.Count
        running_proxy = $remaining.Count
    }
}

function Start-DockerProxy {
    $docker = Get-Command docker.exe -ErrorAction SilentlyContinue
    if (-not $docker) {
        throw "docker.exe was not found"
    }
    & $docker.Source compose up -d --no-deps --force-recreate proxy
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose up failed"
    }
    if (-not (Wait-ProxyHealth -Seconds $WaitSeconds)) {
        throw "Docker proxy did not become healthy within ${WaitSeconds}s"
    }
    $container = & $docker.Source inspect lingxing-proxy `
        --format "{{.State.Status}} {{.Image}}" 2>$null
    return [ordered]@{
        mode = "docker"
        container = [string]$container
    }
}

try {
    $compose = Join-Path $root "docker-compose.yml"
    $useDocker = (
        (Test-Path -LiteralPath $compose) -and
        ($null -ne (Get-Command docker.exe -ErrorAction SilentlyContinue)) -and
        (& docker.exe ps -a --format "{{.Names}}" 2>$null | Select-String -SimpleMatch "lingxing-proxy")
    )

    if ($useDocker) {
        $result = Start-DockerProxy
    }
    else {
        $result = Start-NativeProxy
    }
    $result["monitor_started"] = Start-ResourceMonitor
    $result["healthy"] = Test-ProxyHealth
    $result["time"] = (Get-Date).ToString("o")
    $result | ConvertTo-Json -Compress -Depth 6
    exit 0
}
catch {
    [ordered]@{
        healthy = $false
        error = $_.Exception.Message
        time = (Get-Date).ToString("o")
    } | ConvertTo-Json -Compress -Depth 4
    exit 1
}
