$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$composeFile = Join-Path $repoRoot "deploy\compose.yaml"
$backupRoot = Join-Path $repoRoot "backups"
$dailyRoot = Join-Path $backupRoot "daily"
$monthlyRoot = Join-Path $backupRoot "monthly"

foreach ($directory in @($backupRoot, $dailyRoot, $monthlyRoot)) {
    if (-not (Test-Path -LiteralPath $directory)) {
        New-Item -ItemType Directory -Path $directory | Out-Null
    }
}

$containerFile = docker compose -f $composeFile --profile tools run --rm db-backup |
    Select-Object -Last 1
if ($LASTEXITCODE -ne 0 -or -not $containerFile) {
    throw "Database backup failed"
}

$source = Join-Path $backupRoot ([IO.Path]::GetFileName($containerFile.Trim()))
if (-not (Test-Path -LiteralPath $source)) {
    throw "Backup file was not created: $source"
}

$stamp = (Get-Item -LiteralPath $source).LastWriteTime.ToString("yyyyMMdd_HHmmss")
$dailyPath = Join-Path $dailyRoot ("hr_attendance_{0}.dump" -f $stamp)
Move-Item -LiteralPath $source -Destination $dailyPath

$hash = Get-FileHash -LiteralPath $dailyPath -Algorithm SHA256
"$($hash.Hash)  $([IO.Path]::GetFileName($dailyPath))" |
    Set-Content -LiteralPath "$dailyPath.sha256" -Encoding ascii

if ((Get-Date).Day -eq 1) {
    $monthlyPath = Join-Path $monthlyRoot (
        "hr_attendance_{0}.dump" -f (Get-Date -Format "yyyyMM")
    )
    Copy-Item -LiteralPath $dailyPath -Destination $monthlyPath -Force
    Copy-Item -LiteralPath "$dailyPath.sha256" -Destination "$monthlyPath.sha256" -Force
}

Get-ChildItem -LiteralPath $monthlyRoot -File -Filter "*.dump" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip 12 |
    ForEach-Object {
        Remove-Item -LiteralPath $_.FullName -Force
        Remove-Item -LiteralPath "$($_.FullName).sha256" -Force -ErrorAction SilentlyContinue
    }

$remote = $env:ATTENDANCE_BACKUP_REMOTE
if ($remote) {
    if (-not (Test-Path -LiteralPath $remote)) {
        throw "Remote backup path is unavailable: $remote"
    }
    Copy-Item -LiteralPath $dailyPath -Destination $remote
    Copy-Item -LiteralPath "$dailyPath.sha256" -Destination $remote
}
else {
    Write-Warning "ATTENDANCE_BACKUP_REMOTE is not set; backup remains on the local host."
}

$cutoff = (Get-Date).AddDays(-30)
Get-ChildItem -LiteralPath $dailyRoot -File |
    Where-Object { $_.LastWriteTime -lt $cutoff } |
    Remove-Item -Force

$dailyPath
