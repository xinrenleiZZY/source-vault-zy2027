param(
    [string]$NginxRoot = "C:\nginx-1.31.3",
    [string]$Backup = ""
)

$ErrorActionPreference = "Stop"
$confDir = Join-Path $NginxRoot "conf"
$targetPath = Join-Path $confDir "portal.conf"
$nginxExe = Join-Path $NginxRoot "nginx.exe"
$backupDir = Join-Path $confDir "backups\portal"

if (-not $Backup) {
    $latest = Get-ChildItem -LiteralPath $backupDir -Filter "portal-*.conf" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if ($null -eq $latest) {
        throw "没有可用的门户 Nginx 备份：$backupDir"
    }
    $Backup = $latest.FullName
}

$backupPath = (Resolve-Path -LiteralPath $Backup).Path
Copy-Item -LiteralPath $backupPath -Destination $targetPath -Force

Push-Location $NginxRoot
try {
    & $nginxExe -t
    if ($LASTEXITCODE -ne 0) {
        throw "回滚配置 nginx -t 失败"
    }
    & $nginxExe -s reload
    if ($LASTEXITCODE -ne 0) {
        throw "Nginx reload 失败"
    }
}
finally {
    Pop-Location
}

Write-Host "Portal Nginx config rolled back from: $backupPath"
