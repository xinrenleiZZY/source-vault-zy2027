from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    service_token: str
    service_name: str = "hr-attendance"
    service_version: str = "0.1.0"
    timezone: str = "Asia/Shanghai"
    scheduler_enabled: bool = False
    connector_sync_enabled: bool = True
    connector_sync_interval_hours: float = 6.0
    feishu_write_enabled: bool = False
    feishu_schedule_write_enabled: bool = False
    employee_query_token: str = ""

    def __post_init__(self) -> None:
        service_token = self.service_token.strip()
        if not service_token:
            raise RuntimeError(
                "HR_ATTENDANCE_SERVICE_TOKEN is required; refusing to start "
                "without service authentication"
            )
        object.__setattr__(self, "service_token", service_token)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv(
                "DATABASE_URL",
                "sqlite+pysqlite:///./hr_attendance.db",
            ),
            service_token=os.getenv("HR_ATTENDANCE_SERVICE_TOKEN", ""),
            scheduler_enabled=_env_bool("SCHEDULER_ENABLED", False),
            connector_sync_enabled=_env_bool(
                "CONNECTOR_SYNC_ENABLED",
                True,
            ),
            connector_sync_interval_hours=float(
                os.getenv("CONNECTOR_SYNC_INTERVAL_HOURS", "6")
            ),
            feishu_write_enabled=_env_bool("FEISHU_WRITE_ENABLED", False),
            feishu_schedule_write_enabled=_env_bool(
                "FEISHU_SCHEDULE_WRITE_ENABLED",
                _env_bool("FEISHU_WRITE_ENABLED", False),
            ),
            employee_query_token=os.getenv(
                "ATTENDANCE_EMPLOYEE_QUERY_TOKEN",
                "",
            ).strip(),
        )


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}
