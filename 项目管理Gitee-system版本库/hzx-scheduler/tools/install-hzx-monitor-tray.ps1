#requires -Version 5.1
<#
一次性安装 HZX 定时任务监控托盘。

本地安装：
  powershell -NoProfile -ExecutionPolicy Bypass -File .\install-hzx-monitor-tray.ps1 `
    -Collector http://192.168.40.194:6199/collect -Tag "财务部-电脑01"

远程安装时由采集端提供本脚本和 hzx-monitor-agent.ps1，不需要先复制文件。
#>
[CmdletBinding()]
param(
    [string]$Collector = 'http://192.168.40.194:6199/collect',
    [string]$Tag = '',
    [string]$NamePrefix = '机房A-VM',
    [ValidateRange(3, 3600)]
    [int]$IntervalSeconds = 10,
    [string]$Token = '',
    [int[]]$WatchPorts = @(6100, 6111, 6900),
    [string]$AuditFile = '',
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'HZXMonitorTray'),
    [switch]$Force,
    [switch]$NoStart,
    [switch]$NoAutoStart,
    [switch]$Portable
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch {
}

$collectorUri = [uri]$Collector
$baseUrl = '{0}://{1}:{2}' -f $collectorUri.Scheme, $collectorUri.Host, $collectorUri.Port
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$runName = 'HZXMonitorTray'
$agentPath = Join-Path $InstallDir 'hzx-monitor-agent.ps1'
$configPath = Join-Path $InstallDir 'config.json'
$uninstallPath = Join-Path $InstallDir 'uninstall-hzx-monitor-tray.ps1'
$powershellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
if (-not (Test-Path -LiteralPath $powershellExe)) {
    $powershellExe = (Get-Process -Id $PID).Path
}

function Download-TextToFile {
    param([string]$Url, [string]$Path)
    $client = New-Object Net.WebClient
    try {
        $client.DownloadFile($Url, $Path)
    } finally {
        $client.Dispose()
    }
}

function Stop-OldMonitor {
    param([string]$TargetDir)
    $oldPaths = @(
        (Join-Path $TargetDir 'hzx-monitor-agent.ps1'),
        'C:\HZXMonitor\hzx-monitor-agent.ps1'
    )
    $processes = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            $processInfo = $_
            $processInfo.ProcessId -ne $PID -and
            ($oldPaths | Where-Object {
                $processInfo.CommandLine -match [regex]::Escape($_)
            })
        })
    foreach ($process in $processes) {
        Write-Host ('停止旧监控托盘 PID={0}' -f $process.ProcessId) -ForegroundColor Yellow
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }
    $deadline = (Get-Date).AddSeconds(8)
    while ((Get-Date) -lt $deadline) {
        $remaining = @($processes | Where-Object {
            Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
        })
        if ($remaining.Count -eq 0) {
            break
        }
        Start-Sleep -Milliseconds 200
    }
}

function New-TrayIcon {
    param([string]$Directory)
    Add-Type -AssemblyName System.Drawing
    New-Item -ItemType Directory -Path $Directory -Force | Out-Null
    $bmp = New-Object Drawing.Bitmap 32, 32
    $graphics = $null
    $background = $null
    $pen = $null
    $dot = $null
    try {
        $graphics = [Drawing.Graphics]::FromImage($bmp)
        $graphics.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $graphics.Clear([Drawing.Color]::Transparent)
        $background = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(255, 18, 84, 150))
        $graphics.FillEllipse($background, 1, 1, 30, 30)

        # 白色时钟轮廓 + 绿色状态点，表示定时任务监控。
        $pen = New-Object Drawing.Pen ([Drawing.Color]::White, 2.2)
        $pen.StartCap = [Drawing.Drawing2D.LineCap]::Round
        $pen.EndCap = [Drawing.Drawing2D.LineCap]::Round
        $graphics.DrawEllipse($pen, 7, 7, 18, 18)
        $graphics.DrawLine($pen, 16, 10, 16, 17)
        $graphics.DrawLine($pen, 16, 17, 21, 20)
        $dot = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(255, 43, 211, 127))
        $graphics.FillEllipse($dot, 23, 23, 6, 6)

        $pngPath = Join-Path $Directory 'tray-icon.png'
        $icoPath = Join-Path $Directory 'tray-icon.ico'
        $memory = New-Object IO.MemoryStream
        $bmp.Save($memory, [Drawing.Imaging.ImageFormat]::Png)
        [IO.File]::WriteAllBytes($pngPath, $memory.ToArray())
        $memory.Dispose()

        $handle = $bmp.GetHicon()
        $icon = [Drawing.Icon]::FromHandle($handle)
        $stream = [IO.File]::Create($icoPath)
        $icon.Save($stream)
        $stream.Dispose()
        $icon.Dispose()
        try { [Runtime.InteropServices.Marshal]::DestroyIcon($handle) } catch {}
    } finally {
        if ($graphics) { $graphics.Dispose() }
        if ($background) { $background.Dispose() }
        if ($pen) { $pen.Dispose() }
        if ($dot) { $dot.Dispose() }
        $bmp.Dispose()
    }
}

Write-Host '===== HZX 定时任务监控托盘 - 安装 =====' -ForegroundColor Cyan
Write-Host ('安装目录：{0}' -f $InstallDir)
Write-Host ('采集端：{0}' -f $Collector)
Write-Host ('机器别名：{0}' -f $(if ($Tag) { $Tag } else { '自动按 IP 命名' }))

if (-not $Portable -and -not $NoStart) {
    Stop-OldMonitor -TargetDir $InstallDir
}

# 兼容旧版 headless 计划任务，避免升级后出现双实例。
if (-not $Portable) {
    try {
        $oldTask = Get-ScheduledTask -TaskName 'HZX-Bot-Monitor-Agent' -ErrorAction SilentlyContinue
        if ($oldTask) {
            Stop-ScheduledTask -TaskName 'HZX-Bot-Monitor-Agent' -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskName 'HZX-Bot-Monitor-Agent' -Confirm:$false -ErrorAction SilentlyContinue
            Write-Host '已移除旧版 headless 监控计划任务' -ForegroundColor Yellow
        }
    } catch {
        Write-Host ('旧版计划任务清理失败，请在管理员 PowerShell 中手动删除：{0}' -f $_.Exception.Message) -ForegroundColor Yellow
    }
}

New-Item -ItemType Directory -Path (Join-Path $InstallDir 'assets') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $InstallDir 'logs') -Force | Out-Null

# 本地安装优先使用同目录文件；从采集端直接执行时自动下载。
$localAgent = if ($PSScriptRoot) { Join-Path $PSScriptRoot 'hzx-monitor-agent.ps1' } else { '' }
if ($localAgent -and (Test-Path -LiteralPath $localAgent -PathType Leaf)) {
    Copy-Item -LiteralPath $localAgent -Destination $agentPath -Force
} else {
    Write-Host '未找到本地代理文件，从采集端下载...'
    Download-TextToFile -Url ($baseUrl + '/download/hzx-monitor-agent.ps1') -Path $agentPath
}

$localUninstall = if ($PSScriptRoot) { Join-Path $PSScriptRoot 'uninstall-hzx-monitor-tray.ps1' } else { '' }
if ($localUninstall -and (Test-Path -LiteralPath $localUninstall -PathType Leaf)) {
    Copy-Item -LiteralPath $localUninstall -Destination $uninstallPath -Force
} else {
    Download-TextToFile -Url ($baseUrl + '/download/uninstall-hzx-monitor-tray.ps1') -Path $uninstallPath
}

$cmdPath = Join-Path $InstallDir 'start-hzx-monitor-tray.cmd'
$cmdContent = "@echo off`r`nstart `"`" powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"%~dp0hzx-monitor-agent.ps1`" -Tray -ConfigFile `"%~dp0config.json`"`r`n"
[IO.File]::WriteAllText($cmdPath, $cmdContent, [Text.Encoding]::Default)
New-TrayIcon -Directory (Join-Path $InstallDir 'assets')

if ((Test-Path -LiteralPath $configPath -PathType Leaf) -and -not $Force) {
    Write-Host '检测到已有 config.json，保留原配置；如需重置请加 -Force' -ForegroundColor Yellow
} else {
    $config = [ordered]@{
        collector = $Collector
        interval_seconds = $IntervalSeconds
        tag = $Tag
        name_prefix = $NamePrefix
        token = $Token
        watch_ports = @($WatchPorts)
        audit_file = $AuditFile
        log_file = (Join-Path $InstallDir 'logs\agent.log')
        status_file = (Join-Path $InstallDir 'logs\status.json')
        monitor_url = ($baseUrl + '/monitor')
        enabled = $true
    }
    [IO.File]::WriteAllText(
        $configPath,
        ($config | ConvertTo-Json -Depth 6),
        [Text.UTF8Encoding]::new($false)
    )
}

if (-not $Portable -and -not $NoAutoStart) {
    $launch = '{0} -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{1}" -Tray -ConfigFile "{2}"' -f $powershellExe, $agentPath, $configPath
    Set-ItemProperty -Path $runKey -Name $runName -Value $launch
    Write-Host '已设置当前用户开机自启动' -ForegroundColor Green
}

# 开始菜单快捷方式，便于托盘退出后重新打开。
if (-not $Portable) {
try {
    $wsh = New-Object -ComObject WScript.Shell
    $shortcutDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    $shortcut = $wsh.CreateShortcut((Join-Path $shortcutDir 'HZX 定时任务监控托盘.lnk'))
    $shortcut.TargetPath = $powershellExe
    $shortcut.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Tray -ConfigFile "{1}"' -f $agentPath, $configPath
    $shortcut.WorkingDirectory = $InstallDir
    $shortcut.IconLocation = (Join-Path $InstallDir 'assets\tray-icon.ico')
    $shortcut.Description = 'HZX 定时任务与飞书请求监控托盘'
    $shortcut.Save()
} catch {
    Write-Host ('创建开始菜单快捷方式失败：{0}' -f $_.Exception.Message) -ForegroundColor Yellow
}
}

# 当前用户“设置 - 应用”卸载入口。
if (-not $Portable) {
try {
    $uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HZXMonitorTray'
    New-Item -Path $uninstallKey -Force | Out-Null
    Set-ItemProperty -Path $uninstallKey -Name 'DisplayName' -Value 'HZX 定时任务监控托盘'
    Set-ItemProperty -Path $uninstallKey -Name 'Publisher' -Value 'HZX'
    Set-ItemProperty -Path $uninstallKey -Name 'DisplayIcon' -Value (Join-Path $InstallDir 'assets\tray-icon.ico')
    Set-ItemProperty -Path $uninstallKey -Name 'InstallLocation' -Value $InstallDir
    Set-ItemProperty -Path $uninstallKey -Name 'DisplayVersion' -Value '1.2.0'
    Set-ItemProperty -Path $uninstallKey -Name 'UninstallString' -Value ('{0} -NoProfile -ExecutionPolicy Bypass -File "{1}"' -f $powershellExe, $uninstallPath)
    Set-ItemProperty -Path $uninstallKey -Name 'NoModify' -Value 1 -Type DWord
    Set-ItemProperty -Path $uninstallKey -Name 'NoRepair' -Value 1 -Type DWord
} catch {
    Write-Host ('注册应用卸载入口失败：{0}' -f $_.Exception.Message) -ForegroundColor Yellow
}
}

if (-not $Portable -and -not $NoStart) {
    Start-Process -FilePath $powershellExe -ArgumentList @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden',
        '-File', ('"{0}"' -f $agentPath),
        '-Tray', '-ConfigFile', ('"{0}"' -f $configPath)
    ) -WindowStyle Hidden | Out-Null
    Start-Sleep -Milliseconds 800
    Write-Host '托盘已启动，请查看 Windows 系统托盘。' -ForegroundColor Green
} else {
    Write-Host '已跳过启动（-NoStart）。' -ForegroundColor Yellow
}

Write-Host ''
Write-Host '安装完成。' -ForegroundColor Cyan
Write-Host ('托盘菜单可暂停监控、立即检测、打开监控页和日志。')
Write-Host ('卸载命令：powershell -NoProfile -ExecutionPolicy Bypass -File "{0}"' -f $uninstallPath)
