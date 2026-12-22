"""One-off tool: copy business history from an old UPC-realtime instance into this database.

The old host (e.g. 192.168.0.193) only exposes port 7640, so its PostgreSQL volume cannot be
reached directly. This script reads the old instance through its read-only web API
(/api/ui/passes, /api/ui/audits, /api/ui/usage, /api/ui/syncs, /api/v1/import-errors) and
REPLACES the matching tables here, keeping the original ids and timestamps so that
cross references (e.g. usage_records.detail.sync_run_id) stay consistent.

Run it inside the app container, which already has httpx + asyncpg:

    docker compose stop app
    Get-Content .\\tools\\migrate_history.py -Raw | docker compose exec -T app python - `
        --old http://192.168.0.193:7640 --dsn postgresql://upc:upc@db:5432/upc
    docker compose start app

upc_items is intentionally not touched: it is re-synced live from 领星 and stays current.
Use --dry-run to only fetch and report what the old instance holds.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from datetime import datetime

import asyncpg
import httpx

# target table -> how to read it from the old instance and how to write it here
TABLES: dict[str, dict] = {
    "sync_runs": {
        "path": "/api/ui/syncs",
        "columns": [
            "id", "reason", "started_at", "finished_at",
            "status", "fetched", "changed", "error",
        ],
        "timestamps": ["started_at", "finished_at"],
        "jsonb": [],
        "uuids": [],
    },
    "usage_records": {
        "path": "/api/ui/usage",
        "columns": [
            "id", "event_type", "asin", "upc", "source",
            "remark_prev", "remark_new", "is_used_prev", "is_used_new",
            "detail", "created_at",
        ],
        "timestamps": ["created_at"],
        "jsonb": ["detail"],
        "uuids": [],
    },
    "allocation_passes": {
        "path": "/api/ui/passes",
        "columns": [
            "id", "pass_token", "asin", "upc", "status",
            "expires_at", "allocated_at", "confirmed_at", "fail_reason", "audit_payload",
        ],
        "timestamps": ["expires_at", "allocated_at", "confirmed_at"],
        "jsonb": ["audit_payload"],
        "uuids": ["pass_token"],
    },
    "audit_records": {
        "path": "/api/ui/audits",
        "columns": [
            "id", "audit_token", "pass_token", "asin", "upc", "result",
            "reasons", "request_payload", "verified", "certificate", "created_at",
        ],
        "timestamps": ["created_at"],
        "jsonb": ["reasons", "request_payload", "verified", "certificate"],
        "uuids": ["audit_token", "pass_token"],
    },
    "import_error_records": {
        "path": "/api/v1/import-errors",
        "columns": [
            "id", "request_id", "code", "msg", "file_url", "succ_num", "fail_num",
            "asin", "fnsku", "gtin", "msku", "err_msg", "row_no", "created_at",
        ],
        "timestamps": ["created_at"],
        "jsonb": [],
        "uuids": [],
    },
}


async def fetch_all(client: httpx.AsyncClient, base: str, path: str, page_size: int = 200) -> list[dict]:
    rows: list[dict] = []
    page = 1
    while True:
        resp = await client.get(
            base + path, params={"page": page, "page_size": page_size}, timeout=120.0
        )
        resp.raise_for_status()
        data = (resp.json() or {}).get("data") or {}
        batch = data.get("items") or []
        total = data.get("total")
        rows.extend(batch)
        print(f"    {path} page {page}: +{len(batch)}  (fetched {len(rows)}/{total})", flush=True)
        if not batch or len(batch) < page_size:
            break
        if total is not None and len(rows) >= int(total):
            break
        page += 1
    return rows


def coerce(col: str, value, spec: dict):
    if value is None:
        return None
    if col in spec["timestamps"] and isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    if col in spec["uuids"] and not isinstance(value, uuid.UUID):
        return uuid.UUID(str(value))
    if col in spec["jsonb"] and not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return value


async def import_table(conn: asyncpg.Connection, table: str, spec: dict, rows: list[dict]) -> int:
    if not rows:
        print(f"  {table}: old instance returned 0 rows, skipped")
        return 0
    columns = spec["columns"]
    placeholders = [
        (f"${i}::jsonb" if col in spec["jsonb"] else f"${i}")
        for i, col in enumerate(columns, start=1)
    ]
    insert_sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(placeholders)})"
    payload = [[coerce(col, row.get(col), spec) for col in columns] for row in rows]

    await conn.execute(f"DELETE FROM {table}")
    await conn.executemany(insert_sql, payload)

    seq = await conn.fetchval("SELECT pg_get_serial_sequence($1, 'id')", table)
    if seq:
        await conn.execute(
            f"SELECT setval($1, COALESCE((SELECT max(id) FROM {table}), 1), true)", seq
        )
    print(f"  {table}: replaced with {len(payload)} rows")
    return len(payload)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Copy UPC history from an old instance")
    parser.add_argument("--old", required=True, help="old instance base url, e.g. http://192.168.0.193:7640")
    parser.add_argument("--dsn", required=True, help="target database url, e.g. postgresql://upc:upc@db:5432/upc")
    parser.add_argument("--tables", default="", help="comma separated subset, default all")
    parser.add_argument("--dry-run", action="store_true", help="only fetch and report")
    args = parser.parse_args()

    base = args.old.rstrip("/")
    wanted = [t.strip() for t in args.tables.split(",") if t.strip()] or list(TABLES)

    async with httpx.AsyncClient() as client:
        summary = await client.get(base + "/api/ui/summary", timeout=60.0)
        print("[old instance] /api/ui/summary:", summary.text.strip(), flush=True)

        fetched: dict[str, list[dict]] = {}
        for table in wanted:
            spec = TABLES[table]
            print(f"[fetch] {table} <- {spec['path']}", flush=True)
            fetched[table] = await fetch_all(client, base, spec["path"])

        if args.dry_run:
            for table, rows in fetched.items():
                print(f"[dry-run] {table}: {len(rows)} rows available")
            return 0

        conn = await asyncpg.connect(args.dsn)
        try:
            async with conn.transaction():
                for table in wanted:
                    await import_table(conn, table, TABLES[table], fetched[table])
            print("[verify] target table counts:")
            for table in wanted:
                n = await conn.fetchval(f"SELECT count(*) FROM {table}")
                print(f"  {table}: {n}")
        finally:
            await conn.close()

    print("[done] business history migrated")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
