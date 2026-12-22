"""状态台账（SQLite 实现）

职责：
1. UPC 绑定记录（ASIN ↔ UPC ↔ 店铺），防重复配对/重复加入
2. 同步记录（店铺/ASIN/日期/状态），支撑幂等
3. Job 断点（job_type + store + step），支撑断点续跑
4. 错误汇总（店铺/ASIN/步骤/原因），支撑"透明计划报错-日期.xlsx"
"""

import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from config.settings import DB_DIR


SCHEMA = """
CREATE TABLE IF NOT EXISTS upc_bindings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asin TEXT NOT NULL UNIQUE,
    upc TEXT NOT NULL,
    store TEXT NOT NULL,
    bind_date TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    asin TEXT,
    sync_date TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS job_checkpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_type TEXT NOT NULL,
    store TEXT NOT NULL,
    step TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload TEXT DEFAULT '',
    UNIQUE(job_type, store)
);
CREATE TABLE IF NOT EXISTS error_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    store TEXT NOT NULL,
    asin TEXT DEFAULT '',
    step TEXT NOT NULL,
    error TEXT NOT NULL,
    error_date TEXT NOT NULL
);
"""


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


class StateStore:
    """SQLite 状态台账，线程安全"""

    def __init__(self, db_path: str = None):
        self.db_path = str(db_path) if db_path else str(DB_DIR / "state.db")
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    # ─────────────── 基础执行 ───────────────
    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            conn = self._conn()
            try:
                cur = conn.execute(sql, params)
                conn.commit()
                return cur
            finally:
                conn.close()

    def _query(self, sql: str, params: tuple = ()) -> List[dict]:
        with self._lock:
            conn = self._conn()
            try:
                return [dict(r) for r in conn.execute(sql, params).fetchall()]
            finally:
                conn.close()

    def _init_schema(self):
        with self._lock:
            conn = self._conn()
            try:
                conn.executescript(SCHEMA)
                conn.commit()
            finally:
                conn.close()

    # ─────────────── UPC 绑定 ───────────────
    def get_upc_binding(self, asin: str) -> Optional[dict]:
        rows = self._query("SELECT * FROM upc_bindings WHERE asin = ?", (asin,))
        return rows[0] if rows else None

    def is_upc_used(self, upc: str) -> bool:
        rows = self._query("SELECT 1 FROM upc_bindings WHERE upc = ? LIMIT 1", (upc,))
        return bool(rows)

    def save_upc_binding(self, asin: str, upc: str, store: str, bind_date: str = None):
        """记录 UPC 配对；同一 ASIN 重复配对时覆盖更新（幂等）"""
        self._execute(
            """INSERT INTO upc_bindings (asin, upc, store, bind_date) VALUES (?, ?, ?, ?)
               ON CONFLICT(asin) DO UPDATE SET upc=excluded.upc, store=excluded.store,
                   bind_date=excluded.bind_date""",
            (asin, upc, store, bind_date or _today()),
        )

    # ─────────────── 同步记录 ───────────────
    def save_sync_record(self, store: str, asin: str, status: str, detail: str = "", sync_date: str = None):
        self._execute(
            "INSERT INTO sync_records (store, asin, sync_date, status, detail) VALUES (?, ?, ?, ?, ?)",
            (store, asin or "", sync_date or _today(), status, detail),
        )

    def is_synced(self, store: str, asin: str = "", sync_date: str = None) -> bool:
        """同一店铺同一 ASIN 当天最新记录非"失败"则视为已同步（幂等）"""
        rows = self._query(
            """SELECT status FROM sync_records
               WHERE store = ? AND asin = ? AND sync_date = ?
               ORDER BY id DESC LIMIT 1""",
            (store, asin, sync_date or _today()),
        )
        return bool(rows) and rows[0]["status"] != "失败"

    # ─────────────── 断点 ───────────────
    def set_checkpoint(self, job_type: str, store: str, step: str, payload: str = ""):
        self._execute(
            """INSERT INTO job_checkpoints (job_type, store, step, updated_at, payload) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(job_type, store) DO UPDATE SET step=excluded.step,
                   updated_at=excluded.updated_at, payload=excluded.payload""",
            (job_type, store, step, datetime.now().isoformat(timespec="seconds"), payload or ""),
        )

    def get_checkpoint(self, job_type: str, store: str) -> Optional[dict]:
        rows = self._query(
            "SELECT * FROM job_checkpoints WHERE job_type = ? AND store = ?", (job_type, store)
        )
        return rows[0] if rows else None

    def clear_checkpoint(self, job_type: str, store: str):
        self._execute(
            "DELETE FROM job_checkpoints WHERE job_type = ? AND store = ?", (job_type, store)
        )

    # ─────────────── 错误汇总 ───────────────
    def add_error(self, store: str, asin: str, step: str, error: str, error_date: str = None):
        self._execute(
            "INSERT INTO error_records (store, asin, step, error, error_date) VALUES (?, ?, ?, ?, ?)",
            (store, asin or "", step, error, error_date or _today()),
        )

    def list_errors(self, error_date: str = None) -> List[dict]:
        if error_date:
            return self._query(
                "SELECT * FROM error_records WHERE error_date = ? ORDER BY id", (error_date,)
            )
        return self._query("SELECT * FROM error_records ORDER BY id")

    def clear_errors(self, error_date: str = None):
        if error_date:
            self._execute("DELETE FROM error_records WHERE error_date = ?", (error_date,))
        else:
            self._execute("DELETE FROM error_records")
