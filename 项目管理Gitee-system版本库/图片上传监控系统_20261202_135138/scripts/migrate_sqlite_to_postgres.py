"""把图片上传监控系统的 SQLite 数据迁移到 PostgreSQL。

目标库为空时可直接导入；目标库已有数据时必须显式传 --replace。
迁移会保留所有整数主键，并在导入后校准 PostgreSQL IDENTITY 序列。

目标连接环境变量：
  TARGET_POSTGRES_HOST
  TARGET_POSTGRES_PORT
  TARGET_POSTGRES_DB
  TARGET_POSTGRES_USER
  TARGET_POSTGRES_PASSWORD
  TARGET_POSTGRES_SCHEMA=public
  TARGET_POSTGRES_SSLMODE=prefer

用法（容器内）：
  python scripts/migrate_sqlite_to_postgres.py \
      --source /app/data/monitor.db --check-only
  python scripts/migrate_sqlite_to_postgres.py \
      --source /app/data/monitor.db
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import POSTGRES_SCHEMA, _split_sql_script  # noqa: E402

TABLES = [
    "meta",
    "settings",
    "poll_runs",
    "publish_records",
    "record_status_history",
    "follow_sessions",
    "follow_events",
    "feishu_messages",
]
IDENTITY_TABLES = [
    "poll_runs",
    "record_status_history",
    "follow_sessions",
    "follow_events",
    "feishu_messages",
]
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def quote_ident(value: str) -> str:
    if not IDENTIFIER_RE.fullmatch(value or ""):
        raise ValueError(f"不安全的数据库标识符：{value!r}")
    return f'"{value}"'


def source_connection(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(f"SQLite 源库不存在：{path}")
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def table_columns(conn, table: str, *, postgres: bool = False) -> list[str]:
    if postgres:
        rows = conn.execute(
            """
            SELECT column_name
              FROM information_schema.columns
             WHERE table_schema = current_schema()
               AND table_name = %s
             ORDER BY ordinal_position
            """,
            (table,),
        ).fetchall()
        return [row["column_name"] for row in rows]
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({quote_ident(table)})")]


def counts_sqlite(conn: sqlite3.Connection) -> dict[str, int]:
    return {
        table: int(conn.execute(f"SELECT COUNT(*) FROM {quote_ident(table)}").fetchone()[0])
        for table in TABLES
    }


def counts_postgres(conn) -> dict[str, int]:
    return {
        table: int(
            conn.execute(f"SELECT COUNT(*) AS n FROM {quote_ident(table)}").fetchone()["n"]
        )
        for table in TABLES
    }


def target_connection():
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError("缺少 psycopg，请在项目容器中运行本脚本") from exc

    required = [
        "TARGET_POSTGRES_HOST",
        "TARGET_POSTGRES_DB",
        "TARGET_POSTGRES_USER",
        "TARGET_POSTGRES_PASSWORD",
    ]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("目标库配置不完整，缺少：" + "、".join(missing))

    return psycopg.connect(
        host=os.environ["TARGET_POSTGRES_HOST"],
        port=int(os.environ.get("TARGET_POSTGRES_PORT", "5432")),
        dbname=os.environ["TARGET_POSTGRES_DB"],
        user=os.environ["TARGET_POSTGRES_USER"],
        password=os.environ["TARGET_POSTGRES_PASSWORD"],
        sslmode=os.environ.get("TARGET_POSTGRES_SSLMODE", "prefer"),
        connect_timeout=int(os.environ.get("TARGET_POSTGRES_CONNECT_TIMEOUT", "10")),
        row_factory=dict_row,
    )


def ensure_schema(conn, schema: str) -> None:
    conn.execute(f"SET search_path TO {quote_ident(schema)}")
    if schema != "public":
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {quote_ident(schema)}")
    for statement in _split_sql_script(POSTGRES_SCHEMA):
        conn.execute(statement)
    conn.commit()


def source_rows(conn: sqlite3.Connection, table: str, columns: Iterable[str]) -> list[tuple]:
    column_sql = ", ".join(quote_ident(column) for column in columns)
    return [
        tuple(row[column] for column in columns)
        for row in conn.execute(
            f"SELECT {column_sql} FROM {quote_ident(table)}"
        ).fetchall()
    ]


def validate_target_columns(conn, sqlite_conn: sqlite3.Connection) -> None:
    for table in TABLES:
        source = set(table_columns(sqlite_conn, table))
        target = set(table_columns(conn, table, postgres=True))
        missing = sorted(source - target)
        if missing:
            raise RuntimeError(f"目标表 {table} 缺少字段：" + "、".join(missing))


def reset_identity(conn, table: str) -> None:
    if table not in IDENTITY_TABLES:
        return
    sequence = conn.execute(
        "SELECT pg_get_serial_sequence(%s, 'id') AS seq", (table,)
    ).fetchone()["seq"]
    if not sequence:
        raise RuntimeError(f"无法找到 {table}.id 的 IDENTITY 序列")
    max_id = conn.execute(
        f"SELECT MAX(id) AS max_id FROM {quote_ident(table)}"
    ).fetchone()["max_id"]
    if max_id is None:
        conn.execute("SELECT setval(%s, 1, false)", (sequence,))
    else:
        conn.execute("SELECT setval(%s, %s, true)", (sequence, int(max_id)))


def logical_checks(conn) -> dict[str, int]:
    return {
        "orphan_follow_events_session": int(
            conn.execute(
                """
                SELECT COUNT(*) AS n
                  FROM follow_events e
                 WHERE e.session_id IS NOT NULL
                   AND NOT EXISTS (
                       SELECT 1 FROM follow_sessions s WHERE s.id = e.session_id
                   )
                """
            ).fetchone()["n"]
        ),
        "orphan_feishu_session": int(
            conn.execute(
                """
                SELECT COUNT(*) AS n
                  FROM feishu_messages m
                 WHERE m.session_id IS NOT NULL
                   AND NOT EXISTS (
                       SELECT 1 FROM follow_sessions s WHERE s.id = m.session_id
                   )
                """
            ).fetchone()["n"]
        ),
        "orphan_history_queue": int(
            conn.execute(
                """
                SELECT COUNT(*) AS n
                  FROM record_status_history h
                 WHERE NOT EXISTS (
                     SELECT 1 FROM publish_records p
                      WHERE p.queue_unique_id = h.queue_unique_id
                 )
                """
            ).fetchone()["n"]
        ),
        "duplicate_active_asins": int(
            conn.execute(
                """
                SELECT COUNT(*) AS n FROM (
                    SELECT parent_asin
                      FROM follow_sessions
                     WHERE state = 'active'
                     GROUP BY parent_asin
                    HAVING COUNT(*) > 1
                ) t
                """
            ).fetchone()["n"]
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="SQLite → PostgreSQL 数据迁移")
    parser.add_argument("--source", default="/app/data/monitor.db")
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="目标表已有数据时清空 8 张业务表后重新导入",
    )
    args = parser.parse_args()

    source_path = Path(args.source)
    schema = os.environ.get("TARGET_POSTGRES_SCHEMA", "public")
    quote_ident(schema)

    digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
    sqlite_conn = source_connection(source_path)
    integrity = sqlite_conn.execute("PRAGMA integrity_check").fetchone()[0]
    source_counts = counts_sqlite(sqlite_conn)
    print(f"source={source_path.resolve()}")
    print(f"source_bytes={source_path.stat().st_size}")
    print(f"source_sha256={digest}")
    print(f"source_integrity={integrity}")
    print("source_counts=" + ",".join(f"{k}:{v}" for k, v in source_counts.items()))
    if integrity != "ok":
        raise RuntimeError("SQLite integrity_check 未通过")

    pg = target_connection()
    try:
        print(f"target={os.environ['TARGET_POSTGRES_HOST']}:{os.environ.get('TARGET_POSTGRES_PORT', '5432')}/{os.environ['TARGET_POSTGRES_DB']}/{schema}")
        ensure_schema(pg, schema)
        validate_target_columns(pg, sqlite_conn)
        target_before = counts_postgres(pg)
        print("target_before=" + ",".join(f"{k}:{v}" for k, v in target_before.items()))

        non_empty = {table: count for table, count in target_before.items() if count}
        if non_empty and not args.replace:
            raise RuntimeError(
                "目标表已有数据，拒绝覆盖；确认后可增加 --replace。当前非空表："
                + "、".join(f"{table}={count}" for table, count in non_empty.items())
            )
        if args.check_only:
            print("check_only=ok")
            return 0

        if args.replace and any(target_before.values()):
            joined = ", ".join(quote_ident(table) for table in TABLES)
            pg.execute(f"TRUNCATE TABLE {joined} RESTART IDENTITY")
            print("target_tables_truncated=yes")

        for table in TABLES:
            columns = table_columns(sqlite_conn, table)
            rows = source_rows(sqlite_conn, table, columns)
            if not rows:
                print(f"migrated={table}:0")
                continue
            column_sql = ", ".join(quote_ident(column) for column in columns)
            placeholders = ", ".join("%s" for _ in columns)
            pg.cursor().executemany(
                f"INSERT INTO {quote_ident(table)} ({column_sql}) VALUES ({placeholders})",
                rows,
            )
            print(f"migrated={table}:{len(rows)}")

        for table in IDENTITY_TABLES:
            reset_identity(pg, table)

        after = counts_postgres(pg)
        if after != source_counts:
            raise RuntimeError(
                "迁移后行数不一致："
                f"source={source_counts}, target={after}"
            )
        checks = logical_checks(pg)
        if any(checks.values()):
            raise RuntimeError(f"迁移后逻辑校验失败：{checks}")

        pg.commit()
        print("target_after=" + ",".join(f"{k}:{v}" for k, v in after.items()))
        print("logical_checks=" + ",".join(f"{k}:{v}" for k, v in checks.items()))
        print("identity_sequences=reset")
        print("migration=ok")
        return 0
    except Exception:
        pg.rollback()
        raise
    finally:
        pg.close()
        sqlite_conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
