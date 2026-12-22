$ErrorActionPreference = "Stop"

$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root

docker compose -f deploy\v1\portal-infra\compose.yml up -d --force-recreate edge

$state = ""
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    $state = docker inspect portal-v1-edge --format "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}"
    if ($state -eq "healthy") { break }
}
if ($state -ne "healthy") {
    throw "portal-v1-edge failed health check: $state"
}

$edgeProbe = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:18080/healthz" -TimeoutSec 10
if ($edgeProbe.StatusCode -ne 200) {
    throw "portal-v1-edge /healthz returned $($edgeProbe.StatusCode)"
}

$nginx = Get-Process nginx -ErrorAction SilentlyContinue
if ($nginx) {
    Push-Location "C:\nginx-1.31.3"
    try {
        & .\nginx.exe -t
        if ($LASTEXITCODE -ne 0) { throw "nginx configuration test failed" }
        & .\nginx.exe -s reload
    } finally {
        Pop-Location
    }
} else {
    Start-Process -FilePath "C:\nginx-1.31.3\nginx.exe" -WorkingDirectory "C:\nginx-1.31.3" -WindowStyle Hidden
}

Start-Sleep -Seconds 2
foreach ($url in @(
    "http://192.168.40.194/api/health",
    "http://192.168.40.194:6680/login",
    "http://192.168.40.194:6690/login"
)) {
    $result = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 15
    Write-Host "$url => $($result.StatusCode)"
}
