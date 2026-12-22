"""通知按账号隔离，并支持已读/确认状态。"""

from app import config, db, store


def test_notifications_are_scoped_by_account(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    item = store.upsert_notification("alice", {
        "id": "notice-1",
        "type": "info",
        "title": "测试通知",
        "description": "只属于 alice",
    })
    assert item["read"] is False
    assert len(store.list_notifications("alice")) == 1
    assert store.list_notifications("bob") == []

    assert store.acknowledge_notification("alice", "notice-1") is True
    acknowledged = store.list_notifications("alice")[0]
    assert acknowledged["read"] is True
    assert acknowledged["acknowledged"] is True
    assert "notice-1" in store.list_dismissed_notification_ids("alice")

    store.upsert_notification("alice", {
        "id": "notice-2",
        "type": "warning",
        "title": "未读通知",
    })
    assert store.clear_read_notifications("alice") == 1
    remaining = store.list_notifications("alice")
    assert [item["id"] for item in remaining] == ["notice-2"]
    assert "notice-1" in store.list_dismissed_notification_ids("alice")
    assert remaining[0]["read"] is False

    # 后台轮询会用相同 ID 再次 upsert；清理后的通知必须保持隐藏。
    store.upsert_notification("alice", {
        "id": "notice-1",
        "type": "error",
        "title": "轮询再次推送",
    })
    remaining = store.list_notifications("alice")
    assert [item["id"] for item in remaining] == ["notice-2"]


def test_postgres_sql_compatibility_translation():
    sql = (
        "SELECT GROUP_CONCAT(DISTINCT phrase_id), "
        "json_extract(payload, '$.step_id') FROM jobs WHERE type = ?"
    )
    translated = db._translate_sql(sql)
    assert "string_agg(DISTINCT phrase_id, ',')" in translated
    assert "(payload::jsonb ->> 'step_id')" in translated
    assert "%s" in translated
    assert "LIKE '%%' ||" in db._translate_sql(
        "SELECT * FROM t WHERE name LIKE '%' || ?"
    )


def test_news_sync_and_clear_read_keep_cursor(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api-news.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    news = [
        {
            "id": 11,
            "epoch": 1_700_000_000_000,
            "conv": "客户甲",
            "text": "单价、起订量",
            "descr": "比价表新增 2 项字段",
        },
        {
            "id": 12,
            "epoch": 1_700_000_001_000,
            "conv": "客户乙",
            "text": "运费",
            "descr": "比价表新增 1 项字段",
        },
    ]
    synced = store.sync_news_notifications("alice", news)
    assert len(synced) == 2
    assert {item["id"] for item in synced} == {
        "dashboard-news:11", "dashboard-news:12",
    }
    assert store.sync_news_notifications("alice", news) == []

    assert store.mark_all_notifications_read("alice") == 2
    assert store.clear_read_notifications("alice") == 2
    assert store.list_notifications("alice") == []

    # 游标保留：清理已读后，旧事件不会再次同步进通知。
    assert store.sync_news_notifications("alice", news) == []

    newer = [{
        "id": 13,
        "epoch": 1_700_000_002_000,
        "conv": "客户丙",
        "text": "打样工期",
        "descr": "比价表新增 1 项字段",
    }]
    assert len(store.sync_news_notifications("alice", newer)) == 1
    assert len(store.list_notifications("alice")) == 1
