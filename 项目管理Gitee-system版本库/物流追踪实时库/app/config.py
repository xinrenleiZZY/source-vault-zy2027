"""配置唯一来源（CR-6 / SR-1）。

- 用 `pydantic-settings` 解析环境变量与 `.env`；业务代码 MUST NOT 直接读 `os.environ`。
- 敏感项用 `SecretStr`，只在真正需要时 `.get_secret_value()`。
- 配置校验失败只报字段名与原因，禁止回显输入值（避免密码进入日志）。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import (
    AliasChoices,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.constants import AUTH_MODE_OPEN, AUTH_MODE_TOKEN

BASE_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_DB_PATH = BASE_DIR / "data" / "logistics.db"
_DEFAULT_LOG_DIR = BASE_DIR / "data" / "logs"
_DEFAULT_IMPORT_DIR = Path(r"E:\ZY2026\物流单跟踪\output")


class ConfigError(RuntimeError):
    """配置不合法。消息只含字段名与原因，不含输入值。"""


def _resolve_path(value: object, default: Path) -> Path:
    """空值回落默认；相对路径按项目根目录解析。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    path = Path(str(value))
    return path if path.is_absolute() else (BASE_DIR / path)


class Settings(BaseSettings):
    """全部可配置项。名称与 `.env.example` 一一对应。"""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
        populate_by_name=True,
    )

    # 运行环境
    app_env: str = Field(default="prod")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=7650, ge=1, le=65535)
    thread_pool_size: int = Field(default=32, ge=1, le=256)
    uvicorn_workers: int = Field(default=1, ge=1)

    # 数据
    # 兼容 v1 的 LOGISTICS_DB_PATH（.env.example 与 README 中的既有名称）
    db_path: Path = Field(
        default=_DEFAULT_DB_PATH,
        validation_alias=AliasChoices("LOGISTICS_DB_PATH", "DB_PATH"),
    )
    db_backend: str = Field(default="postgresql")
    database_url: SecretStr = SecretStr("")
    database_connect_timeout_seconds: int = Field(default=10, ge=1, le=60)
    arrival_offset_days: int = Field(default=14, ge=0, le=365)
    auto_migrate: bool = True

    # 令牌
    auth_mode: str = Field(default=AUTH_MODE_TOKEN)
    api_token: SecretStr = SecretStr("")
    push_token: SecretStr = SecretStr("")

    # 安全
    cors_origins: str = ""
    enable_docs: bool = False
    rate_limit_per_minute: int = Field(default=0, ge=0)
    max_request_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)

    # 业务边界
    max_asins: int = Field(default=200, ge=1)
    max_push_records: int = Field(default=20000, ge=1)
    import_dir: Path = _DEFAULT_IMPORT_DIR

    # 飞书多维表格成本表同步
    feishu_app_id: str = ""
    feishu_app_secret: SecretStr = SecretStr("")
    feishu_bitable_app_token: str = ""
    feishu_bitable_table_id: str = ""
    feishu_bitable_view_id: str = ""
    feishu_sync_enabled: bool = False
    feishu_sync_start_on_launch: bool = True
    feishu_sync_interval_minutes: int = Field(default=60, ge=1, le=1440)
    feishu_request_timeout_seconds: int = Field(default=30, ge=5, le=120)
    feishu_page_size: int = Field(default=500, ge=1, le=500)

    # 日志
    log_level: str = "INFO"
    log_dir: Path = _DEFAULT_LOG_DIR
    log_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    log_backup_count: int = Field(default=5, ge=0)

    @field_validator("db_path", "log_dir", "import_dir", mode="before")
    @classmethod
    def _paths(cls, value: object, info: object) -> Path:
        default = {
            "db_path": _DEFAULT_DB_PATH,
            "log_dir": _DEFAULT_LOG_DIR,
            "import_dir": _DEFAULT_IMPORT_DIR,
        }[getattr(info, "field_name", "db_path")]
        return _resolve_path(value, default)

    @field_validator("app_env")
    @classmethod
    def _app_env(cls, value: str) -> str:
        text = value.strip().lower()
        if text not in {"dev", "prod"}:
            raise ValueError("APP_ENV 只能是 dev 或 prod")
        return text

    @field_validator("db_backend")
    @classmethod
    def _db_backend(cls, value: str) -> str:
        text = value.strip().lower()
        if text not in {"postgresql", "sqlite"}:
            raise ValueError("DB_BACKEND 只能是 postgresql 或 sqlite")
        return text

    @field_validator("database_url", mode="before")
    @classmethod
    def _database_url(cls, value: object) -> str:
        text = str(value or "").strip()
        if text.startswith("postgres://"):
            text = "postgresql://" + text.removeprefix("postgres://")
        text = text.replace("postgresql+asyncpg://", "postgresql://", 1)
        text = text.replace("postgresql+psycopg://", "postgresql://", 1)
        return text

    @field_validator("log_level")
    @classmethod
    def _log_level(cls, value: str) -> str:
        text = value.strip().upper()
        if text not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL 取值不合法")
        return text

    @field_validator("auth_mode")
    @classmethod
    def _auth_mode(cls, value: str) -> str:
        text = value.strip().lower()
        if text not in {AUTH_MODE_TOKEN, AUTH_MODE_OPEN}:
            raise ValueError("AUTH_MODE 只能是 token 或 open")
        return text

    @model_validator(mode="after")
    def _single_worker(self) -> Settings:
        # 进程内锁 + 单实例文件锁的前提：worker 必须为 1（stacks/python-stdlib-sync.md §2.2）
        if self.uvicorn_workers != 1:
            raise ValueError(
                "UVICORN_WORKERS 必须为 1：本项目使用进程内锁与单实例文件锁，多 worker 会破坏并发保护"
            )
        return self

    # ---- 派生属性 ----
    @property
    def is_production(self) -> bool:
        return self.app_env == "prod"

    @property
    def api_token_value(self) -> str:
        return self.api_token.get_secret_value().strip()

    @property
    def push_token_value(self) -> str:
        return self.push_token.get_secret_value().strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def auth_enabled(self) -> bool:
        """令牌校验是否真正生效。"""
        return self.auth_mode == AUTH_MODE_TOKEN and bool(self.api_token_value)

    @property
    def auth_open(self) -> bool:
        """是否处于临时开放状态（显式降级，需登记例外）。"""
        return self.auth_mode == AUTH_MODE_OPEN

    @property
    def database_url_value(self) -> str:
        return self.database_url.get_secret_value().strip()

    @property
    def database_target(self) -> Path | str:
        return self.database_url_value if self.db_backend == "postgresql" else self.db_path

    @property
    def database_public_name(self) -> str:
        """可在日志与 doctor 输出中使用，不包含账号、密码或查询参数。"""
        if self.db_backend == "sqlite":
            return str(self.db_path)
        parsed = urlsplit(self.database_url_value)
        database = parsed.path.lstrip("/") or "<database>"
        host = parsed.hostname or "<host>"
        port = f":{parsed.port}" if parsed.port else ""
        return f"postgresql://{host}{port}/{database}"

    @property
    def feishu_app_secret_value(self) -> str:
        return self.feishu_app_secret.get_secret_value().strip()

    @property
    def feishu_sync_configured(self) -> bool:
        return all(
            (
                self.feishu_app_id.strip(),
                self.feishu_app_secret_value,
                self.feishu_bitable_app_token.strip(),
                self.feishu_bitable_table_id.strip(),
            )
        )


def _describe_validation_error(error: ValidationError) -> str:
    """只保留字段名与原因，丢弃 input_value（CR-6.5 / SR-6）。"""
    parts = []
    for item in error.errors():
        location = ".".join(str(piece) for piece in item.get("loc", ())) or "<root>"
        parts.append(f"{location}: {item.get('msg', '校验失败')}")
    return "; ".join(parts)


def load_settings(*, require_tokens: bool = True) -> Settings:
    """加载配置。校验失败抛 `ConfigError`（消息不含敏感输入值）。"""
    try:
        settings = Settings()
    except ValidationError as exc:
        raise ConfigError(f"配置校验失败：{_describe_validation_error(exc)}") from None

    if (
        require_tokens
        and settings.is_production
        and settings.auth_mode == AUTH_MODE_TOKEN
        and not settings.auth_enabled
    ):
        raise ConfigError(
            "生产环境必须配置 API_TOKEN（并可同时配置 PUSH_TOKEN）。"
            "如仅本机开发，请设置 APP_ENV=dev；如需临时开放，请显式设置 AUTH_MODE=open 并登记例外"
        )
    if settings.db_backend == "postgresql" and not settings.database_url_value:
        raise ConfigError("生产配置缺少 DATABASE_URL（DB_BACKEND=postgresql 时必填）")
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reset_settings_cache() -> None:
    """供测试使用：清空配置缓存。"""
    get_settings.cache_clear()


__all__ = ["BASE_DIR", "ConfigError", "Settings", "get_settings", "load_settings", "reset_settings_cache"]
