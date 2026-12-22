"""一次性把旧 SQLite 数据复制到 PostgreSQL。

源库只读；目标库默认必须为空。传入 `replace=True` 时先清空业务表，
用于迁移演练或失败后重新导入。结构迁移由调用方在复制前完成。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app import migrate
from app.exceptions import InvalidInputError, SchemaMismatchError

# 父表在前，外键关联表在后。
COPY_TABLES: tuple[str, ...] = (
    "meta",
    "shipment_items",
    "logistics_history",
    "import_batches",
    "push_batches",
    "data_requests",
    "cost_sync_runs",
    "cost_records",
    "cost_field_values",
    "cost_fields",
)

IDENTITY_TABLES: tuple[str, ...] = (
    "shipment_items",
    "logistics_history",
    "import_batches",
    "push_batches",
    "data_requests",
    "cost_sync_runs",
    "cost_records",
)

BOOLEAN_COLUMNS = {"earliest_only", "upcoming_only"}


@dataclass(frozen=True)
class LegacyImportResult:
    sqlite_path: Path
    copied_tables: int
    copied_rows: int
    table_counts: dict[str, int]
    replaced: bool


def _source_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [str(row["name"]) for row in conn.execute(f'PRAGMA table_info("{table}")')]


def _target_columns(conn: Any, table: str) -> set[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema=current_schema() AND table_name=%s",
        (table,),
    ).fetchall()
    return {str(row["column_name"]) for row in rows}


def _normalize_value(column: str, value: Any) -> Any:
    if column in BOOLEAN_COLUMNS and value is not None:
        return bool(int(value)) if isinstance(value, (int, float)) else bool(value)
    return value


def import_legacy_sqlite(  # noqa: PLR0912
    sqlite_path: Path,
    database_url: str,
    *,
    replace: bool = False,
    connect_timeout_seconds: int = 10,
) -> LegacyImportResult:
    source_path = sqlite_path.expanduser().resolve()
    if not source_path.is_file():
        raise InvalidInputError(f"SQLite 源库不存在：{source_path}")
    source_version = migrate.verify(source_path)
    if source_version != migrate.expected_version():
        raise SchemaMismatchError(
            f"SQLite 源库版本 {source_version} 与当前版本 {migrate.expected_version()} 不一致"
        )

    target_version = migrate.verify_postgresql(
        database_url, connect_timeout_seconds=connect_timeout_seconds
    )
    if target_version != migrate.expected_postgresql_version():
        raise SchemaMismatchError(
            f"PostgreSQL 目标库版本 {target_version} 与代码期望 "
            f"{migrate.expected_postgresql_version()} 不一致"
        )

    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    source.execute("BEGIN")
    target: Any = migrate.connect_postgresql(
        database_url, connect_timeout_seconds=connect_timeout_seconds
    )
    table_counts: dict[str, int] = {}
    try:
        existing = {
            table: int(
                target.execute(f'SELECT count(*) AS n FROM "{table}"').fetchone()["n"]
            )
            for table in COPY_TABLES
        }
        occupied = {table: count for table, count in existing.items() if count}
        if occupied and not replace:
            detail = "，".join(f"{table}={count}" for table, count in occupied.items())
            raise InvalidInputError(
                f"PostgreSQL 目标库已有数据（{detail}）；确认覆盖请使用 --replace"
            )

        with target.transaction():
            if replace:
                target.execute(
                    "TRUNCATE TABLE "
                    f"{', '.join(COPY_TABLES)} "
                    "RESTART IDENTITY CASCADE"
                )
            for table in COPY_TABLES:
                source_cols = _source_columns(source, table)
                if not source_cols:
                    raise SchemaMismatchError(f"SQLite 源库缺少表：{table}")
                target_cols = _target_columns(target, table)
                columns = [column for column in source_cols if column in target_cols]
                if table == "cost_records" and "id" in target_cols:
                    columns = ["id", *[column for column in columns if column != "id"]]
                if not columns:
                    raise SchemaMismatchError(f"{table} 没有可迁移的共同列")

                quoted_columns = ", ".join(f'"{column}"' for column in columns)
                if table == "cost_records" and "id" in columns:
                    select_columns = ", ".join(
                        "rowid AS id" if column == "id" else f'"{column}"' for column in columns
                    )
                    order_by = "rowid"
                else:
                    select_columns = quoted_columns
                    order_by = "id" if "id" in columns else columns[0]
                rows = source.execute(
                    f'SELECT {select_columns} FROM "{table}" ORDER BY {order_by}'
                )
                copied = 0
                with target.cursor().copy(
                    f'COPY "{table}" ({quoted_columns}) FROM STDIN'
                ) as copy:
                    for row in rows:
                        copy.write_row(
                            tuple(_normalize_value(column, row[column]) for column in columns)
                        )
                        copied += 1
                table_counts[table] = copied

            for table in IDENTITY_TABLES:
                target.execute(
                    "SELECT setval("
                    "pg_get_serial_sequence(%s, 'id'), "
                    f"COALESCE((SELECT max(id) FROM {table}), 1), "
                    f"(SELECT max(id) FROM {table}) IS NOT NULL"
                    ")",
                    (table,),
                )
    finally:
        source.close()
        target.close()

    return LegacyImportResult(
        sqlite_path=source_path,
        copied_tables=len(table_counts),
        copied_rows=sum(table_counts.values()),
        table_counts=table_counts,
        replaced=replace,
    )


__all__ = ["COPY_TABLES", "IDENTITY_TABLES", "LegacyImportResult", "import_legacy_sqlite"]
