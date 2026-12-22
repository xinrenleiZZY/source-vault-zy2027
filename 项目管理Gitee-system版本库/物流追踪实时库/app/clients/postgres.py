"""PostgreSQL 仓储。

复用 SQLite 仓储中的业务语义与行映射，仅在连接、事务、自增主键及少量
PostgreSQL 方言（大小写匹配、数值排序）上做替换。每次调用独立连接，
与现有同步 FastAPI 路由和线程池模型兼容。
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg import errors
from psycopg.rows import dict_row

from app.clients.sqlite import SqliteRepository
from app.models.entities import CostPage, CostQuery


def _to_postgres_sql(sql: str) -> str:
    """把仓储层统一使用的 qmark 参数占位符转换为 PostgreSQL 的 pyformat。"""
    return sql.replace("?", "%s")


class _PostgresConnection:
    """为复用既有仓储方法提供最小 psycopg 连接适配。"""

    def __init__(self, raw: psycopg.Connection[Any]) -> None:
        self._raw = raw

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> Any:
        query = _to_postgres_sql(sql)
        if params is None:
            return self._raw.execute(query)
        return self._raw.execute(query, params)

    def executemany(self, sql: str, params: Sequence[Sequence[Any]]) -> Any:
        return self._raw.cursor().executemany(_to_postgres_sql(sql), params)

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        self._raw.close()


class PostgresRepository(SqliteRepository):
    """PostgreSQL 仓储实现。"""

    def __init__(self, dsn: str, *, connect_timeout_seconds: int = 10) -> None:
        # 父类只保存路径和写锁；PostgreSQL 不使用文件路径或 SQLite 写锁。
        super().__init__(db_path=None)  # type: ignore[arg-type]
        self._dsn = dsn
        self._connect_timeout_seconds = connect_timeout_seconds

    def connect(self) -> _PostgresConnection:  # type: ignore[override]
        raw = psycopg.connect(
            self._dsn,
            row_factory=dict_row,
            connect_timeout=self._connect_timeout_seconds,
            application_name="logistics-realtime",
        )
        return _PostgresConnection(raw)

    @contextmanager
    def write_transaction(self) -> Iterator[_PostgresConnection]:  # type: ignore[override]
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def schema_version(self) -> int:
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT COALESCE(max(version), 0) AS version FROM schema_migrations"
            ).fetchone()
            return int(row["version"] if row else 0)
        except errors.UndefinedTable:
            return 0
        finally:
            conn.close()

    @staticmethod
    def _insert_returning_id(  # type: ignore[override]
        conn: _PostgresConnection, sql: str, params: Sequence[Any]
    ) -> int:
        row = conn.execute(f"{sql.rstrip().rstrip(';')} RETURNING id", params).fetchone()
        return int(row["id"] if row else 0)

    def query_costs(self, query: CostQuery) -> CostPage:
        conditions: list[str] = []
        params: list[Any] = []
        for field_name, raw_value in query.filters.items():
            value = str(raw_value or "").strip()
            name = str(field_name or "").strip()
            if not name or not value:
                continue
            if query.match_mode == "exact":
                conditions.append(
                    "EXISTS (SELECT 1 FROM cost_field_values v "
                    "WHERE v.record_id=r.record_id AND v.field_name=%s "
                    "AND lower(v.text_value) = lower(%s))"
                )
                params.extend((name, value))
            else:
                conditions.append(
                    "EXISTS (SELECT 1 FROM cost_field_values v "
                    "WHERE v.record_id=r.record_id AND v.field_name=%s "
                    "AND v.text_value ILIKE %s ESCAPE E'\\\\')"
                )
                escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                params.extend((name, f"%{escaped}%"))
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        offset = (query.page - 1) * query.page_size
        conn = self.connect()
        try:
            total_row = conn.execute(
                f"SELECT count(*) AS n FROM cost_records r {where}", params
            ).fetchone()
            sort_row = conn.execute(
                "SELECT field_name FROM cost_fields "
                "WHERE field_name IN ('序号', '序號') "
                "ORDER BY CASE field_name WHEN '序号' THEN 0 ELSE 1 END LIMIT 1"
            ).fetchone()
            sort_field = str(sort_row["field_name"]) if sort_row else ""
            sort_join = (
                "LEFT JOIN cost_field_values sort_value "
                "ON sort_value.record_id=r.record_id AND sort_value.field_name=%s"
                if sort_field
                else ""
            )
            select_params: list[Any] = [sort_field, *params] if sort_field else [*params]
            select_params.extend((query.page_size, offset))
            order_sql = (
                "CASE WHEN sort_value.text_value ~ '^[0-9]+$' "
                "THEN CAST(sort_value.text_value AS BIGINT) END ASC NULLS LAST, r.id ASC"
                if sort_field
                else "r.id ASC"
            )
            rows = conn.execute(
                f"""
                SELECT r.* FROM cost_records r
                {sort_join}
                {where}
                ORDER BY {order_sql}
                LIMIT %s OFFSET %s
                """,
                select_params,
            ).fetchall()
        finally:
            conn.close()
        items = [self._cost_item_from_row(row) for row in rows]
        return CostPage(
            items=items,
            total=int(total_row["n"] if total_row else 0),
            page=query.page,
            page_size=query.page_size,
            filters=query.filters,
            match_mode=query.match_mode,
        )


__all__ = ["PostgresRepository"]
