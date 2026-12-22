#!/bin/sh
set -eu

mkdir -p "${BACKUP_DIR:-/backups}"

run_database_backup() {
    label="$1"
    database="$2"
    user="$3"
    password="$4"

    stamp="$(date -u +%Y%m%d_%H%M%S)"
    target="${BACKUP_DIR:-/backups}/local_${label}_${stamp}.dump"
    tmp="${target}.partial"

    echo "[$(date -u +%FT%TZ)] starting local ${label} backup to ${target}"
    if PGPASSWORD="$password" pg_dump \
        -h "${LOCAL_DB_HOST:-local-db}" \
        -p "${LOCAL_DB_PORT:-5432}" \
        -U "$user" \
        -d "$database" \
        -Fc --no-owner --no-privileges \
        -f "$tmp"; then
        pg_restore -l "$tmp" >/dev/null
        mv "$tmp" "$target"
        sha256sum "$target" > "${target}.sha256"
        echo "[$(date -u +%FT%TZ)] local ${label} backup complete: ${target}"
        return 0
    fi

    rm -f "$tmp"
    echo "[$(date -u +%FT%TZ)] local ${label} backup failed" >&2
    return 1
}

run_backup() {
    flow_ok=0
    file_ok=0
    run_database_backup flow flow_db flow_svc_rw "${FLOW_DB_PASSWORD:?FLOW_DB_PASSWORD missing}" && flow_ok=1
    run_database_backup file file_db file_svc_rw "${FILE_DB_PASSWORD:?FILE_DB_PASSWORD missing}" && file_ok=1

    if [ "$flow_ok" -eq 1 ] && [ "$file_ok" -eq 1 ]; then
        printf '%s\n' "$(date -u +%FT%TZ)" > "${BACKUP_DIR:-/backups}/last_success"
        echo "[$(date -u +%FT%TZ)] local backups complete"
        status=0
    else
        echo "[$(date -u +%FT%TZ)] one or more local backups failed" >&2
        status=1
    fi

    find "${BACKUP_DIR:-/backups}" -maxdepth 1 -type f \
        \( -name 'local_*.dump' -o -name 'local_*.dump.sha256' \) \
        -mtime "+${BACKUP_RETAIN_DAYS:-30}" -delete
    return "$status"
}

while true; do
    run_backup || true
    sleep "${BACKUP_INTERVAL_SECONDS:-86400}"
done
