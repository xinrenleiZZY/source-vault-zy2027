$ErrorActionPreference = "Stop"

$Container = "jxspace-db"
$User = "jxspace"
$SourceDb = "hzx_manage"

$Targets = [ordered]@{
    "hzx_purchase" = @(
        "purchase_persons",
        "purchase_settings",
        "purchase_logs"
    )
    "hzx_product" = @(
        "schedule_rules",
        "person_settings",
        "reminder_logs",
        "reminder_records",
        "group_chats",
        "abnormal_reports"
    )
}

foreach ($db in $Targets.Keys) {
    $existsRaw = docker exec $Container psql -U $User -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'"
    $exists = if ($null -eq $existsRaw) { "" } else { ($existsRaw -join "").Trim() }
    if ($exists -ne "1") {
        Write-Host "Creating database $db"
        docker exec $Container psql -U $User -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $db"
    }

    $tables = ($Targets[$db] | ForEach-Object { "-t $_" }) -join " "
    $command = "pg_dump -U $User -d $SourceDb $tables --no-owner --no-privileges --clean --if-exists | psql -U $User -d $db -v ON_ERROR_STOP=1"
    Write-Host "Copying tables to $db"
    docker exec $Container sh -c $command
}

Write-Host "Verifying row counts"
docker exec $Container psql -U $User -d hzx_purchase -c "SELECT 'purchase_persons' AS table_name, count(*) FROM purchase_persons UNION ALL SELECT 'purchase_settings', count(*) FROM purchase_settings UNION ALL SELECT 'purchase_logs', count(*) FROM purchase_logs;"
docker exec $Container psql -U $User -d hzx_product -c "SELECT 'schedule_rules' AS table_name, count(*) FROM schedule_rules UNION ALL SELECT 'person_settings', count(*) FROM person_settings UNION ALL SELECT 'reminder_logs', count(*) FROM reminder_logs UNION ALL SELECT 'reminder_records', count(*) FROM reminder_records UNION ALL SELECT 'group_chats', count(*) FROM group_chats UNION ALL SELECT 'abnormal_reports', count(*) FROM abnormal_reports;"
