from app import config, store


def test_feishu_config_is_persisted_and_secret_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    app = store.create_feishu_app("cli_test", "测试机器人", "super-secret")
    group = store.upsert_feishu_group("oc_test", "测试群")
    cfg = store.update_feishu_config({
        "default_chat_id": "oc_test",
        "alert_chat_ids": ["oc_test"],
        "group_whitelist": ["oc_test"],
        "receive_id_type": "chat_id",
    })

    assert app["app_id"] == "cli_test"
    assert "secret" not in app
    assert store.get_feishu_app_credentials("cli_test")["app_secret"] == "super-secret"
    assert group["chat_id"] == "oc_test"
    assert cfg["default_chat_id"] == "oc_test"
    assert cfg["alert_chat_ids"] == ["oc_test"]


def test_campaign_feishu_binding_is_persisted(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()

    store.set_campaign_feishu(42, "cli_test", "oc_test")

    assert store.get_campaign_feishu(42)["feishu_app_id"] == "cli_test"
    assert store.get_campaign_feishu(42)["feishu_chat_id"] == "oc_test"
