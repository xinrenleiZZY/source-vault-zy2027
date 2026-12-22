"""旧 SQLite 数据的一次性导入与宿主业务快照同步。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from psycopg2.extras import execute_values

from . import accounts, config, db, db_schema

_SYNC_LOCK = threading.RLock()
_LAST_SIGNATURES: dict[str, tuple[int, int]] = {}
_LAST_SYNC_ATS: dict[str, float] = {}
_LAST_TABLE_HASHES: dict[tuple[str, str], str] = {}
_LAST_TABLE_SYNC_ATS: dict[tuple[str, str], float] = {}
_LAST_TABLE_MAX_IDS: dict[tuple[str, str], int] = {}
_SAFE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SLOW_SYNC_TABLES = {"heartbeats"}
_APPEND_ONLY_INCREMENTAL_TABLES = {"heartbeats"}
# AI Gateway writes directly to PostgreSQL while host snapshots contain older
# Node-side traces. These tables are append-only audit data, so mirroring must
# upsert them without deleting records that are absent from a host snapshot.
APPEND_ONLY_BUSINESS_TABLES = {"ai_calls"}

SYSTEM_TABLES = (
    "settings",
    "customer_flags",
    "jobs",
    "flow_runs",
    "flow_steps",
    "audit",
    "logs",
    "campaign_params",
    "pricing_templates",
)


def _quote(name: str) -> str:
    if not _SAFE_IDENT.fullmatch(name):
        raise ValueError(f"非法数据库标识符：{name}")
    return f'"{name}"'


def _sqlite_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [str(row[1]) for row in conn.execute(f"PRAGMA table_info({_quote(table)})")]


def _pg_columns(conn, schema: str, table: str) -> set[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = %s AND table_name = %s",
        (schema, table),
    ).fetchall()
    return {str(row["column_name"]) for row in rows}


def _copy_api_table(
    source: sqlite3.Connection,
    target,
    table: str,
) -> int:
    src_cols = _sqlite_columns(source, table)
    if not src_cols:
        return 0
    dst_cols = _pg_columns(target, config.SYSTEM_DB_SCHEMA, table)
    cols = [name for name in src_cols if name in dst_cols]
    if not cols:
        return 0
    rows = source.execute(
        f"SELECT {', '.join(_quote(name) for name in cols)} FROM {_quote(table)}"
    ).fetchall()
    if not rows:
        return 0
    values = [
        tuple(str(value).replace("\x00", "") if isinstance(value, str) else value for value in row)
        for row in rows
    ]
    cursor = target.raw.cursor()
    execute_values(
        cursor,
        f"INSERT INTO {config.SYSTEM_DB_SCHEMA}.{_quote(table)} "
        f"({', '.join(_quote(name) for name in cols)}) VALUES %s "
        "ON CONFLICT DO NOTHING",
        values,
        page_size=500,
    )
    return len(values)


def import_api_once() -> dict[str, Any]:
    """把旧 api.db 导入 ops schema；跨进程只执行一次。"""
    if not db.enabled():
        return {"enabled": False, "imported": False}
    source_path = config.API_DB
    marker = "legacy-api-import-v1"
    with _SYNC_LOCK, db.connect_pg(config.SYSTEM_DB_SCHEMA) as target:
        db_schema.ensure_system_schema(target)
        exists = target.execute(
            "SELECT value FROM sync_state WHERE name = %s", (marker,)
        ).fetchone()
        if exists:
            return {"enabled": True, "imported": False, "tables": {}}
        counts: dict[str, int] = {}
        if source_path.is_file():
            source = sqlite3.connect(f"file:{source_path.as_posix()}?mode=ro", uri=True)
            source.row_factory = sqlite3.Row
            try:
                names = {
                    str(row[0])
                    for row in source.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                for table in SYSTEM_TABLES:
                    if table in names:
                        counts[table] = _copy_api_table(source, target, table)
            finally:
                source.close()
        values = json.dumps(
            {"source": str(source_path), "counts": counts},
            ensure_ascii=False,
        )
        target.execute(
            "INSERT INTO sync_state(name, value, updated_at) VALUES (%s,%s,%s) "
            "ON CONFLICT(name) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (marker, values, int(time.time() * 1000)),
        )
        # 显式保留旧库中的日志/审计/方案编号。
        for table in ("audit", "logs", "pricing_templates"):
            target.raw.cursor().execute(
                f"SELECT setval(pg_get_serial_sequence('{config.SYSTEM_DB_SCHEMA}.{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {config.SYSTEM_DB_SCHEMA}.{table}), 1), "
                f"EXISTS(SELECT 1 FROM {config.SYSTEM_DB_SCHEMA}.{table}))"
            )
        return {"enabled": True, "imported": True, "tables": counts}


_BUSINESS_TYPE_MAP = {
    "INTEGER": "BIGINT",
    "INT": "BIGINT",
    "REAL": "DOUBLE PRECISION",
    "FLOAT": "DOUBLE PRECISION",
    "DOUBLE": "DOUBLE PRECISION",
    "BLOB": "BYTEA",
    "TEXT": "TEXT",
}


def _pg_type(raw: str) -> str:
    upper = str(raw or "").upper()
    for key, value in _BUSINESS_TYPE_MAP.items():
        if key in upper:
            return value
    return "TEXT"


def _ensure_mirror_table(source: sqlite3.Connection, target, table: str) -> list[str]:
    info = list(source.execute(f"PRAGMA table_info({_quote(table)})"))
    if not info:
        return []
    target_cols = _pg_columns(target, config.BUSINESS_DB_SCHEMA, table)
    if not target_cols:
        defs = []
        pks = []
        for col in info:
            definition = f"{_quote(str(col[1]))} {_pg_type(str(col[2]))}"
            if bool(col[3]):
                definition += " NOT NULL"
            defs.append(definition)
            if int(col[5]):
                pks.append(_quote(str(col[1])))
        if pks:
            defs.append(f"PRIMARY KEY ({', '.join(pks)})")
        target.execute(
            f"CREATE TABLE {config.BUSINESS_DB_SCHEMA}.{_quote(table)} "
            f"({', '.join(defs)})"
        )
        target_cols = {str(col[1]) for col in info}
        target.execute(
            f"ALTER TABLE {config.BUSINESS_DB_SCHEMA}.{_quote(table)} "
            "ADD COLUMN account_id TEXT NOT NULL DEFAULT 'no1'"
        )
    else:
        for col in info:
            name = str(col[1])
            if name not in target_cols:
                target.execute(
                    f"ALTER TABLE {config.BUSINESS_DB_SCHEMA}.{_quote(table)} "
                    f"ADD COLUMN {_quote(name)} {_pg_type(str(col[2]))}"
                )
        if "account_id" not in target_cols:
            target.execute(
                f"ALTER TABLE {config.BUSINESS_DB_SCHEMA}.{_quote(table)} "
                "ADD COLUMN account_id TEXT NOT NULL DEFAULT 'no1'"
            )
    return [str(col[1]) for col in info]


def _sync_business_table(
    source: sqlite3.Connection,
    target,
    table: str,
    account_id: str,
    *,
    force: bool = False,
) -> int:
    info = list(source.execute(f"PRAGMA table_info({_quote(table)})"))
    cols = _ensure_mirror_table(source, target, table)
    if not cols:
        return 0
    target_cols = _pg_columns(target, config.BUSINESS_DB_SCHEMA, table)
    if not cols or "account_id" not in target_cols:
        return 0
    pks = db_schema._primary_key_columns(target, table)[1]
    table_key = (account_id, table)
    now_monotonic = time.monotonic()
    if not force:
        if (
            table in _SLOW_SYNC_TABLES
            and table_key in _LAST_TABLE_SYNC_ATS
            and now_monotonic - _LAST_TABLE_SYNC_ATS[table_key]
            < config.BUSINESS_SYNC_SLOW_TABLE_INTERVAL_SEC
        ):
            return -1
    incremental = (
        not force
        and table in _APPEND_ONLY_INCREMENTAL_TABLES
        and pks == ["id"]
        and table_key in _LAST_TABLE_MAX_IDS
    )
    row_args: tuple[Any, ...] = ()
    row_where = ""
    if incremental:
        row_where = ' WHERE "id" > ?'
        row_args = (_LAST_TABLE_MAX_IDS[table_key],)
    order_sql = (
        " ORDER BY " + ", ".join(_quote(name) for name in pks)
        if pks else ""
    )
    rows = source.execute(
        f"SELECT {', '.join(_quote(name) for name in cols)} "
        f"FROM {_quote(table)}{row_where}{order_sql}",
        row_args,
    ).fetchall()
    if incremental and not rows:
        _LAST_TABLE_SYNC_ATS[table_key] = now_monotonic
        return -1
    row_hash = ""
    if not incremental:
        digest = hashlib.sha256()
        digest.update(account_id.encode("utf-8"))
        digest.update(table.encode("utf-8"))
        for row in rows:
            digest.update(repr(tuple(row)).encode("utf-8", errors="replace"))
        row_hash = digest.hexdigest()
    if not force and not incremental:
        if _LAST_TABLE_HASHES.get(table_key) == row_hash:
            _LAST_TABLE_SYNC_ATS[table_key] = now_monotonic
            return -1
    stage = "_sync_" + re.sub(r"[^A-Za-z0-9_]", "_", table)
    target.execute(f"DROP TABLE IF EXISTS pg_temp.{_quote(stage)}")
    target.execute(
        f"CREATE TEMP TABLE {_quote(stage)} "
        f"(LIKE {config.BUSINESS_DB_SCHEMA}.{_quote(table)}) ON COMMIT DROP"
    )
    if rows:
        values = [
            (
                account_id,
                *tuple(
                    str(value).replace("\x00", "")
                    if isinstance(value, str) else value
                    for value in row
                ),
            )
            for row in rows
        ]
        execute_values(
            target.raw.cursor(),
            f"INSERT INTO {_quote(stage)} "
            f"(account_id, {', '.join(_quote(name) for name in cols)}) VALUES %s",
            values,
            page_size=1000,
        )
    col_sql = "account_id, " + ", ".join(_quote(name) for name in cols)
    if pks:
        updates = ", ".join(
            f"{_quote(name)} = EXCLUDED.{_quote(name)}"
            for name in cols if name not in pks
        )
        conflict = f"ON CONFLICT ({', '.join(_quote(name) for name in pks)})"
        if updates:
            changes = " OR ".join(
                f"t.{_quote(name)} IS DISTINCT FROM EXCLUDED.{_quote(name)}"
                for name in cols if name not in pks
            )
            conflict += f" DO UPDATE SET {updates}"
            if changes:
                conflict += f" WHERE {changes}"
        else:
            conflict += " DO NOTHING"
        target.execute(
            f"INSERT INTO {config.BUSINESS_DB_SCHEMA}.{_quote(table)} AS t "
            f"({col_sql}) "
            f"SELECT {col_sql} FROM {_quote(stage)} {conflict}"
        )
        key_match = " AND ".join(
            f"t.{_quote(name)} = s.{_quote(name)}" for name in pks
        )
        if table not in APPEND_ONLY_BUSINESS_TABLES and not incremental:
            target.execute(
                f"DELETE FROM {config.BUSINESS_DB_SCHEMA}.{_quote(table)} t "
                "WHERE t.account_id=%s AND NOT EXISTS "
                f"(SELECT 1 FROM {_quote(stage)} s WHERE {key_match})",
                (account_id,),
            )
    else:
        target.execute(
            f"DELETE FROM {config.BUSINESS_DB_SCHEMA}.{_quote(table)} "
            "WHERE account_id=%s",
            (account_id,),
        )
        target.execute(
            f"INSERT INTO {config.BUSINESS_DB_SCHEMA}.{_quote(table)} ({col_sql}) "
            f"SELECT {col_sql} FROM {_quote(stage)}"
        )
    if incremental:
        _LAST_TABLE_MAX_IDS[table_key] = max(
            int(row["id"]) for row in rows
        )
    else:
        _LAST_TABLE_HASHES[table_key] = row_hash
        if table in _APPEND_ONLY_INCREMENTAL_TABLES and pks == ["id"]:
            _LAST_TABLE_MAX_IDS[table_key] = max(
                (int(row["id"]) for row in rows), default=0,
            )
    _LAST_TABLE_SYNC_ATS[table_key] = now_monotonic
    return len(rows)


def _snapshot_signature(path: Path) -> tuple[int, int]:
    try:
        stat = path.stat()
        return (int(stat.st_size), int(stat.st_mtime_ns))
    except OSError:
        return (0, 0)


def sync_business_snapshot(
    force: bool = False,
    account_id: str = "",
    path: Path | None = None,
) -> dict[str, Any]:
    """将宿主 SQLite 快照同步到 PostgreSQL business schema。"""
    if not db.enabled():
        return {"enabled": False, "synced": False}
    account = accounts.get_account(account_id or accounts.default_account_id())
    snapshot_path = Path(path or account.snapshot_db)
    signature = _snapshot_signature(snapshot_path)
    if signature == (0, 0):
        return {
            "enabled": True,
            "synced": False,
            "account_id": account.id,
            "error": f"快照不存在：{snapshot_path}",
        }
    with _SYNC_LOCK:
        now = time.monotonic()
        if (
            not force
            and signature == _LAST_SIGNATURES.get(account.id)
            and now - _LAST_SYNC_ATS.get(account.id, 0.0)
            < config.BUSINESS_SYNC_INTERVAL_SEC
        ):
            return {
                "enabled": True,
                "synced": False,
                "unchanged": True,
                "account_id": account.id,
            }
        source = sqlite3.connect(
            f"file:{snapshot_path.as_posix()}?mode=ro", uri=True
        )
        source.row_factory = sqlite3.Row
        try:
            with db.connect_pg(config.BUSINESS_DB_SCHEMA) as target:
                ready = target.execute(
                    "SELECT to_regclass(%s) AS table_name",
                    (f"{config.BUSINESS_DB_SCHEMA}.events",),
                ).fetchone()
                if not ready or not ready.get("table_name"):
                    db_schema.ensure_business_schema(target)
                tables = [
                    str(row[0])
                    for row in source.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' "
                        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
                    ).fetchall()
                ]
                counts = {
                    table: _sync_business_table(
                        source, target, table, account.id, force=force,
                    )
                    for table in tables
                }
        finally:
            source.close()
        _LAST_SIGNATURES[account.id] = signature
        _LAST_SYNC_ATS[account.id] = now
        digest = hashlib.sha256(f"{signature}".encode("ascii")).hexdigest()[:20]
        return {
            "enabled": True,
            "synced": True,
            "account_id": account.id,
            "digest": digest,
            "tables": counts,
            "at": int(time.time() * 1000),
        }


def snapshot_signature(account_id: str = "") -> tuple[int, int]:
    account = accounts.get_account(account_id or accounts.default_account_id())
    return _snapshot_signature(account.snapshot_db)


def reset_runtime_state() -> None:
    """测试辅助：下一次调用会重新同步。"""
    _LAST_SIGNATURES.clear()
    _LAST_SYNC_ATS.clear()
    _LAST_TABLE_HASHES.clear()
    _LAST_TABLE_SYNC_ATS.clear()
    _LAST_TABLE_MAX_IDS.clear()
