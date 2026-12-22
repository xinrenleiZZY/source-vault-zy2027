"""飞书监听服务配置。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import jxspace_storage


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ValueError(f"{name} 必须是整数") from exc


def _parse_weekdays(raw: str) -> frozenset[int]:
    try:
        days = frozenset(int(item.strip()) for item in raw.split(",") if item.strip())
    except ValueError as exc:
        raise ValueError("FEISHU_LISTENER_WEEKDAYS 必须是 1-7 的逗号分隔数字") from exc
    if not days or any(day < 1 or day > 7 for day in days):
        raise ValueError("FEISHU_LISTENER_WEEKDAYS 必须是 1-7 的逗号分隔数字")
    return days


@dataclass(frozen=True)
class RuntimeConfig:
    settings_file: Path
    bot_app_id: str
    target_chat_ids: frozenset[str]
    data_dir: Path
    heartbeat_file: Path
    timezone_name: str
    start_hour: int
    end_hour: int
    weekdays: frozenset[int]
    poll_seconds: int
    restart_seconds: int
    product_service_url: str
    product_service_token: str
    identity_api_url: str
    identity_api_token: str
    always_connected: bool
    max_runtime_seconds: int

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    def is_active(self, now: datetime) -> bool:
        local_now = now.astimezone(self.timezone)
        iso_weekday = local_now.isoweekday()
        local_time = local_now.time()
        return (
            iso_weekday in self.weekdays
            and time(self.start_hour, 0) <= local_time < time(self.end_hour, 0)
        )


def load_config() -> RuntimeConfig:
    data_root = Path(os.getenv("JXSPACE_DATA_DIR", "/app/data"))
    data_dir = Path(os.getenv("FEISHU_LISTENER_DATA_DIR", "/app/listener-data"))
    settings_file = jxspace_storage.path(
        "framework",
        "settings.json",
        local_root=data_root,
    )
    timezone_name = os.getenv("FEISHU_LISTENER_TIMEZONE", "Asia/Shanghai").strip()
    start_hour = _env_int("FEISHU_LISTENER_START_HOUR", 8)
    end_hour = _env_int("FEISHU_LISTENER_END_HOUR", 10)
    if not (0 <= start_hour < end_hour <= 24):
        raise ValueError("长连接窗口必须满足 0 <= 开始小时 < 结束小时 <= 24")

    return RuntimeConfig(
        settings_file=settings_file,
        bot_app_id=os.getenv(
            "FEISHU_LISTENER_APP_ID", "cli_aa63224f03381d0f"
        ).strip(),
        target_chat_ids=frozenset(
            item.strip()
            for item in os.getenv(
                "FEISHU_LISTENER_CHAT_IDS",
                os.getenv(
                    "FEISHU_LISTENER_CHAT_ID",
                    "oc_573f1235277381b02df28ba6c2f01609",
                ),
            ).split(",")
            if item.strip()
        ),
        data_dir=data_dir,
        heartbeat_file=data_dir / "heartbeat.json",
        timezone_name=timezone_name,
        start_hour=start_hour,
        end_hour=end_hour,
        weekdays=_parse_weekdays(os.getenv("FEISHU_LISTENER_WEEKDAYS", "1,2,3,4,5")),
        poll_seconds=max(1, _env_int("FEISHU_LISTENER_POLL_SECONDS", 10)),
        restart_seconds=max(5, _env_int("FEISHU_LISTENER_RESTART_SECONDS", 60)),
        product_service_url=os.getenv(
            "FEISHU_LISTENER_PRODUCT_URL", "http://product-service:8000"
        ).rstrip("/"),
        product_service_token=os.getenv("FEISHU_LISTENER_PRODUCT_TOKEN", "").strip(),
        identity_api_url=os.getenv(
            "FEISHU_LISTENER_IDENTITY_API_URL", ""
        ).strip().rstrip("/"),
        identity_api_token=os.getenv(
            "FEISHU_LISTENER_IDENTITY_API_TOKEN", ""
        ).strip(),
        always_connected=os.getenv(
            "FEISHU_LISTENER_ALWAYS_CONNECTED", "false"
        ).strip().lower() in ("1", "true", "yes", "on"),
        max_runtime_seconds=max(
            0, _env_int("FEISHU_LISTENER_MAX_RUNTIME_SECONDS", 0)
        ),
    )
