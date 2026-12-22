$ErrorActionPreference = "Stop"

$Container = "jxspace-db"
$User = "jxspace"
$TargetDb = "hzx_manage"

$Sources = [ordered]@{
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

foreach ($db in $Sources.Keys) {
    $tables = ($Sources[$db] | ForEach-Object { "-t $_" }) -join " "
    $command = "pg_dump -U $User -d $db $tables --no-owner --no-privileges --clean --if-exists | psql -U $User -d $TargetDb -v ON_ERROR_STOP=1"
    Write-Host "Copying $db tables back to $TargetDb"
    docker exec $Container sh -c $command
}
