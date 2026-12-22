# 图片上传监控系统 —— Docker 自愈守护
#
# 作用：每 5 分钟检查一次服务是否可访问；不可访问时自动拉起 Docker 引擎和容器。
#   1) http://127.0.0.1:7701/healthz 正常 → 直接退出（不打扰）
#   2) Docker 引擎没在跑（如 WSL 异常导致引擎停止）→ 启动 Docker Desktop 并等待就绪
#   3) 容器没在跑 → docker start image-upload-monitor
#   4) 复查一次并把结果写日志
#
# 日志：E:\ZY2026\图片上传监控系统\logs\watchdog.log
# 卸载：Unregister-ScheduledTask -TaskName "图片上传监控系统 自愈守护" -Confirm:$false

$ErrorActionPreference = 'SilentlyContinue'

$ProjectDir = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $ProjectDir 'logs'
$LogFile = Join-Path $LogDir 'watchdog.log'
$HealthUrl = 'http://127.0.0.1:7701/healthz'
$ContainerName = 'image-upload-monitor'
$DockerExe = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
$EngineWaitSeconds = 180

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }

function Write-Log([string]$Message) {
    "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message" | Add-Content -LiteralPath $LogFile -Encoding utf8
}

function Test-Service {
    try {
        $resp = Invoke-WebRequest -Uri $HealthUrl -UseBasicParsing -TimeoutSec 20
        return ($resp.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Test-Engine {
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        $ver = docker version --format '{{.Server.Version}}' 2>$null
        return [bool]$ver
    }
    return $false
}

# 1) 服务正常，静默退出
if (Test-Service) { exit 0 }

Write-Log "服务无响应（$HealthUrl），开始自愈"

# 2) 引擎没跑就拉起来
if (-not (Test-Engine)) {
    Write-Log "Docker 引擎未运行，尝试启动 Docker Desktop"
    docker desktop start *> $null
    if (-not (Test-Engine)) {
        if (Test-Path $DockerExe) { Start-Process -FilePath $DockerExe -WindowStyle Hidden }
    }
    $deadline = (Get-Date).AddSeconds($EngineWaitSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-Engine) { break }
        Start-Sleep -Seconds 10
    }
    if (Test-Engine) { Write-Log "Docker 引擎已就绪" } else { Write-Log "Docker 引擎在 $EngineWaitSeconds 秒内仍不可用" }
}

# 3) 容器没跑就启动
if (Test-Engine) {
    $state = docker inspect $ContainerName --format '{{.State.Running}}' 2>$null
    if ($state -ne 'true') {
        Write-Log "容器 $ContainerName 未运行，执行 docker start"
        docker start $ContainerName *> $null
        $deadline = (Get-Date).AddSeconds(90)
        while ((Get-Date) -lt $deadline) {
            if (Test-Service) { break }
            Start-Sleep -Seconds 5
        }
    }
}

# 4) 复查
if (Test-Service) {
    Write-Log "自愈完成，服务已恢复"
    exit 0
}
Write-Log "自愈后服务仍不可用，需要人工检查"
exit 1
