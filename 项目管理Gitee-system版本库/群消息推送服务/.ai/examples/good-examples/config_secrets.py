"""正例：配置唯一来源 + SecretStr + 校验失败不回显输入值 + 不含环境硬编码（CR-6 / SR-1 / SR-6）。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """配置缺失或非法。"""

    code = "CONFIG_ERROR"


class Settings(BaseSettings):
    """全部环境变量统一前缀，默认值即文档；环境相关值一律留空由 .env 提供。"""

    model_config = SettingsConfigDict(
        env_prefix="EX_",
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 必填：无默认值 → 缺失即启动失败（fail fast）
    api_username: str
    api_password: SecretStr

    # 可选：默认值安全，且不包含任何内网地址/账号/群 ID
    api_base_url: str = ""
    timeout_seconds: float = 30.0
    max_retries: int = 3
    page_size: int = 100
    output_file: Path = PROJECT_ROOT / "out" / "result.csv"
    log_dir: Path = PROJECT_ROOT / "logs"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """获取单例配置；失败时只暴露字段名与原因，绝不带出输入值。"""
    try:
        return Settings()
    except ValidationError as exc:
        # 关键：Pydantic 的 ValidationError 默认包含 input_value（即密码明文）
        raise ConfigError(f"配置校验失败: {_describe_errors(exc)}") from None


def _describe_errors(exc: ValidationError) -> str:
    """只保留 loc + msg，丢弃 input。"""
    return "；".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in exc.errors())


def redact(value: str, keep_head: int = 4, keep_tail: int = 2) -> str:
    """日志中打印标识类信息时使用（永不打印完整凭据）。"""
    if len(value) <= keep_head + keep_tail:
        return "*" * len(value)
    return f"{value[:keep_head]}{'*' * (len(value) - keep_head - keep_tail)}{value[-keep_tail:]}"


def demo_safe_logging() -> None:
    """演示：SecretStr 必须显式取值，且打印前脱敏。"""
    settings = get_settings()
    secret = settings.api_password.get_secret_value()
    print(f"账号={settings.api_username} 密码={redact(secret)}")  # 示例代码，生产用 logging
