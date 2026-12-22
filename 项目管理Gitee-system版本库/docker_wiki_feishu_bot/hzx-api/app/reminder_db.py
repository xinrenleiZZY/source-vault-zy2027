"""产品部数据库引擎 - 支持 PostgreSQL 和 SQLite 回退"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 优先使用环境变量中的 DATABASE_URL，否则回退到 SQLite
DATABASE_URL = os.environ.get("DATABASE_URL", "")

if DATABASE_URL and DATABASE_URL.startswith("postgresql"):
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
else:
    # SQLite 回退
    DB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    os.makedirs(DB_DIR, exist_ok=True)
    DB_PATH = os.path.join(DB_DIR, "reminder.db")
    DATABASE_URL = f"sqlite:///{DB_PATH}"
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_reminder_db():
    """初始化提醒系统数据库"""
    from app.models.reminder import (ScheduleRule, PersonSetting, ReminderLog,
                                     ReminderRecord, GroupChat, AbnormalReport,
                                     PurchasePerson, PurchaseSetting, PurchaseLog)
    import sqlalchemy as sa

    # 创建所有表
    Base.metadata.create_all(bind=engine)

    # 为新列/新表做增量迁移（PostgreSQL 与 SQLite 均适用）
    _migrate_columns()


def _migrate_columns():
    """为已有表添加缺失的新列（幂等）"""
    import sqlalchemy as sa
    inspector = sa.inspect(engine)
    additions = {
        "person_settings": [
            ("mode4", "ALTER TABLE person_settings ADD COLUMN mode4 BOOLEAN DEFAULT TRUE"),
        ],
        "group_chats": [
            ("mode4", "ALTER TABLE group_chats ADD COLUMN mode4 BOOLEAN DEFAULT TRUE"),
        ],
        "purchase_logs": [
            ("full_detail", "ALTER TABLE purchase_logs ADD COLUMN full_detail TEXT DEFAULT ''"),
        ],
    }
    for table, cols in additions.items():
        try:
            existing = {c["name"] for c in inspector.get_columns(table)}
        except Exception:
            continue
        for col, sql in cols:
            if col not in existing:
                try:
                    with engine.connect() as conn:
                        conn.execute(sa.text(sql))
                        conn.commit()
                except Exception:
                    pass
