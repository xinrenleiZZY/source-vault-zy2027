$ErrorActionPreference = "Stop"

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root

docker compose -f deploy\v1\portal-infra\compose.yml stop edge

$backup = "C:\nginx-1.31.3\conf\portal.conf.before-v1-edge-20261122"
if (-not (Test-Path -LiteralPath $backup)) {
    throw "legacy portal.conf backup is missing: $backup"
}
Copy-Item -LiteralPath $backup -Destination "C:\nginx-1.31.3\conf\portal.conf" -Force

$nginx = Get-Process nginx -ErrorAction SilentlyContinue
if ($nginx) {
    Push-Location "C:\nginx-1.31.3"
    try {
        & .\nginx.exe -t
        if ($LASTEXITCODE -ne 0) { throw "legacy nginx configuration test failed" }
        & .\nginx.exe -s reload
    } finally {
        Pop-Location
    }
} else {
    Start-Process -FilePath "C:\nginx-1.31.3\nginx.exe" -WorkingDirectory "C:\nginx-1.31.3" -WindowStyle Hidden
}

Start-Sleep -Seconds 3
$result = Invoke-WebRequest -UseBasicParsing -Uri "http://192.168.40.194:6690/login" -TimeoutSec 15
Write-Host "Legacy Nginx restored: HTTP $($result.StatusCode)"
