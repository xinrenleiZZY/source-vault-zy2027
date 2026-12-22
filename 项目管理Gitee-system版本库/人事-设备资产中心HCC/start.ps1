[CmdletBinding()]
param(
    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$EnvFile = Join-Path $Root '.env'

Push-Location $Root
try {
    if (-not (Test-Path -LiteralPath $EnvFile)) {
        $lines = @(
            'HCC_PORT=7700'
            'HCC_REGISTER_TOKEN='
            'HCC_PUBLIC_URL='
            'HCC_ONLINE_MINUTES=15'
            'PORTAL_API_URL=http://host.docker.internal:6683'
            'PORTAL_WEB_URL=http://192.168.40.194:6680'
            'PORTAL_PUBLIC_API_URL=http://192.168.40.194:6681'
            'HCC_ALLOWED_ROLES=admin,gm,IT'
            'HCC_COOKIE_SECURE=false'
        )
        [System.IO.File]::WriteAllLines($EnvFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
        Write-Host 'Created .env for enterprise portal SSO.' -ForegroundColor Green
    }

    if ($NoBuild) {
        docker compose up -d
    } else {
        docker compose up -d --build
    }
    if ($LASTEXITCODE -ne 0) { throw "docker compose failed with exit code $LASTEXITCODE" }

    # Windows Docker containers cannot always route to the 192.168.40.x LAN.
    # Bridge the portal API through the host, restricted to Docker's subnet.
    try {
        $bridge = (netsh interface portproxy show v4tov4) -join "`n"
        if ($bridge -notmatch '0\.0\.0\.0\s+6683\s+192\.168\.40\.194\s+6681') {
            netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=6683 connectaddress=192.168.40.194 connectport=6681 | Out-Null
        }
        $dockerSubnet = (docker network inspect hcc_default --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}' 2>$null)
        if (-not $dockerSubnet) { $dockerSubnet = '192.168.128.0/20' }
        $rule = Get-NetFirewallRule -DisplayName 'HCC Portal API Bridge' -ErrorAction SilentlyContinue
        if (-not $rule) {
            New-NetFirewallRule -DisplayName 'HCC Portal API Bridge' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 6683 -RemoteAddress $dockerSubnet | Out-Null
        } else {
            Set-NetFirewallRule -DisplayName 'HCC Portal API Bridge' -RemoteAddress $dockerSubnet
        }
    } catch {
        Write-Host 'WARN: Could not configure the portal API bridge. See README.md.' -ForegroundColor Yellow
    }

    $healthy = $false
    for ($i = 0; $i -lt 30; $i++) {
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:7700/api/health' -TimeoutSec 3
            if ($health.status -eq 'ok') { $healthy = $true; break }
        } catch {}
        Start-Sleep -Seconds 2
    }
    if (-not $healthy) { throw 'HCC API did not become healthy within 60 seconds. Run: docker compose logs hcc-api' }

    $defaultRoute = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
        Where-Object { $_.NextHop -notin @('0.0.0.0', '::') -and $_.NextHop -notlike '198.18.*' } |
        Sort-Object RouteMetric, InterfaceMetric |
        Select-Object -First 1
    $address = $null
    if ($defaultRoute) {
        $address = Get-NetIPAddress -InterfaceIndex $defaultRoute.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notlike '198.18.*' } |
            Select-Object -First 1 -ExpandProperty IPAddress
    }
    if (-not $address) {
        $address = Get-NetIPAddress -AddressFamily IPv4 |
            Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -notlike '198.18.*' } |
            Sort-Object InterfaceMetric |
            Select-Object -First 1 -ExpandProperty IPAddress
    }
    if (-not $address) { $address = '127.0.0.1' }

    Write-Host ''
    Write-Host 'HCC is running.' -ForegroundColor Green
    Write-Host "Web:   http://${address}:7700"
    Write-Host 'Login: http://192.168.40.194:6680 (enter through the enterprise portal)'
    Write-Host 'Allowed roles: admin, gm, IT'
}
finally {
    Pop-Location
}
