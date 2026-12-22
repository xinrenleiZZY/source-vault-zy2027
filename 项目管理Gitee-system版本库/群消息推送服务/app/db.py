"""SQLite 存储层：记录每一次群消息推送，供前端"发送记录"页与审计使用。"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from app.config import settings

SCHEMA_TABLES = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS send_batches (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_no         TEXT UNIQUE,
    run_id           TEXT,
    service_key      TEXT DEFAULT 'shop-performance',
    service_name     TEXT DEFAULT '店铺绩效群消息推送服务',
    title            TEXT,
    channel          TEXT,
    mode             TEXT,
    target           TEXT,
    target_name      TEXT,
    source           TEXT,
    status           TEXT,
    error            TEXT,
    message_id       TEXT,
    row_count        INTEGER DEFAULT 0,
    account_count    INTEGER DEFAULT 0,
    operator_count   INTEGER DEFAULT 0,
    fee_total        REAL    DEFAULT 0,
    outstanding_total INTEGER DEFAULT 0,
    severity_high    INTEGER DEFAULT 0,
    severity_warn    INTEGER DEFAULT 0,
    severity_good    INTEGER DEFAULT 0,
    severity_unknown INTEGER DEFAULT 0,
    only_issues      INTEGER DEFAULT 0,
    message_preview  TEXT,
    payload_json     TEXT,
    response_json    TEXT,
    elapsed_ms       INTEGER DEFAULT 0,
    created_at       TEXT
);

CREATE TABLE IF NOT EXISTS robots (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT NOT NULL,
    app_id            TEXT DEFAULT '',
    app_secret_enc    TEXT DEFAULT '',
    webhook_url_enc   TEXT DEFAULT '',
    channel           TEXT DEFAULT 'auto',
    inherit_env       INTEGER DEFAULT 0,
    enabled           INTEGER DEFAULT 1,
    created_at        TEXT,
    updated_at        TEXT
);

CREATE TABLE IF NOT EXISTS push_services (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    service_key       TEXT NOT NULL UNIQUE,
    name              TEXT NOT NULL,
    description       TEXT DEFAULT '',
    implementation    TEXT NOT NULL,
    bot_id            INTEGER,
    default_chat_id   TEXT DEFAULT '',
    groups_json       TEXT DEFAULT '[]',
    config_json       TEXT DEFAULT '{}',
    enabled           INTEGER DEFAULT 1,
    created_at        TEXT,
    updated_at        TEXT
);

CREATE TABLE IF NOT EXISTS personnel (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    robot_id          INTEGER NOT NULL,
    name              TEXT NOT NULL,
    user_id           TEXT NOT NULL,
    aliases_json      TEXT DEFAULT '[]',
    enabled           INTEGER DEFAULT 1,
    created_at        TEXT,
    updated_at        TEXT,
    UNIQUE (robot_id, name)
);
"""

SCHEMA_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_send_batches_created
    ON send_batches (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_send_batches_status
    ON send_batches (status);
CREATE INDEX IF NOT EXISTS idx_send_batches_run_id
    ON send_batches (run_id);
CREATE INDEX IF NOT EXISTS idx_send_batches_service
    ON send_batches (service_key);
CREATE INDEX IF NOT EXISTS idx_personnel_robot
    ON personnel (robot_id);
"""

# 完整结构（新库一次性建全）；老库升级路径见 init_schema()，必须"建表 → 补列 → 建索引"
SCHEMA = SCHEMA_TABLES + SCHEMA_INDEXES

# 已有库需要补齐的增量列（列名 -> 列定义），保证老库升级不丢数据
_INCREMENTAL_COLUMNS: Dict[str, str] = {
    "run_id": "TEXT",
    "service_key": "TEXT DEFAULT 'shop-performance'",
    "service_name": "TEXT DEFAULT '店铺绩效群消息推送服务'",
}

_write_lock = threading.RLock()
_db_path: Optional[str] = None


def db_path() -> str:
    global _db_path
    if _db_path is None:
        _db_path = str(settings.db_path)
    return _db_path


def connect() -> sqlite3.Connection:
    path = db_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_schema() -> None:
    """建表 → 补齐老库缺失列 → 建索引（顺序不可颠倒）。

    老库（v1.0.0，无 `run_id` 列）若先建索引，SQLite 会直接报
    `no such column: run_id` 导致服务启动失败，因此索引必须放在补列之后。
    """
    with _write_lock:
        conn = connect()
        try:
            conn.executescript(SCHEMA_TABLES)
            _ensure_columns(conn)
            conn.executescript(SCHEMA_INDEXES)
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                ("schema_version", "3"),
            )
            conn.commit()
        finally:
            conn.close()


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """幂等补齐缺失列：老库升级到新结构时不丢数据。"""
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(send_batches)")}
    for name, definition in _INCREMENTAL_COLUMNS.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE send_batches ADD COLUMN {name} {definition}")


@contextmanager
def transaction():
    with _write_lock:
        conn = connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def execute(sql: str, params: Iterable[Any] = ()) -> int:
    with transaction() as conn:
        cur = conn.execute(sql, tuple(params))
        return cur.lastrowid or 0


def fetchone(sql: str, params: Iterable[Any] = ()) -> Optional[sqlite3.Row]:
    conn = connect()
    try:
        return conn.execute(sql, tuple(params)).fetchone()
    finally:
        conn.close()


def fetchall(sql: str, params: Iterable[Any] = ()) -> List[sqlite3.Row]:
    conn = connect()
    try:
        return conn.execute(sql, tuple(params)).fetchall()
    finally:
        conn.close()


def insert_batch(record: Dict[str, Any]) -> int:
    """写入一条推送记录，返回自增 id"""
    fields = [
        "batch_no",
        "run_id",
        "service_key",
        "service_name",
        "title",
        "channel",
        "mode",
        "target",
        "target_name",
        "source",
        "status",
        "error",
        "message_id",
        "row_count",
        "account_count",
        "operator_count",
        "fee_total",
        "outstanding_total",
        "severity_high",
        "severity_warn",
        "severity_good",
        "severity_unknown",
        "only_issues",
        "message_preview",
        "payload_json",
        "response_json",
        "elapsed_ms",
        "created_at",
    ]
    values: List[Any] = []
    for field in fields:
        value = record.get(field)
        if field in ("payload_json", "response_json") and value is not None:
            value = json.dumps(value, ensure_ascii=False)
        if field == "only_issues":
            value = 1 if value else 0
        values.append(value)
    sql = (
        f"INSERT INTO send_batches ({', '.join(fields)}) "
        f"VALUES ({', '.join(['?'] * len(fields))})"
    )
    return execute(sql, values)


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {key: row[key] for key in row.keys()}
