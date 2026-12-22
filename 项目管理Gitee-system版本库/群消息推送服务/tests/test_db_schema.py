"""数据层回归测试：老库（v1.0.0，无 `run_id` 列）必须能被幂等升级，而不是让服务起不来。

背景：`init_schema()` 曾经先建索引再补列，老库上直接报 `no such column: run_id`，
容器进入重启循环（2026-10-13 部署时实际踩到）。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app import db

# 复刻 v1.0.0 的老结构：send_batches 缺 run_id，且已有 created/status 两个索引
_LEGACY_SCHEMA = """
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE send_batches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_no      TEXT UNIQUE,
    title         TEXT,
    channel       TEXT,
    mode          TEXT,
    target        TEXT,
    target_name   TEXT,
    source        TEXT,
    status        TEXT,
    error         TEXT,
    message_id    TEXT,
    row_count     INTEGER DEFAULT 0,
    created_at    TEXT
);

CREATE INDEX idx_send_batches_created ON send_batches (created_at DESC);
CREATE INDEX idx_send_batches_status  ON send_batches (status);
"""


def _make_legacy_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    try:
        conn.executescript(_LEGACY_SCHEMA)
        conn.execute(
            "INSERT INTO send_batches (batch_no, title, status, created_at) "
            "VALUES ('SP20261008120000-legacy', '旧记录', 'sent', '2026-10-08 12:00:00')"
        )
        conn.commit()
    finally:
        conn.close()


def test_init_schema_upgrades_legacy_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    legacy = tmp_path / "legacy.db"
    _make_legacy_db(legacy)

    monkeypatch.setattr(db, "_db_path", str(legacy))
    db.init_schema()

    conn = sqlite3.connect(legacy)
    try:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(send_batches)")}
        assert "run_id" in columns
        assert "service_key" in columns
        assert "service_name" in columns

        # 历史数据不丢
        assert conn.execute("SELECT COUNT(*) FROM send_batches").fetchone()[0] == 1
        assert (
            conn.execute("SELECT batch_no FROM send_batches").fetchone()[0]
            == "SP20261008120000-legacy"
        )

        indexes = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        assert "idx_send_batches_run_id" in indexes
        assert "idx_send_batches_service" in indexes

        version = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        assert version == "3"
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"robots", "push_services", "personnel"} <= tables
    finally:
        conn.close()


def test_init_schema_is_idempotent_on_legacy_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    legacy = tmp_path / "legacy_twice.db"
    _make_legacy_db(legacy)

    monkeypatch.setattr(db, "_db_path", str(legacy))
    db.init_schema()
    db.init_schema()

    conn = sqlite3.connect(legacy)
    try:
        assert conn.execute("SELECT COUNT(*) FROM send_batches").fetchone()[0] == 1
    finally:
        conn.close()
