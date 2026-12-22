param(
    [string]$ToolDir = (Join-Path $env:TEMP "portal-perf-tools")
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $ToolDir | Out-Null
npm install --prefix $ToolDir playwright@1.65.2 lighthouse@13.7.0 --no-audit --no-fund
Write-Host "Performance tools installed at: $ToolDir"
