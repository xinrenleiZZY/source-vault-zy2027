"""结构迁移：SQLite `user_version` 与 PostgreSQL `schema_migrations`。

不用 `create_all` 代迁移：每次结构变化都是一个新的编号文件，版本表回答"现在是哪一版"。
应用启动只**校验**版本（`AUTO_MIGRATE=true` 的单实例部署才允许顺带迁移，见 project-profile）。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import psycopg
from psycopg.rows import dict_row

from app.exceptions import SchemaMismatchError
from app.logging_setup import get_logger

logger = get_logger("logistics.migrate")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
POSTGRESQL_MIGRATIONS_DIR = MIGRATIONS_DIR / "postgresql"


@dataclass(frozen=True)
class Migration:
    version: int
    path: Path


@dataclass
class MigrationResult:
    from_version: int
    to_version: int
    applied: list[int] = field(default_factory=list)


def discover() -> list[Migration]:
    """按文件名前 4 位数字排序发现迁移文件。"""
    found: list[Migration] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        prefix = path.name.split("_", 1)[0]
        if not prefix.isdigit():
            continue
        found.append(Migration(version=int(prefix), path=path))
    if not found:
        raise SchemaMismatchError(f"未发现任何迁移文件：{MIGRATIONS_DIR}")
    versions = [item.version for item in found]
    if len(set(versions)) != len(versions):
        raise SchemaMismatchError("迁移文件版本号重复，请检查 app/migrations/")
    return found


def discover_postgresql() -> list[Migration]:
    """按文件名前 4 位数字排序发现 PostgreSQL 迁移文件。"""
    found: list[Migration] = []
    for path in sorted(POSTGRESQL_MIGRATIONS_DIR.glob("*.sql")):
        prefix = path.name.split("_", 1)[0]
        if not prefix.isdigit():
            continue
        found.append(Migration(version=int(prefix), path=path))
    if not found:
        raise SchemaMismatchError(f"未发现任何 PostgreSQL 迁移文件：{POSTGRESQL_MIGRATIONS_DIR}")
    versions = [item.version for item in found]
    if len(set(versions)) != len(versions):
        raise SchemaMismatchError("PostgreSQL 迁移文件版本号重复，请检查 app/migrations/postgresql/")
    return found


def expected_version() -> int:
    return max(item.version for item in discover())


def expected_postgresql_version() -> int:
    return max(item.version for item in discover_postgresql())


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def current_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row else 0


def connect_postgresql(
    dsn: str, *, connect_timeout_seconds: int = 10
) -> psycopg.Connection[Any]:
    return psycopg.connect(
        dsn,
        row_factory=cast(Any, dict_row),
        autocommit=True,
        connect_timeout=connect_timeout_seconds,
        application_name="logistics-realtime-migrate",
    )


def current_postgresql_version(conn: psycopg.Connection) -> int:
    try:
        row = cast(
            dict[str, Any] | None,
            conn.execute(
                "SELECT COALESCE(max(version), 0) AS version FROM schema_migrations"
            ).fetchone(),
        )
        return int(row["version"] if row else 0)
    except psycopg.errors.UndefinedTable:
        conn.rollback()
        return 0


def _sql_statements(sql: str) -> list[str]:
    """迁移文件仅包含本项目可控 SQL；按分号拆分以兼容 psycopg 扩展查询模式。"""
    return [part.strip() for part in sql.split(";") if part.strip()]


def migrate(db_path: Path, *, target: int | None = None) -> MigrationResult:
    """把库升到目标版本（默认最新）。已是最新则空操作。"""
    wanted = target if target is not None else expected_version()
    conn = connect(db_path)
    try:
        start = current_version(conn)
        result = MigrationResult(from_version=start, to_version=start)
        if start > wanted:
            raise SchemaMismatchError(
                f"数据库结构版本({start})高于代码期望版本({wanted})，请升级代码而不是降级库"
            )
        for item in discover():
            if item.version <= start or item.version > wanted:
                continue
            sql = item.path.read_text(encoding="utf-8")
            try:
                conn.executescript(sql)
                conn.execute(f"PRAGMA user_version = {item.version:d}")
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                logger.error("迁移 %s 执行失败：%s", item.path.name, exc, exc_info=True)
                raise SchemaMismatchError(f"迁移 {item.path.name} 执行失败：{exc}") from exc
            result.applied.append(item.version)
            result.to_version = item.version
            logger.info("已应用迁移 %s", item.path.name)
        return result
    finally:
        conn.close()


def migrate_postgresql(
    dsn: str, *, target: int | None = None, connect_timeout_seconds: int = 10
) -> MigrationResult:
    """把 PostgreSQL 库升到目标版本。每个迁移与版本登记在同一事务。"""
    wanted = target if target is not None else expected_postgresql_version()
    conn = connect_postgresql(dsn, connect_timeout_seconds=connect_timeout_seconds)
    try:
        start = current_postgresql_version(conn)
        result = MigrationResult(from_version=start, to_version=start)
        if start > wanted:
            raise SchemaMismatchError(
                f"PostgreSQL 结构版本({start})高于代码期望版本({wanted})，请升级代码而不是降级库"
            )
        for item in discover_postgresql():
            if item.version <= start or item.version > wanted:
                continue
            sql = item.path.read_text(encoding="utf-8")
            try:
                with conn.transaction():
                    for statement in _sql_statements(sql):
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO schema_migrations(version, applied_at) VALUES (%s, %s) "
                        "ON CONFLICT (version) DO NOTHING",
                        (
                            item.version,
                            datetime.now(UTC).isoformat(timespec="seconds"),
                        ),
                    )
            except psycopg.Error as exc:
                logger.error(
                    "PostgreSQL 迁移 %s 执行失败：%s", item.path.name, exc, exc_info=True
                )
                raise SchemaMismatchError(
                    f"PostgreSQL 迁移 {item.path.name} 执行失败：{exc}"
                ) from exc
            result.applied.append(item.version)
            result.to_version = item.version
            logger.info("已应用 PostgreSQL 迁移 %s", item.path.name)
        return result
    finally:
        conn.close()


def verify(db_path: Path) -> int:
    """校验库结构版本；不匹配则抛 `SchemaMismatchError`（应用拒绝带病启动）。"""
    if not db_path.exists():
        raise SchemaMismatchError(f"数据库文件不存在：{db_path}，请先执行迁移")
    conn = connect(db_path)
    try:
        actual = current_version(conn)
    finally:
        conn.close()
    wanted = expected_version()
    if actual != wanted:
        raise SchemaMismatchError(
            f"数据库结构版本 {actual} 与代码期望 {wanted} 不一致，"
            "请执行 `logistics migrate`（或开启 AUTO_MIGRATE）"
        )
    return actual


def verify_postgresql(dsn: str, *, connect_timeout_seconds: int = 10) -> int:
    conn = connect_postgresql(dsn, connect_timeout_seconds=connect_timeout_seconds)
    try:
        actual = current_postgresql_version(conn)
    finally:
        conn.close()
    wanted = expected_postgresql_version()
    if actual != wanted:
        raise SchemaMismatchError(
            f"PostgreSQL 结构版本 {actual} 与代码期望 {wanted} 不一致，"
            "请执行 `logistics migrate`（或开启 AUTO_MIGRATE）"
        )
    return actual


def prepare(db_path: Path, *, auto_migrate: bool) -> int:
    """启动前准备：自动迁移（单实例）或仅校验版本。"""
    if auto_migrate:
        migrate(db_path)
    return verify(db_path)


def prepare_postgresql(
    dsn: str, *, auto_migrate: bool, connect_timeout_seconds: int = 10
) -> int:
    if auto_migrate:
        migrate_postgresql(dsn, connect_timeout_seconds=connect_timeout_seconds)
    return verify_postgresql(dsn, connect_timeout_seconds=connect_timeout_seconds)


__all__ = [
    "MIGRATIONS_DIR",
    "POSTGRESQL_MIGRATIONS_DIR",
    "Migration",
    "MigrationResult",
    "connect_postgresql",
    "current_postgresql_version",
    "current_version",
    "discover",
    "discover_postgresql",
    "expected_postgresql_version",
    "expected_version",
    "migrate",
    "migrate_postgresql",
    "prepare",
    "prepare_postgresql",
    "verify",
    "verify_postgresql",
]
