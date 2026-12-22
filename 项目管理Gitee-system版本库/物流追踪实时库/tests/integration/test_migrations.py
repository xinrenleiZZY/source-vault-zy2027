"""迁移测试：版本推进、幂等、版本不匹配拒绝启动（CR-9.2）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from app import migrate
from app.exceptions import SchemaMismatchError


def test_fresh_database_migrates_to_latest(tmp_path: Path) -> None:
    db_path = tmp_path / "fresh.db"
    result = migrate.migrate(db_path)
    assert result.from_version == 0
    assert result.to_version == migrate.expected_version()
    assert migrate.verify(db_path) == migrate.expected_version()

    conn = migrate.connect(db_path)
    try:
        tables = {
            row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(shipment_items)")}
    finally:
        conn.close()
    assert {
        "meta",
        "shipment_items",
        "logistics_history",
        "import_batches",
        "push_batches",
        "data_requests",
        "cost_records",
        "cost_field_values",
        "cost_fields",
        "cost_sync_runs",
    } <= tables
    assert {"run_id", "eta_date", "first_seen_at"} <= columns


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "twice.db"
    migrate.migrate(db_path)
    second = migrate.migrate(db_path)
    assert second.applied == []
    assert second.to_version == migrate.expected_version()


def test_v2_database_gains_request_logs_without_losing_existing_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "v2.db"
    migrate.migrate(db_path, target=2)
    conn = migrate.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO push_batches (push_id, source, received_at, total, status) "
            "VALUES ('keep-me', 'upstream', '2026-10-20T10:00:00+08:00', 1, 'success')"
        )
        conn.commit()
    finally:
        conn.close()

    result = migrate.migrate(db_path)
    assert result.from_version == 2
    assert result.to_version == migrate.expected_version()

    conn = migrate.connect(db_path)
    try:
        request_table = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='data_requests'"
        ).fetchone()
        push = conn.execute("SELECT push_id FROM push_batches").fetchone()
    finally:
        conn.close()
    assert request_table is not None
    assert push["push_id"] == "keep-me"


def test_v1_database_is_upgraded_without_losing_rows(tmp_path: Path) -> None:
    """模拟线上 v1 库：只有基线结构，迁移后数据保留、审计列补齐。"""
    db_path = tmp_path / "legacy.db"
    conn = migrate.connect(db_path)
    baseline = (Path(migrate.MIGRATIONS_DIR) / "0001_baseline.sql").read_text(encoding="utf-8")
    conn.executescript(baseline)
    conn.execute(
        "INSERT INTO shipment_items (shipment_id, asin, first_seen_at, last_updated_at, eta_date) "
        "VALUES ('FBA_OLD','B0OLD','2026-09-08T10:00:00+08:00','2026-09-08T10:00:00+08:00','2026-09-13')"
    )
    conn.execute(
        "INSERT INTO logistics_history (shipment_id, asin, created_at) VALUES ('FBA_OLD','B0OLD','x')"
    )
    conn.commit()
    conn.close()

    result = migrate.migrate(db_path)
    assert result.from_version == 0
    assert result.to_version == migrate.expected_version()

    conn = migrate.connect(db_path)
    try:
        row = conn.execute("SELECT asin, run_id FROM shipment_items").fetchone()
        history = conn.execute("SELECT count(*) AS n FROM logistics_history").fetchone()
    finally:
        conn.close()
    assert row["asin"] == "B0OLD"
    assert row["run_id"] == ""
    assert history["n"] == 1


def test_version_mismatch_is_rejected(tmp_path: Path) -> None:
    db_path = tmp_path / "old.db"
    migrate.migrate(db_path, target=1)
    with pytest.raises(SchemaMismatchError):
        migrate.verify(db_path)


def test_database_newer_than_code_is_rejected(tmp_path: Path) -> None:
    db_path = tmp_path / "future.db"
    migrate.migrate(db_path)
    conn = migrate.connect(db_path)
    conn.execute(f"PRAGMA user_version = {migrate.expected_version() + 5:d}")
    conn.commit()
    conn.close()
    with pytest.raises(SchemaMismatchError):
        migrate.migrate(db_path)
