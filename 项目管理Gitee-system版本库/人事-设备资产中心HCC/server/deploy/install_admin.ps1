$ErrorActionPreference = 'Stop'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$Server = '__HCC_SERVER__'
$PortalApi = '__HCC_PORTAL_API__'
$InstallDir = Join-Path $env:LOCALAPPDATA 'HCCAdminTray'
$ExePath = Join-Path $InstallDir 'HCCAdminTray.exe'
$TempZip = Join-Path $env:TEMP ('HCCAdminTray_' + [guid]::NewGuid().ToString('N') + '.zip')
$DownloadUrl = $Server.TrimEnd('/') + '/api/source/download?target=admin'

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
Write-Host '===== HCC Host Asset Center - Admin Install =====' -ForegroundColor Cyan
Write-Host "Server: $Server"

New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
Write-Host '[1/3] Downloading admin tray ...' -ForegroundColor Yellow
try {
    Invoke-WebRequest -Uri $DownloadUrl -OutFile $TempZip -UseBasicParsing
} catch {
    if (Test-Path -LiteralPath $TempZip) { Remove-Item -LiteralPath $TempZip -Force }
    curl.exe -L --fail -o $TempZip $DownloadUrl
    if ($LASTEXITCODE -ne 0) { throw "Admin tray download failed: $DownloadUrl" }
}
if (-not (Test-Path -LiteralPath $TempZip) -or (Get-Item -LiteralPath $TempZip).Length -lt 100000) {
    throw 'Downloaded file is incomplete. Run build_release.ps1 first.'
}

Write-Host '[2/3] Installing admin tray ...' -ForegroundColor Yellow
Get-Process -Name 'HCCAdminTray' -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
Expand-ZipToDirectory $TempZip $InstallDir
Remove-Item -LiteralPath $TempZip -Force -ErrorAction SilentlyContinue
if (-not (Test-Path -LiteralPath $ExePath)) { throw 'HCCAdminTray.exe was not found after extraction.' }

$existingConfig = @{}
$ConfigPath = Join-Path $InstallDir 'config.json'
if (Test-Path -LiteralPath $ConfigPath) {
    try {
        $savedConfig = Get-Content -Raw -LiteralPath $ConfigPath -Encoding UTF8 |
            ConvertFrom-Json
        foreach ($prop in $savedConfig.PSObject.Properties) {
            $existingConfig[$prop.Name] = $prop.Value
        }
    } catch {
        $existingConfig = @{}
    }
}
$config = [ordered]@{
    server              = $Server.TrimEnd('/')
    server_fallback     = 'http://192.168.40.194:7700'
    web_url             = $Server.TrimEnd('/')
    web_url_fallback    = 'http://192.168.40.194:7700'
    portal_api_url      = $PortalApi.TrimEnd('/')
    portal_username     = $(if ($existingConfig.portal_username) { $existingConfig.portal_username } else { '' })
    portal_password_enc = $(if ($existingConfig.portal_password_enc) { $existingConfig.portal_password_enc } else { '' })
    portal_token_enc    = $(if ($existingConfig.portal_token_enc) { $existingConfig.portal_token_enc } else { '' })
    poll_seconds        = $(if ($existingConfig.poll_seconds) { $existingConfig.poll_seconds } else { 30 })
    autostart           = $true
}
$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText(
    $ConfigPath,
    ($config | ConvertTo-Json),
    $utf8
)

$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
Set-ItemProperty -Path $runKey -Name 'HCCAdminTray' -Value ('"' + $ExePath + '"')

$uninstallPath = Join-Path $InstallDir 'uninstall.ps1'
$uninstall = @'
$ErrorActionPreference = "SilentlyContinue"
Get-Process -Name "HCCAdminTray" | Stop-Process -Force
Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "HCCAdminTray"
Remove-Item -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HCCAdminTray" -Recurse -Force
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath("Programs")) "HCC Admin Tray.lnk") -Force
Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath("Desktop")) "HCC Admin Tray.lnk") -Force
Remove-Item -LiteralPath "__INSTALL_DIR__" -Recurse -Force
'@.Replace('__INSTALL_DIR__', $InstallDir)
[System.IO.File]::WriteAllText($uninstallPath, $uninstall, $utf8)

$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\HCCAdminTray'
if (-not (Test-Path $uninstallKey)) { New-Item -Path $uninstallKey -Force | Out-Null }
Set-ItemProperty -Path $uninstallKey -Name 'DisplayName' -Value 'HCC Admin Tray'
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
        $shortcut = $shell.CreateShortcut((Join-Path $folder 'HCC Admin Tray.lnk'))
        $shortcut.TargetPath = $ExePath
        $shortcut.WorkingDirectory = $InstallDir
        $shortcut.IconLocation = "$ExePath,0"
        $shortcut.Description = 'HCC admin asset tray'
        $shortcut.Save()
    }
} catch {}

Write-Host '[3/3] Starting tray ...' -ForegroundColor Yellow
Start-Process -FilePath $ExePath

Write-Host ''
Write-Host 'Install complete. The tray refreshes every 30 seconds.' -ForegroundColor Green
Write-Host "Install directory: $InstallDir" -ForegroundColor Gray
Write-Host 'A desktop shortcut and an HKCU autostart entry have been created.' -ForegroundColor Gray
