param(
    [Parameter(Mandatory = $true)]
    [string]$BackupPath,
    [switch]$KeepDatabase
)

$ErrorActionPreference = "Stop"

$resolvedBackup = (Resolve-Path -LiteralPath $BackupPath).Path
$containerFile = "/tmp/hr_attendance_restore_test.dump"
$testDatabase = "hr_attendance_restore_test"

docker cp $resolvedBackup "attendance-db:$containerFile"
if ($LASTEXITCODE -ne 0) {
    throw "Failed to copy backup into attendance-db"
}

docker exec attendance-db pg_restore -l $containerFile | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Backup validation failed"
}

docker exec attendance-db psql -U attendance -d postgres -v ON_ERROR_STOP=1 `
    -c "DROP DATABASE IF EXISTS $testDatabase WITH (FORCE)"
if ($LASTEXITCODE -ne 0) {
    throw "Failed to remove previous restore database"
}

docker exec attendance-db createdb -U attendance $testDatabase
if ($LASTEXITCODE -ne 0) {
    throw "Failed to create restore database"
}

docker exec attendance-db pg_restore -U attendance -d $testDatabase --exit-on-error $containerFile
if ($LASTEXITCODE -ne 0) {
    throw "Restore failed"
}

$tableCount = docker exec attendance-db psql -U attendance -d $testDatabase -Atc `
    "select count(*) from information_schema.tables where table_schema = 'public'"
if ($LASTEXITCODE -ne 0 -or [int]$tableCount -le 0) {
    throw "Restore validation returned no tables"
}

Write-Output "restore_database=$testDatabase tables=$tableCount"

if (-not $KeepDatabase) {
    docker exec attendance-db psql -U attendance -d postgres -v ON_ERROR_STOP=1 `
        -c "DROP DATABASE $testDatabase WITH (FORCE)"
    if ($LASTEXITCODE -ne 0) {
        throw "Restore succeeded but cleanup failed"
    }
}

docker exec attendance-db rm -f $containerFile
