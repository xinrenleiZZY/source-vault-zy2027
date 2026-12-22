# 注册 Windows 定时任务：工作日 12:00 全量同步 8 个店铺透明计划
# 用法：以管理员身份（或当前用户）执行 powershell -ExecutionPolicy Bypass -File scripts\register_sync_task.ps1
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $scriptDir

$pythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pythonExe) {
    throw "未找到 python 命令，请先安装 Python 3.10+ 并加入 PATH"
}

$logDir = Join-Path $projectRoot "data\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$action = New-ScheduledTaskAction -Execute $pythonExe -Argument "main.py sync" -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At 12:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 5)

Register-ScheduledTask -TaskName "TransparencyPlan-Sync" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "透明计划 8 店铺工作日 12:00 全量同步到领星" `
    -Force | Out-Null

Write-Host "已注册定时任务 TransparencyPlan-Sync（工作日 12:00，Python: $pythonExe）"
Write-Host "取消注册：Unregister-ScheduledTask -TaskName TransparencyPlan-Sync -Confirm:`$false"
