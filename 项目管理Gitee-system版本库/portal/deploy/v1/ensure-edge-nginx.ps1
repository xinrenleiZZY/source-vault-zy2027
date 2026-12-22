$ErrorActionPreference = "SilentlyContinue"

$nginxRoot = "C:\nginx-1.31.3"
$nginxExe = Join-Path $nginxRoot "nginx.exe"

$edgeHealthy = $false
try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:18080/healthz" -TimeoutSec 5
    $edgeHealthy = $response.StatusCode -eq 200
} catch {
    $edgeHealthy = $false
}

if (-not $edgeHealthy) {
    Set-Location "E:\2026ZZY\应用门户系统\saas_jx_system"
    docker compose -f deploy\v1\portal-infra\compose.yml up -d edge
}

if (-not (Get-Process nginx -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath $nginxExe -WorkingDirectory $nginxRoot -WindowStyle Hidden
}
