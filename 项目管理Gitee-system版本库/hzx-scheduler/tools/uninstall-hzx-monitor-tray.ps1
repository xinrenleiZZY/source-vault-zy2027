#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'HZXMonitorTray'),
    [switch]$RemoveData
)

$ErrorActionPreference = 'Continue'
Write-Host '===== HZX 定时任务监控托盘 - 卸载 =====' -ForegroundColor Cyan

$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
Remove-ItemProperty -Path $runKey -Name 'HZXMonitorTray' -ErrorAction SilentlyContinue
Write-Host '已移除开机自启动。'

$escaped = [regex]::Escape((Join-Path $InstallDir 'hzx-monitor-agent.ps1'))
$processes = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
    Where-Object {
        $_.ProcessId -ne $PID -and
        $_.CommandLine -match $escaped
    })
foreach ($process in $processes) {
    Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    Write-Host ('已停止监控进程 PID={0}' -f $process.ProcessId)
}

try {
    $oldTask = Get-ScheduledTask -TaskName 'HZX-Bot-Monitor-Agent' -ErrorAction SilentlyContinue
    if ($oldTask) {
        Unregister-ScheduledTask -TaskName 'HZX-Bot-Monitor-Agent' -Confirm:$false -ErrorAction SilentlyContinue
    }
} catch {
}

$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HZXMonitorTray'
if (Test-Path $uninstallKey) {
    Remove-Item -Path $uninstallKey -Recurse -Force -ErrorAction SilentlyContinue
}

$shortcut = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\HZX 定时任务监控托盘.lnk'
if (Test-Path -LiteralPath $shortcut) {
    Remove-Item -LiteralPath $shortcut -Force -ErrorAction SilentlyContinue
}

if ($RemoveData) {
    if (Test-Path -LiteralPath $InstallDir) {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
        Write-Host ('已删除安装目录：{0}' -f $InstallDir) -ForegroundColor Green
    }
} else {
    Write-Host ('已保留配置与日志：{0}' -f $InstallDir) -ForegroundColor Yellow
    Write-Host '如需彻底删除，请加 -RemoveData。'
}

Write-Host '卸载完成。' -ForegroundColor Green
