"""配置与密钥治理测试：不得回显敏感输入值（CR-6.5 / SR-6）。"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import AliasChoices

from app.config import ConfigError, Settings, load_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """隔离开发机环境变量与 .env，避免测试互相污染（TS-2.3）。"""
    for name in (
        "APP_ENV",
        "APP_PORT",
        "APP_HOST",
        "API_TOKEN",
        "PUSH_TOKEN",
        "AUTH_MODE",
        "CORS_ORIGINS",
        "ENABLE_DOCS",
        "UVICORN_WORKERS",
        "DB_BACKEND",
        "DATABASE_URL",
        "LOGISTICS_DB_PATH",
        "ARRIVAL_OFFSET_DAYS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DB_BACKEND", "sqlite")


def test_production_without_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """生产环境缺少令牌必须启动失败（fastapi 栈 §2.5：无默认值、缺失即失败）。"""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("API_TOKEN", "")
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert "API_TOKEN" in str(excinfo.value)


def test_dev_allows_empty_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "dev")
    settings = load_settings()
    assert settings.app_env == "dev"
    assert settings.is_production is False


def test_auth_mode_open_allows_missing_token_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """临时开放：显式声明 AUTH_MODE=open 才允许生产环境无令牌启动。"""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("AUTH_MODE", "open")
    monkeypatch.setenv("API_TOKEN", "")
    settings = load_settings()
    assert settings.auth_open is True
    assert settings.auth_enabled is False
    assert settings.auth_mode == "open"


def test_auth_mode_invalid_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("AUTH_MODE", "whatever")
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert "AUTH_MODE" in str(excinfo.value)


def test_token_mode_with_token_means_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("AUTH_MODE", "token")
    monkeypatch.setenv("API_TOKEN", "tok-123456")
    settings = load_settings()
    assert settings.auth_enabled is True
    assert settings.auth_open is False


def test_validation_error_hides_input_value(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "super-secret-value-123"
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("APP_PORT", "not-a-port")
    monkeypatch.setenv("API_TOKEN", secret)
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    message = str(excinfo.value)
    assert "app_port" in message
    assert secret not in message


def test_workers_must_be_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("UVICORN_WORKERS", "4")
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert "UVICORN_WORKERS" in str(excinfo.value)


def test_relative_db_path_resolves_against_project_root() -> None:
    settings = Settings(_env_file=None, db_path="data/x.db")  # type: ignore[call-arg]
    assert settings.db_path.is_absolute()
    assert settings.db_path.name == "x.db"


def test_cors_origins_split() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, cors_origins="http://a.test, http://b.test ,"
    )
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_empty_cors_means_no_cross_origin() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.cors_origin_list == []


def test_token_is_secret() -> None:
    settings = Settings(_env_file=None, api_token="abc123")  # type: ignore[call-arg]
    assert "abc123" not in repr(settings)
    assert settings.api_token_value == "abc123"


def test_postgresql_url_is_secret_and_public_name_has_no_credentials() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        app_env="dev",
        db_backend="postgresql",
        database_url="postgresql://logistics:super-secret@db.example:7652/logistics",
    )
    assert "super-secret" not in repr(settings)
    assert settings.database_public_name == "postgresql://db.example:7652/logistics"


def test_asyncpg_style_database_url_is_normalized() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url="postgresql+asyncpg://logistics:pw@127.0.0.1:7652/logistics",
    )
    assert settings.database_url_value.startswith("postgresql://")


def test_feishu_secret_is_hidden_and_configuration_is_detected() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        feishu_app_id="app-id",
        feishu_app_secret="feishu-secret",
        feishu_bitable_app_token="app-token",
        feishu_bitable_table_id="table-id",
    )
    assert "feishu-secret" not in repr(settings)
    assert settings.feishu_app_secret_value == "feishu-secret"
    assert settings.feishu_sync_configured is True


def test_secure_defaults() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.enable_docs is False
    assert settings.cors_origin_list == []
    assert settings.max_request_bytes > 0
    assert settings.uvicorn_workers == 1


def test_legacy_db_path_env_name_is_honored(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """回归：LOGISTICS_DB_PATH 是 .env.example/README 承诺的配置名，必须生效。"""
    target = tmp_path / "custom" / "logistics.db"
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("LOGISTICS_DB_PATH", str(target))
    assert load_settings().db_path == target


def test_env_example_keys_all_map_to_fields() -> None:
    """配置项表与实现一致（CR-13）：.env.example 里的每个键都必须真的能被读取。

    这类"文档写了、代码没读"的漂移曾导致 CLI 工具误写生产库，必须由测试兜住。
    """
    env_example = (Path(__file__).resolve().parents[2] / ".env.example").read_text(encoding="utf-8")
    declared = {
        line.split("=", 1)[0].strip()
        for line in env_example.splitlines()
        if "=" in line and not line.strip().startswith("#")
    }
    assert declared

    supported: set[str] = set()
    for name, field in Settings.model_fields.items():
        alias = field.validation_alias
        if isinstance(alias, AliasChoices):
            supported.update(str(choice) for choice in alias.choices)
        else:
            supported.add(name.upper())
    missing = sorted(declared - supported)
    assert missing == [], f".env.example 中的配置项未被代码读取：{missing}"
