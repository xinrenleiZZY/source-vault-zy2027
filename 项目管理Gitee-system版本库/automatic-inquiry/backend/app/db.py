"""PostgreSQL 统一连接层。

生产环境通过 DATABASE_URL 启用 PostgreSQL；未配置时保留 SQLite 兼容路径，
主要用于单元测试和紧急回滚。
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any, Iterable

import psycopg2
from psycopg2.extras import RealDictCursor

from . import config

_GROUP_CONCAT_RE = re.compile(
    r"GROUP_CONCAT\(DISTINCT\s+([^()]+?)\)",
    flags=re.IGNORECASE,
)


def enabled() -> bool:
    return bool(config.DATABASE_URL)


def _translate_sql(sql: str) -> str:
    """把现有 SQLite 查询中少量方言转成 PostgreSQL 写法。

    业务 SQL 以标准 SQL 为主，保留兼容层可以降低迁移风险。新的 SQL
    应直接使用 PostgreSQL 语法。
    """
    out = sql.replace("BEGIN IMMEDIATE", "SELECT 1")
    out = out.replace("SELECT last_insert_rowid()", "SELECT lastval()")
    out = out.replace(
        "json_extract(payload, '$.step_id')",
        "(payload::jsonb ->> 'step_id')",
    )
    out = out.replace(
        "date(COALESCE(msg_epoch, captured_at)/1000,'unixepoch','localtime')",
        "to_char(to_timestamp(COALESCE(msg_epoch, captured_at) / 1000.0), 'YYYY-MM-DD')",
    )
    out = out.replace(
        "GROUP_CONCAT(DISTINCT ps.campaign_id)",
        "string_agg(DISTINCT ps.campaign_id::text, ',')",
    )
    out = _GROUP_CONCAT_RE.sub(
        lambda match: f"string_agg(DISTINCT {match.group(1)}, ',')",
        out,
    )
    out = out.replace(" LIKE ", " ILIKE ")
    out = out.replace("?", "%s")
    # psycopg2 treats every percent sign as a parameter marker. Existing
    # SQLite SQL contains literal '%' in LIKE concatenations, so escape only
    # percent signs that are not already part of a `%s` placeholder.
    return re.sub(r"%(?!s\b)", "%%", out)


class PGCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    def __iter__(self):
        return iter(self._cursor)

    @property
    def rowcount(self) -> int:
        return int(self._cursor.rowcount)


class PGConnection:
    """让现有 store/repo 函数继续使用 conn.execute() 的轻量适配器。"""

    def __init__(self, schema: str):
        if not config.DATABASE_URL:
            raise RuntimeError("DATABASE_URL 未配置")
        self.raw = psycopg2.connect(
            config.DATABASE_URL,
            cursor_factory=RealDictCursor,
            connect_timeout=10,
        )
        cursor = self.raw.cursor()
        cursor.execute(f'SET search_path TO "{schema}", public')
        self.raw.commit()

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> PGCursor:
        cursor = self.raw.cursor()
        try:
            cursor.execute(_translate_sql(sql), tuple(params or ()))
        except psycopg2.IntegrityError as exc:
            self.raw.rollback()
            raise sqlite3.IntegrityError(str(exc)) from exc
        return PGCursor(cursor)

    def executescript(self, sql: str) -> None:
        for statement in (item.strip() for item in sql.split(";")):
            if statement:
                self.execute(statement)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.raw.commit()
            else:
                self.raw.rollback()
        finally:
            self.raw.close()


def connect_pg(schema: str) -> PGConnection:
    return PGConnection(schema)


def sqlite_connect(path, *, read_only: bool = False) -> sqlite3.Connection:
    if read_only:
        uri = "file:" + path.as_posix() + "?mode=rw"
        conn = sqlite3.connect(uri, uri=True, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA query_only=ON")
        return conn
    conn = sqlite3.connect(str(path), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    return conn
