param(
    [string]$Time = "02:30"
)

$ErrorActionPreference = "Stop"

$backupScript = (Resolve-Path (Join-Path $PSScriptRoot "backup.ps1")).Path
$taskName = "attendance-db-backup"
$arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$backupScript`""

$action = New-ScheduledTaskAction `
    -Execute "PowerShell.exe" `
    -Argument $arguments
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$principal = New-ScheduledTaskPrincipal `
    -UserId "SYSTEM" `
    -LogonType ServiceAccount `
    -RunLevel Highest

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Description "Daily backup for the HR attendance PostgreSQL database" `
    -Force | Out-Null

"installed_task=$taskName time=$Time"
