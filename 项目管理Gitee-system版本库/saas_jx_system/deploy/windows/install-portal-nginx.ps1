param(
    [string]$NginxRoot = "C:\nginx-1.31.3",
    [string]$Source = "",
    [switch]$SkipReload
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
if (-not $Source) {
    $Source = Join-Path $repoRoot "deploy\nginx\portal.conf"
}
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$confDir = Join-Path $NginxRoot "conf"
$targetPath = Join-Path $confDir "portal.conf"
$nginxExe = Join-Path $NginxRoot "nginx.exe"
$backupDir = Join-Path $confDir "backups\portal"

if (-not (Test-Path -LiteralPath $nginxExe)) {
    throw "未找到 Nginx：$nginxExe"
}

New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupPath = Join-Path $backupDir "portal-$stamp.conf"

if (Test-Path -LiteralPath $targetPath) {
    Copy-Item -LiteralPath $targetPath -Destination $backupPath
}

try {
    Copy-Item -LiteralPath $sourcePath -Destination $targetPath -Force
    Push-Location $NginxRoot
    try {
        & $nginxExe -t
        if ($LASTEXITCODE -ne 0) {
            throw "新配置 nginx -t 失败"
        }
    }
    finally {
        Pop-Location
    }
}
catch {
    if (Test-Path -LiteralPath $backupPath) {
        Copy-Item -LiteralPath $backupPath -Destination $targetPath -Force
    }
    throw
}

if (-not $SkipReload) {
    Push-Location $NginxRoot
    try {
        & $nginxExe -s reload
        if ($LASTEXITCODE -ne 0) {
            throw "Nginx reload 失败"
        }
    }
    finally {
        Pop-Location
    }
}

Write-Host "Portal Nginx config installed."
Write-Host "Source: $sourcePath"
Write-Host "Target: $targetPath"
if (Test-Path -LiteralPath $backupPath) {
    Write-Host "Backup: $backupPath"
}
