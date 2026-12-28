#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [switch]$Uninstall,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"
$ScriptPath = Join-Path $PSScriptRoot "host_reverse_proxy.js"
$NodeExe = (Get-Command node.exe -ErrorAction Stop).Source
$RuntimeDir = Join-Path $env:ProgramData "YY021\HostReverseProxy"
$RuntimeExe = Join-Path $RuntimeDir "yy021-host-proxy.exe"
$RuntimeScript = Join-Path $RuntimeDir "host_reverse_proxy.js"
$RuntimeLogs = Join-Path $RuntimeDir "logs"
$TaskName = "YY021_HostReverseProxy_9100"
$FirewallName = "YY021 Host Reverse Proxy 9100"

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    Get-NetFirewallRule -DisplayName $FirewallName -ErrorAction SilentlyContinue |
        Remove-NetFirewallRule
    if (Test-Path -LiteralPath $RuntimeDir) {
        Remove-Item -LiteralPath $RuntimeDir -Recurse -Force
    }
    Write-Output "已卸载 $TaskName"
    exit 0
}

if (-not (Test-Path -LiteralPath $ScriptPath)) {
    throw "找不到代理脚本：$ScriptPath"
}
New-Item -ItemType Directory -Path $RuntimeDir -Force | Out-Null
New-Item -ItemType Directory -Path $RuntimeLogs -Force | Out-Null
# 使用专用副本，避免修改机器上其他 Node 服务的防火墙规则。
Copy-Item -LiteralPath $NodeExe -Destination $RuntimeExe -Force
Copy-Item -LiteralPath $ScriptPath -Destination $RuntimeScript -Force
# 仅授予 LOCAL SERVICE 对专用运行目录的修改权限（用于写轮转日志）。
& icacls.exe $RuntimeDir /grant "*S-1-5-19:(OI)(CI)M" /T /C /Q | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "设置代理运行目录权限失败：$RuntimeDir"
}

$existingRule = Get-NetFirewallRule -DisplayName $FirewallName -ErrorAction SilentlyContinue
if ($existingRule) {
    $existingRule | Remove-NetFirewallRule
}
New-NetFirewallRule `
    -DisplayName $FirewallName `
    -Direction Inbound `
    -Action Allow `
    -Protocol TCP `
    -LocalPort 9100 `
    -Program $RuntimeExe `
    -Profile Any | Out-Null

$action = New-ScheduledTaskAction `
    -Execute $RuntimeExe `
    -Argument "`"$RuntimeScript`"" `
    -WorkingDirectory $RuntimeDir
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal `
    -UserId "NT AUTHORITY\LOCAL SERVICE" `
    -LogonType ServiceAccount `
    -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Description "自动补货决策系统宿主机反代：9100 -> 127.0.0.1:9102，透传真实客户端 IP" `
    -Force | Out-Null

Write-Output "已注册计划任务：$TaskName"
if (-not $NoStart) {
    Start-ScheduledTask -TaskName $TaskName
    Write-Output "已启动计划任务：$TaskName"
}
