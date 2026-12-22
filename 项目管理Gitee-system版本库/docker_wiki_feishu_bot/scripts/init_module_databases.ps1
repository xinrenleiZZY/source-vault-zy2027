$ErrorActionPreference = "Stop"

$Container = "jxspace-db"
$User = "jxspace"

foreach ($db in @("hzx_purchase", "hzx_product")) {
    $existsRaw = docker exec $Container psql -U $User -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'"
    $exists = if ($null -eq $existsRaw) { "" } else { ($existsRaw -join "").Trim() }
    if ($exists -ne "1") {
        Write-Host "Creating database $db"
        docker exec $Container psql -U $User -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $db"
    } else {
        Write-Host "Database $db already exists"
    }
}
