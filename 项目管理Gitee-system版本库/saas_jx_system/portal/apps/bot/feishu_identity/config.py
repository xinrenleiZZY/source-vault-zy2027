"""身份采集配置。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _csv_set(value: str) -> set[str]:
    return {item.strip() for item in value.split(",") if item.strip()}


@dataclass(frozen=True)
class IdentityConfig:
    app_id: str
    app_secret: str
    store_path: str
    allowed_chat_ids: set[str] = field(default_factory=set)
    campaign_id: str = "attendance_identity_20261127"
    api_base: str = "https://open.feishu.cn/open-apis"
    request_timeout: float = 8.0
    api_token: str = field(default="", repr=False)
    admin_password_hash: str = field(default="", repr=False)
    credentials_api_url: str = ""
    credentials_api_token: str = field(default="", repr=False)
    default_bot_name: str = "小汇助手(新)"
    active_bot_names: set[str] = field(default_factory=set)
    external_listener_app_ids: set[str] = field(default_factory=set)
    api_host: str = "0.0.0.0"
    api_port: int = 8088

    @classmethod
    def from_env(cls) -> "IdentityConfig":
        return cls(
            app_id=os.getenv("FEISHU_APP_ID", "").strip(),
            app_secret=os.getenv("FEISHU_APP_SECRET", "").strip(),
            store_path=os.getenv(
                "FEISHU_IDENTITY_STORE", "/data/feishu_identities.json"
            ).strip(),
            allowed_chat_ids=_csv_set(
                os.getenv("FEISHU_IDENTITY_ALLOWED_CHAT_IDS", "")
            ),
            campaign_id=os.getenv(
                "FEISHU_IDENTITY_CAMPAIGN_ID",
                "attendance_identity_20261127",
            ).strip(),
            api_base=os.getenv(
                "FEISHU_API_BASE", "https://open.feishu.cn/open-apis"
            ).rstrip("/"),
            request_timeout=float(
                os.getenv("FEISHU_IDENTITY_API_TIMEOUT", "8")
            ),
            api_token=os.getenv("FEISHU_IDENTITY_API_TOKEN", "").strip(),
            admin_password_hash=os.getenv(
                "FEISHU_IDENTITY_ADMIN_PASSWORD_HASH", ""
            ).strip(),
            credentials_api_url=os.getenv(
                "FEISHU_CREDENTIALS_API_URL", ""
            ).strip(),
            credentials_api_token=os.getenv(
                "FEISHU_CREDENTIALS_API_TOKEN", ""
            ).strip(),
            default_bot_name=os.getenv(
                "FEISHU_IDENTITY_DEFAULT_BOT_NAME",
                "小汇助手(新)",
            ).strip(),
            active_bot_names=_csv_set(
                os.getenv("FEISHU_IDENTITY_ACTIVE_BOTS", "")
            ),
            external_listener_app_ids=_csv_set(
                os.getenv("FEISHU_IDENTITY_EXTERNAL_LISTENER_APP_IDS", "")
            ),
            api_host=os.getenv("FEISHU_IDENTITY_API_HOST", "0.0.0.0").strip(),
            api_port=int(os.getenv("FEISHU_IDENTITY_API_PORT", "8088")),
        )
