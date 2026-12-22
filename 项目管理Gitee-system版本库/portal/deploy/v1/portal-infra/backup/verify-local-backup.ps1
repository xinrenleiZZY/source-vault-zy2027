param(
    [string]$FlowDump = "",
    [string]$FileDump = "",
    [string]$Container = "portal-v1-local-db"
)

$ErrorActionPreference = "Stop"
$backupRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..\backups\v1")
if (-not $FlowDump) {
    $FlowDump = (Get-ChildItem -LiteralPath $backupRoot -Filter "local_flow_*.dump" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1).FullName
}
if (-not $FileDump) {
    $FileDump = (Get-ChildItem -LiteralPath $backupRoot -Filter "local_file_*.dump" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1).FullName
}
if (-not $FlowDump -or -not (Test-Path -LiteralPath $FlowDump)) {
    throw "没有可用的 flow 备份"
}
if (-not $FileDump -or -not (Test-Path -LiteralPath $FileDump)) {
    throw "没有可用的 file 备份"
}

docker cp $FlowDump "${Container}:/tmp/flow_verify.dump"
docker cp $FileDump "${Container}:/tmp/file_verify.dump"

@'
set -eu
export PGPASSWORD="$POSTGRES_PASSWORD"
dropdb -h 127.0.0.1 -U "$POSTGRES_USER" --if-exists portal_backup_verify_flow
dropdb -h 127.0.0.1 -U "$POSTGRES_USER" --if-exists portal_backup_verify_file
createdb -h 127.0.0.1 -U "$POSTGRES_USER" -O flow_svc_rw portal_backup_verify_flow
createdb -h 127.0.0.1 -U "$POSTGRES_USER" -O file_svc_rw portal_backup_verify_file
PGPASSWORD="$FLOW_DB_PASSWORD" pg_restore -h 127.0.0.1 -U flow_svc_rw -d portal_backup_verify_flow --no-owner --no-privileges /tmp/flow_verify.dump
PGPASSWORD="$FILE_DB_PASSWORD" pg_restore -h 127.0.0.1 -U file_svc_rw -d portal_backup_verify_file --no-owner --no-privileges /tmp/file_verify.dump
flow_count=$(PGPASSWORD="$FLOW_DB_PASSWORD" psql -h 127.0.0.1 -U flow_svc_rw -d portal_backup_verify_flow -Atc "select count(*) from information_schema.tables where table_schema='public'")
file_count=$(PGPASSWORD="$FILE_DB_PASSWORD" psql -h 127.0.0.1 -U file_svc_rw -d portal_backup_verify_file -Atc "select count(*) from information_schema.tables where table_schema='public'")
echo "flow_restore_tables=$flow_count"
echo "file_restore_tables=$file_count"
dropdb -h 127.0.0.1 -U "$POSTGRES_USER" portal_backup_verify_flow
dropdb -h 127.0.0.1 -U "$POSTGRES_USER" portal_backup_verify_file
rm -f /tmp/flow_verify.dump /tmp/file_verify.dump
'@ | docker exec -i $Container sh -s
