"""数据库访问层（图片上传监控系统）

表结构总览：
  meta                 系统元信息（首次取数时间、调度状态等）
  settings             界面可改的运行参数（优先级高于 .env）
  poll_runs            每次取数运行记录
  publish_records      领星上传队列快照（按 queue_unique_id 唯一）
  record_status_history 状态变化历史（仅在状态/结果变化时追加）
  follow_sessions      跟进会话（按 ASIN，同一 ASIN 同时只有一个 active）
  follow_events        跟进事件日志
  feishu_messages      飞书消息发送日志
生产环境使用 PostgreSQL；SQLite 保留用于本地自测和迁移回滚。
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator, Optional
from urllib.parse import urlsplit

from app.config import settings
from app.config import now_iso

_write_lock = threading.RLock()
_pg_pool_lock = threading.Lock()
_pg_pool = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS poll_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger_name  TEXT NOT NULL DEFAULT 'schedule',
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    status        TEXT NOT NULL DEFAULT 'running',
    window_start  TEXT,
    window_end    TEXT,
    http_requests INTEGER NOT NULL DEFAULT 0,
    api_total     INTEGER NOT NULL DEFAULT 0,
    fetched       INTEGER NOT NULL DEFAULT 0,
    inserted      INTEGER NOT NULL DEFAULT 0,
    updated       INTEGER NOT NULL DEFAULT 0,
    changed       INTEGER NOT NULL DEFAULT 0,
    processing    INTEGER NOT NULL DEFAULT 0,
    success       INTEGER NOT NULL DEFAULT 0,
    failed        INTEGER NOT NULL DEFAULT 0,
    error         TEXT,
    detail        TEXT
);
CREATE INDEX IF NOT EXISTS idx_poll_runs_started ON poll_runs (started_at DESC);

CREATE TABLE IF NOT EXISTS publish_records (
    queue_unique_id  TEXT PRIMARY KEY,
    parent_asin      TEXT NOT NULL DEFAULT '',
    child_asin       TEXT NOT NULL DEFAULT '',
    msku             TEXT NOT NULL DEFAULT '',
    fnsku            TEXT NOT NULL DEFAULT '',
    item_name        TEXT NOT NULL DEFAULT '',
    store_name       TEXT NOT NULL DEFAULT '',
    country_name     TEXT NOT NULL DEFAULT '',
    marketplace_id   TEXT NOT NULL DEFAULT '',
    queue_type       INTEGER,
    queue_type_name  TEXT NOT NULL DEFAULT '',
    status           INTEGER,
    status_name      TEXT NOT NULL DEFAULT '',
    status_text      TEXT NOT NULL DEFAULT '',
    failure_reason   TEXT NOT NULL DEFAULT '',
    user_name        TEXT NOT NULL DEFAULT '',
    operate_time     TEXT,
    finish_time      TEXT,
    asin_url         TEXT NOT NULL DEFAULT '',
    main_image_url   TEXT NOT NULL DEFAULT '',
    is_archive       INTEGER NOT NULL DEFAULT 0,
    revision         TEXT NOT NULL DEFAULT '',
    raw_json         TEXT NOT NULL DEFAULT '',
    first_seen_at    TEXT NOT NULL,
    last_seen_at     TEXT NOT NULL,
    status_changed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_records_parent_asin ON publish_records (parent_asin);
CREATE INDEX IF NOT EXISTS idx_records_status ON publish_records (status);
CREATE INDEX IF NOT EXISTS idx_records_operate ON publish_records (operate_time);
CREATE INDEX IF NOT EXISTS idx_records_last_seen ON publish_records (last_seen_at DESC);

CREATE TABLE IF NOT EXISTS record_status_history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    queue_unique_id  TEXT NOT NULL,
    parent_asin      TEXT NOT NULL DEFAULT '',
    child_asin       TEXT NOT NULL DEFAULT '',
    status           INTEGER,
    status_name      TEXT NOT NULL DEFAULT '',
    status_text      TEXT NOT NULL DEFAULT '',
    failure_reason   TEXT NOT NULL DEFAULT '',
    operate_time     TEXT,
    finish_time      TEXT,
    change_kind      TEXT NOT NULL DEFAULT 'status_change',
    observed_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_asin ON record_status_history (parent_asin, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_queue ON record_status_history (queue_unique_id);

CREATE TABLE IF NOT EXISTS follow_sessions (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_asin           TEXT NOT NULL,
    source                TEXT NOT NULL DEFAULT 'api_request',
    state                 TEXT NOT NULL DEFAULT 'active',
    owner                 TEXT NOT NULL DEFAULT '',
    request_ts            TEXT,
    request_payload       TEXT NOT NULL DEFAULT '',
    attempts              INTEGER NOT NULL DEFAULT 0,
    max_attempts          INTEGER NOT NULL DEFAULT 5,
    round_started_at      TEXT,
    round_deadline_at     TEXT,
    next_tick_at          TEXT,
    last_tick_at          TEXT,
    baseline_revision     TEXT,
    baseline_observed_at  TEXT,
    action_revision       TEXT DEFAULT '',
    last_revision         TEXT,
    last_observed_at      TEXT,
    last_status           INTEGER,
    last_status_name      TEXT NOT NULL DEFAULT '',
    last_status_text      TEXT NOT NULL DEFAULT '',
    last_failure_reason   TEXT NOT NULL DEFAULT '',
    observed_since_round  INTEGER NOT NULL DEFAULT 0,
    notify_on_failure     INTEGER NOT NULL DEFAULT 1,
    messages_sent         INTEGER NOT NULL DEFAULT 0,
    opened_at             TEXT NOT NULL,
    success_at            TEXT,
    closed_at             TEXT,
    close_reason          TEXT NOT NULL DEFAULT '',
    notes                 TEXT NOT NULL DEFAULT '',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_state ON follow_sessions (state, next_tick_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_active_asin
    ON follow_sessions (parent_asin) WHERE state = 'active';

CREATE TABLE IF NOT EXISTS follow_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    parent_asin TEXT NOT NULL DEFAULT '',
    event      TEXT NOT NULL,
    detail     TEXT NOT NULL DEFAULT '',
    actor      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_session ON follow_events (session_id, id DESC);

CREATE TABLE IF NOT EXISTS feishu_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL DEFAULT 'text',
    parent_asin TEXT NOT NULL DEFAULT '',
    session_id  INTEGER,
    targets     TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL DEFAULT '',
    ok          INTEGER NOT NULL DEFAULT 0,
    error       TEXT NOT NULL DEFAULT '',
    dedupe_key  TEXT NOT NULL DEFAULT '',
    retried_at  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feishu_created ON feishu_messages (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_feishu_asin ON feishu_messages (parent_asin, kind, created_at DESC);
"""


POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS poll_runs (
    id            BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    trigger_name  TEXT NOT NULL DEFAULT 'schedule',
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    status        TEXT NOT NULL DEFAULT 'running',
    window_start  TEXT,
    window_end    TEXT,
    http_requests INTEGER NOT NULL DEFAULT 0,
    api_total     INTEGER NOT NULL DEFAULT 0,
    fetched       INTEGER NOT NULL DEFAULT 0,
    inserted      INTEGER NOT NULL DEFAULT 0,
    updated       INTEGER NOT NULL DEFAULT 0,
    changed       INTEGER NOT NULL DEFAULT 0,
    processing    INTEGER NOT NULL DEFAULT 0,
    success       INTEGER NOT NULL DEFAULT 0,
    failed        INTEGER NOT NULL DEFAULT 0,
    error         TEXT,
    detail        TEXT
);
CREATE INDEX IF NOT EXISTS idx_poll_runs_started
    ON poll_runs (started_at DESC);

CREATE TABLE IF NOT EXISTS publish_records (
    queue_unique_id   TEXT PRIMARY KEY,
    parent_asin       TEXT NOT NULL DEFAULT '',
    child_asin        TEXT NOT NULL DEFAULT '',
    msku              TEXT NOT NULL DEFAULT '',
    fnsku             TEXT NOT NULL DEFAULT '',
    item_name         TEXT NOT NULL DEFAULT '',
    store_name        TEXT NOT NULL DEFAULT '',
    country_name      TEXT NOT NULL DEFAULT '',
    marketplace_id    TEXT NOT NULL DEFAULT '',
    queue_type        INTEGER,
    queue_type_name   TEXT NOT NULL DEFAULT '',
    status            INTEGER,
    status_name       TEXT NOT NULL DEFAULT '',
    status_text       TEXT NOT NULL DEFAULT '',
    failure_reason    TEXT NOT NULL DEFAULT '',
    user_name         TEXT NOT NULL DEFAULT '',
    operate_time      TEXT,
    finish_time       TEXT,
    asin_url          TEXT NOT NULL DEFAULT '',
    main_image_url    TEXT NOT NULL DEFAULT '',
    is_archive        INTEGER NOT NULL DEFAULT 0,
    revision          TEXT NOT NULL DEFAULT '',
    raw_json          TEXT NOT NULL DEFAULT '',
    first_seen_at     TEXT NOT NULL,
    last_seen_at      TEXT NOT NULL,
    status_changed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_records_parent_asin
    ON publish_records (parent_asin);
CREATE INDEX IF NOT EXISTS idx_records_status
    ON publish_records (status);
CREATE INDEX IF NOT EXISTS idx_records_operate
    ON publish_records (operate_time);
CREATE INDEX IF NOT EXISTS idx_records_last_seen
    ON publish_records (last_seen_at DESC);

CREATE TABLE IF NOT EXISTS record_status_history (
    id               BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    queue_unique_id  TEXT NOT NULL,
    parent_asin      TEXT NOT NULL DEFAULT '',
    child_asin       TEXT NOT NULL DEFAULT '',
    status           INTEGER,
    status_name      TEXT NOT NULL DEFAULT '',
    status_text      TEXT NOT NULL DEFAULT '',
    failure_reason   TEXT NOT NULL DEFAULT '',
    operate_time     TEXT,
    finish_time      TEXT,
    change_kind      TEXT NOT NULL DEFAULT 'status_change',
    observed_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_asin
    ON record_status_history (parent_asin, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_queue
    ON record_status_history (queue_unique_id);

CREATE TABLE IF NOT EXISTS follow_sessions (
    id                    BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    parent_asin           TEXT NOT NULL,
    source                TEXT NOT NULL DEFAULT 'api_request',
    state                 TEXT NOT NULL DEFAULT 'active',
    owner                 TEXT NOT NULL DEFAULT '',
    request_ts            TEXT,
    request_payload       TEXT NOT NULL DEFAULT '',
    attempts              INTEGER NOT NULL DEFAULT 0,
    max_attempts          INTEGER NOT NULL DEFAULT 5,
    round_started_at      TEXT,
    round_deadline_at     TEXT,
    next_tick_at          TEXT,
    last_tick_at          TEXT,
    baseline_revision     TEXT,
    baseline_observed_at  TEXT,
    action_revision       TEXT DEFAULT '',
    last_revision         TEXT,
    last_observed_at      TEXT,
    last_status           INTEGER,
    last_status_name      TEXT NOT NULL DEFAULT '',
    last_status_text      TEXT NOT NULL DEFAULT '',
    last_failure_reason   TEXT NOT NULL DEFAULT '',
    observed_since_round  INTEGER NOT NULL DEFAULT 0,
    notify_on_failure     INTEGER NOT NULL DEFAULT 1,
    messages_sent         INTEGER NOT NULL DEFAULT 0,
    opened_at             TEXT NOT NULL,
    success_at            TEXT,
    closed_at             TEXT,
    close_reason          TEXT NOT NULL DEFAULT '',
    notes                 TEXT NOT NULL DEFAULT '',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_state
    ON follow_sessions (state, next_tick_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_active_asin
    ON follow_sessions (parent_asin) WHERE state = 'active';

CREATE TABLE IF NOT EXISTS follow_events (
    id          BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    session_id  BIGINT,
    parent_asin TEXT NOT NULL DEFAULT '',
    event       TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    actor       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_session
    ON follow_events (session_id, id DESC);

CREATE TABLE IF NOT EXISTS feishu_messages (
    id          BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    kind        TEXT NOT NULL DEFAULT 'text',
    parent_asin TEXT NOT NULL DEFAULT '',
    session_id  BIGINT,
    targets     TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL DEFAULT '',
    ok          INTEGER NOT NULL DEFAULT 0,
    error       TEXT NOT NULL DEFAULT '',
    dedupe_key  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    retried_at  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_feishu_created
    ON feishu_messages (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_feishu_asin
    ON feishu_messages (parent_asin, kind, created_at DESC);
"""


_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DIALECTS = {"postgresql", "sqlite"}


def dialect() -> str:
    value = (settings.db_engine or "").strip().lower()
    if value not in _DIALECTS:
        raise RuntimeError(
            f"不支持的 DB_ENGINE={value!r}，仅支持 postgresql 或 sqlite"
        )
    return value


def _pg_sql(sql: str) -> str:
    """把应用统一使用的 ? 占位符转换为 psycopg 的 %s。

    同时转义 SQL 中的普通百分号；参数值中的 % 不受影响，仍按原值绑定。
    """
    return str(sql).replace("%", "%%").replace("?", "%s")


def _quote_identifier(name: str) -> str:
    if not _IDENTIFIER_RE.fullmatch(name or ""):
        raise RuntimeError(f"POSTGRES_SCHEMA 不合法：{name!r}")
    return f'"{name}"'


class DatabaseConnection:
    """统一包装 SQLite / PostgreSQL 连接及 SQL 占位符。"""

    def __init__(self, raw, database_dialect: str, pool=None):
        self.raw = raw
        self.dialect = database_dialect
        self.pool = pool

    def execute(self, sql: str, params=()):
        if self.dialect == "postgresql":
            return self.raw.execute(_pg_sql(sql), params)
        return self.raw.execute(sql, params)

    def executescript(self, script: str) -> None:
        if self.dialect == "sqlite":
            self.raw.executescript(script)
            return
        for statement in _split_sql_script(script):
            self.execute(statement)

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        if self.pool is not None:
            try:
                self.raw.rollback()
            except Exception:
                pass
            self.pool.putconn(self.raw)
            return
        self.raw.close()


def _split_sql_script(script: str) -> Iterator[str]:
    """拆分仅包含普通 DDL 的脚本；本项目的 PostgreSQL schema 不含函数体。"""
    buffer = []
    in_single = False
    in_double = False
    for char in script:
        if char == "'" and not in_double:
            in_single = not in_single
        elif char == '"' and not in_single:
            in_double = not in_double
        if char == ";" and not in_single and not in_double:
            statement = "".join(buffer).strip()
            if statement:
                yield statement
            buffer = []
        else:
            buffer.append(char)
    tail = "".join(buffer).strip()
    if tail:
        yield tail


def _get_postgres_pool():
    try:
        import psycopg
        from psycopg.conninfo import make_conninfo
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
    except ImportError as exc:  # pragma: no cover - container 构建时安装
        raise RuntimeError(
            "PostgreSQL 驱动未安装，请先安装 requirements.txt 中的 "
            "psycopg[binary] 和 psycopg_pool"
        ) from exc

    global _pg_pool
    with _pg_pool_lock:
        if _pg_pool is not None:
            return _pg_pool

        kwargs = {
            "row_factory": dict_row,
            "connect_timeout": settings.postgres_connect_timeout,
        }
        if settings.database_url:
            conninfo = settings.database_url
        else:
            missing = [
                name
                for name, value in (
                    ("POSTGRES_HOST", settings.postgres_host),
                    ("POSTGRES_DB", settings.postgres_db),
                    ("POSTGRES_USER", settings.postgres_user),
                )
                if not str(value or "").strip()
            ]
            if missing:
                raise RuntimeError(
                    "PostgreSQL 配置不完整，缺少 "
                    + "、".join(missing)
                    + "；或配置 DATABASE_URL"
                )
            conninfo = make_conninfo(
                host=settings.postgres_host,
                port=settings.postgres_port,
                dbname=settings.postgres_db,
                user=settings.postgres_user,
                password=settings.postgres_password,
                sslmode=settings.postgres_sslmode or "prefer",
            )

        schema = settings.postgres_schema or "public"
        quoted_schema = (
            _quote_identifier(schema) if schema != "public" else "public"
        )

        def configure(conn) -> None:
            conn.execute(f"SET search_path TO {quoted_schema}")
            conn.commit()

        _pg_pool = ConnectionPool(
            conninfo=conninfo,
            kwargs=kwargs,
            min_size=settings.postgres_pool_min,
            max_size=settings.postgres_pool_max,
            timeout=settings.postgres_connect_timeout,
            configure=configure,
            open=True,
            name="image-monitor-pg",
        )
        _pg_pool.wait(timeout=settings.postgres_connect_timeout)
        return _pg_pool


def close_pool() -> None:
    global _pg_pool
    with _pg_pool_lock:
        pool = _pg_pool
        _pg_pool = None
    if pool is not None:
        pool.close()


def connect() -> DatabaseConnection:
    current = dialect()
    if current == "postgresql":
        pool = _get_postgres_pool()
        raw = pool.getconn(timeout=settings.postgres_connect_timeout)
        return DatabaseConnection(raw, current, pool=pool)

    conn = sqlite3.connect(settings.db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    # Windows bind mount 对 SQLite 的 WAL/SHM 兼容性较差，默认使用 DELETE。
    journal_mode = os.environ.get("MONITOR_DB_JOURNAL_MODE", "DELETE").strip().upper()
    if journal_mode not in ("DELETE", "WAL", "TRUNCATE", "PERSIST"):
        journal_mode = "DELETE"
    current_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).upper()
    if current_mode != journal_mode:
        conn.execute(f"PRAGMA journal_mode={journal_mode}")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return DatabaseConnection(conn, current)


def describe_target() -> str:
    """返回不包含密码的数据库目标描述，供日志和健康检查展示。"""
    current = dialect()
    if current == "sqlite":
        return f"SQLite: {settings.db_path}"
    if settings.database_url:
        try:
            parsed = urlsplit(settings.database_url)
            host = parsed.hostname or "-"
            port = parsed.port or settings.postgres_port
            database = (parsed.path or "/").lstrip("/") or "-"
            return f"PostgreSQL: {host}:{port}/{database}/{settings.postgres_schema}"
        except Exception:
            return f"PostgreSQL: DATABASE_URL/{settings.postgres_schema}"
    return (
        f"PostgreSQL: {settings.postgres_host or '-'}:{settings.postgres_port}/"
        f"{settings.postgres_db or '-'}/{settings.postgres_schema}"
    )


@contextmanager
def _connection() -> Iterator[DatabaseConnection]:
    """显式关闭连接：sqlite3 的 with 语句只管事务，不会关闭连接。"""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def init_schema() -> None:
    current = dialect()
    if current == "sqlite":
        db_dir = os.path.dirname(os.path.abspath(settings.db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
    with _write_lock, _connection() as conn:
        if current == "postgresql" and settings.postgres_schema not in ("", "public"):
            conn.execute(
                f"CREATE SCHEMA IF NOT EXISTS {_quote_identifier(settings.postgres_schema)}"
            )
        conn.executescript(POSTGRES_SCHEMA if current == "postgresql" else SCHEMA)
        _migrate(conn)
        # 进程重启后，把上次没跑完的取数任务标记为中断。
        conn.execute(
            "UPDATE poll_runs SET status='error', error='进程重启，任务中断', finished_at=? "
            "WHERE status='running'",
            (now_iso(),),
        )
        conn.commit()


def _migrate(conn: DatabaseConnection) -> None:
    """老库补列，保持 PostgreSQL 和 SQLite 均可重复启动。"""
    try:
        if conn.dialect == "postgresql":
            conn.execute(
                "ALTER TABLE feishu_messages "
                "ADD COLUMN IF NOT EXISTS retried_at TEXT NOT NULL DEFAULT ''"
            )
            return
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(feishu_messages)")}
        if "retried_at" not in columns:
            conn.execute(
                "ALTER TABLE feishu_messages "
                "ADD COLUMN retried_at TEXT NOT NULL DEFAULT ''"
            )
    except Exception as exc:  # pragma: no cover - 迁移失败不阻塞启动
        import logging

        logging.getLogger("monitor.db").warning("数据库补列失败：%s", exc)


def execute(sql: str, *params: Any) -> int:
    if len(params) == 1 and isinstance(params[0], (list, tuple)):
        params = tuple(params[0])
    with _write_lock, _connection() as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount


def insert(sql: str, *params: Any) -> int:
    """插入并返回自增主键（写锁内完成，避免并发取「最后一条」出错）"""
    if len(params) == 1 and isinstance(params[0], (list, tuple)):
        params = tuple(params[0])
    with _write_lock, _connection() as conn:
        statement = sql.rstrip().rstrip(";")
        if conn.dialect == "postgresql":
            cur = conn.execute(statement + " RETURNING id", params)
            row = cur.fetchone() or {}
            row_id = row.get("id") if isinstance(row, dict) else row[0]
        else:
            cur = conn.execute(statement, params)
            row_id = cur.lastrowid
        conn.commit()
        return int(row_id or 0)


def fetchone(sql: str, *params: Any) -> Optional[dict]:
    if len(params) == 1 and isinstance(params[0], (list, tuple)):
        params = tuple(params[0])
    with _connection() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def fetchall(sql: str, *params: Any) -> list[dict]:
    if len(params) == 1 and isinstance(params[0], (list, tuple)):
        params = tuple(params[0])
    with _connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def get_meta(key: str, default: str = "") -> str:
    row = fetchone("SELECT value FROM meta WHERE key = ?", key)
    return (row or {}).get("value") or default


def set_meta(key: str, value: str) -> None:
    execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        key,
        str(value),
    )


@contextmanager
def transaction() -> Iterator[DatabaseConnection]:
    with _write_lock, _connection() as conn:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
