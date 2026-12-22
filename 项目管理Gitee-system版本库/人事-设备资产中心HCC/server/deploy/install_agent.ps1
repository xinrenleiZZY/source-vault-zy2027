$ErrorActionPreference = 'Stop'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$Server = '__HCC_SERVER__'
$RegisterToken = '__HCC_REGISTER_TOKEN__'
$InstallDir = Join-Path $env:LOCALAPPDATA 'HCCAgent'
$ExePath = Join-Path $InstallDir 'HostCollector.exe'
$TempZip = Join-Path $env:TEMP ('HostCollector_' + [guid]::NewGuid().ToString('N') + '.zip')
$DownloadUrl = $Server.TrimEnd('/') + '/api/source/download?target=agent'

# Windows PowerShell 5.1: Expand-Archive -Force can fail when the install
# directory already exists (ExtractToDirectory overload missing).
# Extract each zip entry manually with overwrite for old .NET compatibility.
function Expand-ZipToDirectory([string]$ZipPath, [string]$Destination) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [System.IO.Compression.ZipFile]::OpenRead($ZipPath)
    try {
        foreach ($entry in $zip.Entries) {
            $target = Join-Path $Destination $entry.FullName
            if ([string]::IsNullOrEmpty($entry.Name)) {
                New-Item -ItemType Directory -Path $target -Force | Out-Null
                continue
            }
            $parent = Split-Path -Parent $target
            if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
            [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
        }
    } finally {
        $zip.Dispose()
    }
}

Write-Host ''
Write-Host '===== HCC Host Collector - Agent Install =====' -ForegroundColor Cyan
Write-Host "Server: $Server"

New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Write-Host '[1/4] Downloading agent tray ...' -ForegroundColor Yellow
try {
    Invoke-WebRequest -Uri $DownloadUrl -OutFile $TempZip -UseBasicParsing
} catch {
    if (Test-Path -LiteralPath $TempZip) { Remove-Item -LiteralPath $TempZip -Force }
    curl.exe -L --fail -o $TempZip $DownloadUrl
    if ($LASTEXITCODE -ne 0) { throw "Agent download failed: $DownloadUrl" }
}
if (-not (Test-Path -LiteralPath $TempZip) -or (Get-Item -LiteralPath $TempZip).Length -lt 100000) {
    throw 'Downloaded file is incomplete. Run build_release.ps1 first.'
}

Write-Host '[2/4] Installing agent ...' -ForegroundColor Yellow
Get-Process -Name 'HostCollector' -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
Expand-ZipToDirectory $TempZip $InstallDir
Remove-Item -LiteralPath $TempZip -Force -ErrorAction SilentlyContinue
if (-not (Test-Path -LiteralPath $ExePath)) { throw 'HostCollector.exe was not found after extraction.' }

$seed = [ordered]@{
    server = $Server.TrimEnd('/')
    fallback_server = 'http://192.168.40.194:7700'
    register_token = $(if ($RegisterToken -eq '__HCC_REGISTER_TOKEN__') { '' } else { $RegisterToken })
    collect_time = '09:30'
}
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText(
    (Join-Path $InstallDir 'agent_seed.json'),
    ($seed | ConvertTo-Json),
    $utf8
)

Write-Host '[3/4] Registering autostart ...' -ForegroundColor Yellow
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
Set-ItemProperty -Path $runKey -Name 'HCCCollector' -Value ('"' + $ExePath + '"')
# Guardian (3.7.1): the tray itself starts `HostCollector.exe --watchdog --parent-pid <pid>`;
# no extra scheduled task is required, and uninstall stops both tray and guardian by process name.

$uninstallPath = Join-Path $InstallDir 'uninstall.ps1'
$uninstall = @'
$ErrorActionPreference = "SilentlyContinue"
# Stop tray and guardian (same executable launched with --watchdog)
Get-Process -Name "HostCollector" | Stop-Process -Force
Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "HCCCollector"
Remove-Item -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HCCCollector" -Recurse -Force
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath("Programs")) "HCC Host Collector.lnk") -Force
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath("Desktop")) "HCC Host Collector.lnk") -Force
Remove-Item -LiteralPath "__INSTALL_DIR__" -Recurse -Force
'@.Replace('__INSTALL_DIR__', $InstallDir)
[System.IO.File]::WriteAllText($uninstallPath, $uninstall, $utf8)

$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HCCCollector'
if (-not (Test-Path $uninstallKey)) { New-Item -Path $uninstallKey -Force | Out-Null }
Set-ItemProperty -Path $uninstallKey -Name 'DisplayName' -Value 'HCC Host Collector'
Set-ItemProperty -Path $uninstallKey -Name 'Publisher' -Value 'HCC'
Set-ItemProperty -Path $uninstallKey -Name 'InstallLocation' -Value $InstallDir
Set-ItemProperty -Path $uninstallKey -Name 'DisplayIcon' -Value $ExePath
Set-ItemProperty -Path $uninstallKey -Name 'UninstallString' -Value ('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + $uninstallPath + '"')

try {
    $shell = New-Object -ComObject WScript.Shell
    foreach ($folder in @(
        [Environment]::GetFolderPath('Programs'),
        [Environment]::GetFolderPath('Desktop')
    )) {
        if (-not $folder) { continue }
        $shortcut = $shell.CreateShortcut((Join-Path $folder 'HCC Host Collector.lnk'))
        $shortcut.TargetPath = $ExePath
        $shortcut.WorkingDirectory = $InstallDir
        $shortcut.IconLocation = "$ExePath,0"
        $shortcut.Description = 'HCC employee host collector'
        $shortcut.Save()
    }
} catch {}

Write-Host '[4/4] Starting tray ...' -ForegroundColor Yellow
Start-Process -FilePath $ExePath

Write-Host ''
Write-Host 'Install complete. Fill in name, department and position in the first-run dialog.' -ForegroundColor Green
Write-Host "Install directory: $InstallDir" -ForegroundColor Gray
Write-Host 'The agent collects daily at 09:30 and catches up shortly after boot.' -ForegroundColor Gray
Write-Host 'A desktop shortcut and an HKCU autostart entry have been created.' -ForegroundColor Gray
