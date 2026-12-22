# -*- coding: utf-8 -*-
"""
数据模型模块
使用 SQLite 存储执行记录和统计
"""
import sqlite3
import os
from datetime import datetime


DB_DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "stats.db")


def get_connection(db_path: str = None) -> sqlite3.Connection:
    """获取数据库连接"""
    if db_path is None:
        db_path = DB_DEFAULT_PATH
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(db_path: str = None):
    """初始化数据库，创建表"""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            asin            TEXT NOT NULL,
            status          TEXT NOT NULL,
            image_count     INTEGER DEFAULT 0,
            image_detail    TEXT,
            positions_json  TEXT,
            start_time      TEXT NOT NULL,
            end_time        TEXT,
            duration_ms     INTEGER DEFAULT 0,
            error_msg       TEXT,
            error_type      TEXT,
            created_at      TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_task_log_asin
        ON task_log(asin)
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_task_log_status
        ON task_log(status)
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_task_log_date
        ON task_log(start_time)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS daily_stats (
            date            TEXT PRIMARY KEY,
            total_tasks     INTEGER DEFAULT 0,
            success_count   INTEGER DEFAULT 0,
            fail_count      INTEGER DEFAULT 0,
            manual_count    INTEGER DEFAULT 0,
            total_images    INTEGER DEFAULT 0,
            avg_duration_ms INTEGER DEFAULT 0,
            unique_asins    INTEGER DEFAULT 0
        )
    """)

    conn.commit()
    conn.close()


TASK_STATUS_SUCCESS = "success"
TASK_STATUS_FAIL = "fail"
TASK_STATUS_MANUAL = "manual"
