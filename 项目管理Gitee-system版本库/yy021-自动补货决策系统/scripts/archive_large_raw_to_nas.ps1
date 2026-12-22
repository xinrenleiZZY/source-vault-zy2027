param(
    [int]$BatchSize = 100,
    [int]$MinKB = 0,
    [string]$LogPath = "E:\ZY2026\yy021-自动补货决策系统\_archive\archive_large_raw_to_nas.log"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Path (Split-Path -Parent $LogPath) -Force | Out-Null

function Write-Log([string]$Message) {
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
    Write-Output $line
}

$uploader = Join-Path $PSScriptRoot "upload_raw_archive_to_nas.ps1"
$round = 0

while ($true) {
    $round++
    $raw = docker exec auto_replenish_api python scripts/archive_large_raw_responses.py `
        --min-kb $MinKB --limit $BatchSize 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "archive batch failed: $raw"
    }
    $jsonLine = $raw | Where-Object { $_ -match '^\{' } | Select-Object -Last 1
    if (-not $jsonLine) {
        throw "archive batch returned no JSON: $raw"
    }
    $result = $jsonLine | ConvertFrom-Json
    Write-Log "round=$round archived=$($result.archived) batch_found=$($result.matching_total) files=$($result.written_files)"

    if ($result.archived -eq 0) {
        break
    }

    & $uploader
    if ($LASTEXITCODE -ge 8) {
        throw "NAS upload failed with exit code $LASTEXITCODE"
    }
}

Write-Log "completed"
exit 0
