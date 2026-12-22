"""系统配置：全部通过环境变量注入，避免硬编码密钥。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ===== 应用信息 =====
    app_name: str = "HZX-定时唤醒"
    app_version: str = "V5.4.0"
    developer: str = "IT-钟"
    phone: str = "18072740843"

    # ===== 数据库 =====
    database_url: str = "postgresql+psycopg2://hzx:hzx123456@localhost:5432/hzx_scheduler"

    # ===== 时区 / 调度 =====
    timezone: str = "Asia/Shanghai"
    scheduler_interval_seconds: int = 10
    # Docker 部署时可填写宿主机可见 IP；留空则自动探测当前执行机器 IP
    machine_ip: str = ""

    # ===== 飞书默认 Webhook（可选，留空则必须由任务/设置提供）=====
    default_webhook_url: str = ""
    default_webhook_secret: str = ""

    # ===== 邮件（QQ 邮箱）=====
    smtp_host: str = "smtp.qq.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    error_report_email: str = ""

    # ===== 备份 =====
    data_dir: str = "/app/data"
    backup_keep_days: int = 30

    # ===== 服务 =====
    host: str = "0.0.0.0"
    port: int = 6100
    app_public_base_url: str = "http://192.168.40.194:6100"
    cors_origins: str = "http://192.168.40.194:6100,http://localhost:6130"

    # ===== 企业门户 JWT / SSO =====
    portal_public_base_url: str = "http://192.168.40.194:6690"
    portal_api_base_url: str = "http://192.168.40.194:6681"
    portal_login_url: str = "http://192.168.40.194:6690/login"
    portal_logout_url: str = "http://192.168.40.194:6690/logout"
    portal_jwks_url: str = (
        "http://192.168.40.194:6681/api/v1/iam/.well-known/jwks.json"
    )
    portal_issuer: str = "portal"
    portal_audience: str = "portal"
    portal_timeout_seconds: float = 10.0
    portal_allowed_roles: str = ""

    # ===== 外部应用会话 =====
    sso_callback_url: str = "http://192.168.40.194:6100/api/auth/sso/callback"
    app_session_cookie: str = "hzx_app_session"
    app_state_cookie: str = "hzx_sso_state"
    app_cookie_secure: bool = False
    app_cookie_samesite: str = "lax"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
