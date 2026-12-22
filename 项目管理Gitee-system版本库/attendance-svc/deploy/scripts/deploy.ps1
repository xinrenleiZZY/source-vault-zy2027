param(
    [switch]$SkipBackup
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$composeFile = Join-Path $repoRoot "deploy\compose.yaml"
$envFile = Join-Path $repoRoot "deploy\.env"

if (-not (Test-Path -LiteralPath $envFile)) {
    throw "Missing deployment env file: $envFile"
}

docker compose -f $composeFile config --quiet
if ($LASTEXITCODE -ne 0) {
    throw "Compose configuration validation failed"
}

$dbContainer = docker compose -f $composeFile ps -q attendance-db
if (-not $SkipBackup -and $dbContainer) {
    & (Join-Path $PSScriptRoot "backup.ps1")
    if ($LASTEXITCODE -ne 0) {
        throw "Pre-deploy backup failed"
    }
}

docker compose -f $composeFile build
if ($LASTEXITCODE -ne 0) {
    throw "Image build failed"
}

docker compose -f $composeFile --profile tools run --rm migrate
if ($LASTEXITCODE -ne 0) {
    throw "Database migration failed"
}

docker compose -f $composeFile up -d
if ($LASTEXITCODE -ne 0) {
    throw "Compose startup failed"
}

& (Join-Path $PSScriptRoot "smoke-test.ps1")
if ($LASTEXITCODE -ne 0) {
    throw "Post-deploy smoke test failed"
}
