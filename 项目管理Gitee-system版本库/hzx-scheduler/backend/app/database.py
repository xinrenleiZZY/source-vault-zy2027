"""数据库连接与会话管理（PostgreSQL + SQLAlchemy 2.0）。"""
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    future=True,
)


@event.listens_for(engine, "connect")
def _set_database_timezone(dbapi_connection, connection_record):
    """所有数据库会话统一使用应用配置时区。"""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("SET TIME ZONE %s", (settings.timezone,))
    finally:
        cursor.close()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    future=True,
)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI 依赖：提供数据库会话。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """建表并补齐旧数据库缺失的字段（幂等）。"""
    from . import models  # noqa: F401  确保模型已注册

    Base.metadata.create_all(bind=engine)
    _ensure_runtime_columns()
    _backfill_legacy_audit_metadata()


def _ensure_runtime_columns() -> None:
    """轻量迁移：为已存在的表补充新增列，避免要求手工执行 SQL。"""
    migrations = {
        "tasks": {
            "category": "VARCHAR(64) NOT NULL DEFAULT '通用'",
        },
        "task_logs": {
            "action": "VARCHAR(64) NOT NULL DEFAULT 'task.run'",
            "trigger": "VARCHAR(32) NOT NULL DEFAULT ''",
            "operator_name": "VARCHAR(128) NOT NULL DEFAULT ''",
            "ip_address": "VARCHAR(64) NOT NULL DEFAULT ''",
            "machine_ip": "VARCHAR(64) NOT NULL DEFAULT ''",
            "instance": "VARCHAR(128) NOT NULL DEFAULT ''",
            "details": "TEXT NOT NULL DEFAULT ''",
        },
    }
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table_name, columns in migrations.items():
            if table_name not in table_names:
                continue
            existing = {column["name"] for column in inspector.get_columns(table_name)}
            for column_name, definition in columns.items():
                if column_name not in existing:
                    conn.exec_driver_sql(
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN IF NOT EXISTS "{column_name}" {definition}'
                    )


def _backfill_legacy_audit_metadata() -> None:
    """为升级前的日志补齐执行机器 IP 与可展示的审计字段。"""
    machine_ip = (settings.machine_ip or "").strip()
    if not machine_ip:
        return
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE task_logs
                SET machine_ip = CASE
                        WHEN COALESCE(machine_ip, '') = '' THEN :machine_ip
                        ELSE machine_ip
                    END,
                    ip_address = CASE
                        WHEN COALESCE(ip_address, '') = '' THEN :machine_ip
                        ELSE ip_address
                    END,
                    operator_name = CASE
                        WHEN COALESCE(operator_name, '') = '' THEN '系统调度器（历史记录）'
                        ELSE operator_name
                    END,
                    action = CASE
                        WHEN COALESCE(action, '') IN ('', 'task.run') THEN 'task.run'
                        ELSE action
                    END,
                    trigger = CASE
                        WHEN COALESCE(trigger, '') = '' THEN 'schedule'
                        ELSE trigger
                    END,
                    details = CASE
                        WHEN COALESCE(details, '') = '' THEN message
                        ELSE details
                    END
                """
            ),
            {"machine_ip": machine_ip},
        )
        conn.execute(
            text(
                """
                UPDATE task_audits
                SET machine_ip = :machine_ip
                WHERE COALESCE(machine_ip, '') = ''
                """
            ),
            {"machine_ip": machine_ip},
        )
