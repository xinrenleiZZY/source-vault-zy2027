"""比价配置方案创建人、最后更新人审计字段。"""

import pytest

from app import config, store


def test_pricing_template_tracks_creator_and_last_updater(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    store.init_db()

    payload = {
        "name": "审计字段测试方案",
        "description": "",
        "search_mode": "keyword",
        "send_mode": "dry",
        "inquiry_count": 5,
        "slice_per_round": 1,
        "expected_price": None,
        "expected_price_note": "",
        "max_followups": 5,
        "duration_sec": 0,
        "reply_timeout_sec": 60,
    }
    created = store.create_pricing_template(payload, "creator-user")
    assert created["created_by"] == "creator-user"
    assert created["updated_by"] == "creator-user"
    assert created["search_mode"] == "keyword"
    assert created["max_followups"] == 5

    updated = store.update_pricing_template(
        created["id"],
        {**payload, "inquiry_count": 8, "search_mode": "image_keyword"},
        "editor-user",
    )
    assert updated["created_by"] == "creator-user"
    assert updated["updated_by"] == "editor-user"
    assert updated["inquiry_count"] == 8
    assert updated["search_mode"] == "image_keyword"

    with pytest.raises(ValueError):
        store.create_pricing_template(
            {**payload, "name": "超限追问方案", "max_followups": 6},
            "creator-user",
        )
