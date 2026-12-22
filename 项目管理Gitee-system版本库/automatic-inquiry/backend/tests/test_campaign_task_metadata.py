"""任务对外编号与门户操作人元数据回归测试。"""

import sqlite3
from datetime import datetime, timezone

from app import TASK_NO_VERSION_CODE, config, store


def _ms(year: int, month: int, day: int, hour: int) -> int:
    return int(
        datetime(year, month, day, hour, tzinfo=timezone.utc).timestamp()
        * 1000
    )


def test_task_number_and_portal_operators(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    items = [
        {
            "id": 102,
            "account_id": "no2",
            "created_at": _ms(2026, 11, 7, 2),
        },
        {
            "id": 101,
            "account_id": "no2",
            "created_at": _ms(2026, 11, 7, 1),
        },
    ]
    metadata = store.attach_campaign_metadata(items)

    assert metadata[101]["task_no"] == f"A{TASK_NO_VERSION_CODE}_NO2_20261107_inquiry001"
    assert metadata[102]["task_no"] == f"A{TASK_NO_VERSION_CODE}_NO2_20261107_inquiry002"
    assert metadata[101]["task_short_no"] == "#inquiry001"
    assert metadata[102]["task_short_no"] == "#inquiry002"

    created = store.record_campaign_created(
        101,
        "no2",
        _ms(2026, 11, 7, 1),
        "portal.user",
        "门户用户",
    )
    assert created["created_by"] == "portal.user"
    assert created["created_by_name"] == "门户用户"

    launched = store.record_campaign_launched(
        101,
        "no2",
        _ms(2026, 11, 7, 1),
        "starter.one",
        "发起人一",
    )
    assert launched["launched_by"] == "starter.one"
    assert launched["launched_by_name"] == "发起人一"

    launched_again = store.record_campaign_launched(
        101,
        "no2",
        _ms(2026, 11, 7, 1),
        "starter.two",
        "发起人二",
    )
    assert launched_again["launched_by"] == "starter.one"

    other_account = [{
        "id": 201,
        "account_id": "no1",
        "created_at": _ms(2026, 11, 7, 1),
    }]
    store.attach_campaign_metadata(other_account)
    assert other_account[0]["task_no"] == f"A{TASK_NO_VERSION_CODE}_NO1_20261107_inquiry001"

    next_day_same_account = [{
        "id": 103,
        "account_id": "no2",
        "created_at": _ms(2026, 11, 8, 1),
    }]
    store.attach_campaign_metadata(next_day_same_account)
    assert next_day_same_account[0]["task_no"] == (
        f"A{TASK_NO_VERSION_CODE}_NO2_20261108_inquiry003"
    )


def test_daily_counter_upgrades_to_account_counter(tmp_path, monkeypatch):
    api_db = tmp_path / "legacy-api.db"
    with sqlite3.connect(str(api_db)) as conn:
        conn.execute(
            "CREATE TABLE campaign_task_counters("
            "account_id TEXT NOT NULL, task_date TEXT NOT NULL, last_seq INTEGER NOT NULL, "
            "PRIMARY KEY(account_id, task_date))"
        )
        conn.executemany(
            "INSERT INTO campaign_task_counters(account_id, task_date, last_seq) "
            "VALUES (?,?,?)",
            [("NO2", "20261106", 3), ("NO2", "20261107", 7)],
        )

    monkeypatch.setattr(config, "API_DB", api_db)
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    rows = [{
        "id": 301,
        "account_id": "no2",
        "created_at": _ms(2026, 11, 8, 1),
    }]
    store.attach_campaign_metadata(rows)
    assert rows[0]["task_no"].endswith("_20261108_inquiry008")


def test_existing_task_numbers_are_renumbered_per_account(tmp_path, monkeypatch):
    api_db = tmp_path / "renumber-api.db"
    with sqlite3.connect(str(api_db)) as conn:
        conn.execute(
            "CREATE TABLE campaign_metadata("
            "campaign_id INTEGER PRIMARY KEY, task_no TEXT NOT NULL UNIQUE, "
            "created_by TEXT DEFAULT '', created_by_name TEXT DEFAULT '', "
            "launched_by TEXT DEFAULT '', launched_by_name TEXT DEFAULT '', "
            "created_at INTEGER, launched_at INTEGER)"
        )
        conn.execute(
            "CREATE TABLE campaign_accounts("
            "campaign_id INTEGER PRIMARY KEY, account_id TEXT NOT NULL, "
            "updated_at INTEGER NOT NULL)"
        )
        metadata_rows = [
            (1, "A112_NO1_20261106_inquiry001", _ms(2026, 11, 6, 1)),
            (2, "A112_NO1_20261107_inquiry001", _ms(2026, 11, 7, 1)),
            (3, "A112_NO1_20261107_inquiry002", _ms(2026, 11, 7, 2)),
        ]
        conn.executemany(
            "INSERT INTO campaign_metadata("
            "campaign_id, task_no, created_at) VALUES (?,?,?)",
            metadata_rows,
        )
        conn.executemany(
            "INSERT INTO campaign_accounts(campaign_id, account_id, updated_at) "
            "VALUES (?,?,?)",
            [(cid, "no1", 0) for cid, _task_no, _created_at in metadata_rows],
        )

    monkeypatch.setattr(config, "API_DB", api_db)
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()
    with sqlite3.connect(str(api_db)) as conn:
        task_nos = [
            row[0]
            for row in conn.execute(
                "SELECT task_no FROM campaign_metadata ORDER BY created_at, campaign_id"
            )
        ]
        counter = conn.execute(
            "SELECT last_seq FROM campaign_task_counters WHERE account_id='NO1'"
        ).fetchone()[0]
    assert task_nos == [
        "A112_NO1_20261106_inquiry001",
        "A112_NO1_20261107_inquiry002",
        "A112_NO1_20261107_inquiry003",
    ]
    assert counter == 3
