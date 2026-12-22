import pytest

from app import ai_catalog, config, store


def _init(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_DB", tmp_path / "api.db")
    monkeypatch.setattr(config, "DATABASE_URL", "")
    store.init_db()


def test_ai_provider_model_secret_and_routes(tmp_path, monkeypatch):
    _init(tmp_path, monkeypatch)

    provider = store.upsert_ai_provider(
        "openai",
        "OpenAI GPT",
        "https://api.openai.com/v1",
        api_key="sk-test-secret",
    )
    assert provider["provider_id"] == "openai"
    assert provider["has_api_key"] is True
    assert "secret" not in str(provider)

    first = store.create_ai_model({
        "provider_id": "openai",
        "model_key": "gpt-4.1-mini",
        "display_name": "GPT-4.1 Mini",
        "context_window": 1_000_000,
        "max_output_tokens": 8192,
        "supports_vision": True,
        "supports_json": True,
        "is_default": True,
    })
    second = store.create_ai_model({
        "provider_id": "openai",
        "model_key": "gpt-4.1",
        "display_name": "GPT-4.1",
        "context_window": 1_000_000,
        "max_output_tokens": 8192,
        "supports_vision": True,
        "supports_json": True,
    })

    assert first["is_default"] is True
    assert second["is_default"] is False
    assert store.get_default_ai_model()["id"] == first["id"]
    routes = store.update_ai_model_routes({"product_screen": second["id"]})
    assert routes["product_screen"] == second["id"]
    assert store.resolve_ai_model("product_screen")["id"] == second["id"]
    assert store.resolve_ai_model("compose_reply")["id"] == first["id"]

    credentials = store.get_ai_provider_credentials("openai")
    assert credentials["api_key"] == "sk-test-secret"
    assert all("api_key" not in item for item in store.list_ai_providers())

    with pytest.raises(ValueError, match="路由"):
        store.delete_ai_model(second["id"])
    with pytest.raises(ValueError, match="默认模型"):
        store.delete_ai_model(first["id"])


def test_openai_preset_tracks_gpt6_model_family():
    openai = ai_catalog.preset("openai")
    assert openai is not None
    assert ai_catalog.AI_ROUTE_LABELS["campaign_preflight"] == "任务启动前需求预检"
    assert "campaign_preflight" in store.AI_ROUTE_KEYS
    assert {
        "gpt-6.1-sol",
        "gpt-6-astra",
        "gpt-6-luna",
        "gpt-6.1-terra",
    }.issubset(set(openai["models"]))


def test_account_preferences_are_scoped_and_validated(tmp_path, monkeypatch):
    _init(tmp_path, monkeypatch)

    admin = store.get_user_preferences("admin", 1)
    gm = store.get_user_preferences("gm", 2)
    assert admin["theme"] == "system"
    assert admin["timezone"] == "Asia/Shanghai"
    assert gm["language"] == "system"

    updated = store.update_user_preferences("admin", 1, {
        "theme": "dark",
        "language": "ja-JP",
        "timezone": "America/New_York",
        "task_notifications": False,
        "recent_event_notifications": False,
    })
    assert updated["theme"] == "dark"
    assert updated["language"] == "ja-JP"
    assert updated["timezone"] == "America/New_York"
    assert updated["task_notifications"] is False
    assert store.get_user_preferences("gm", 2)["theme"] == "system"

    with pytest.raises(ValueError, match="语言"):
        store.update_user_preferences("admin", 1, {"language": "fr-FR"})
    with pytest.raises(ValueError, match="时区"):
        store.update_user_preferences("admin", 1, {"timezone": "Mars/Olympus"})
