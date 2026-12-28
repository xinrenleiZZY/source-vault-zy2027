"""Resolve the preferred Feishu recipient and bot without database access."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass

ATTENDANCE_APP_SECRET_ENVS = {
    "cli_aa7831f43a381cf5": "FEISHU_HR_REMINDER_APP_SECRET",
    "cli_aa7107f0e5385d3f": "FEISHU_JIUSHENG_ATTENDANCE_APP_SECRET",
    "cli_aa7104336f381c0d": "FEISHU_XUYU_ATTENDANCE_APP_SECRET",
    "cli_aa710b1a97785c04": "FEISHU_JIUHUI_ATTENDANCE_APP_SECRET",
    "cli_aa7107792ef89cf5": "FEISHU_SENXUDA_ATTENDANCE_APP_SECRET",
}
COMPANY_DEFAULT_ATTENDANCE_APP_IDS = {
    "C_HUANRONG": "cli_aa7831f43a381cf5",
    "C_JIUSHENG": "cli_aa7107f0e5385d3f",
    "C_XUYU": "cli_aa7104336f381c0d",
    "C_JIUHUI": "cli_aa710b1a97785c04",
    "C_SENXUDA": "cli_aa7107792ef89cf5",
}


@dataclass(frozen=True)
class FeishuTarget:
    open_id: str
    source: str
    app_id: str | None = None
    app_secret: str | None = None
    configuration_error: str | None = None


def employee_feishu_target(
    details: object,
    company_id: str | None,
) -> FeishuTarget | None:
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    if not isinstance(details, dict):
        return None
    open_id = str(details.get("open_id") or "").strip()
    if not open_id:
        return None
    app_id = str(details.get("open_id_app_id") or "").strip()
    if not app_id:
        app_id = COMPANY_DEFAULT_ATTENDANCE_APP_IDS.get(
            str(company_id or "").strip(),
            "",
        )
    env_name = ATTENDANCE_APP_SECRET_ENVS.get(app_id)
    secret = os.getenv(env_name, "").strip() if env_name else ""
    configuration_error = None
    if not app_id:
        configuration_error = "员工信息缺少考勤机器人 App ID"
    elif not env_name:
        configuration_error = f"未识别人事考勤机器人应用 {app_id}"
    elif not secret:
        configuration_error = f"考勤机器人发送凭据未配置（{env_name}）"
    return FeishuTarget(
        open_id=open_id,
        source="employee_binding",
        app_id=app_id or None,
        app_secret=secret or None,
        configuration_error=configuration_error,
    )


def select_feishu_target(
    notification_open_id: str | None,
    employee_record: tuple[str, object] | None,
) -> FeishuTarget | None:
    """Select notification binding first, then the company attendance bot."""
    if notification_open_id:
        return FeishuTarget(
            open_id=notification_open_id,
            source="notification_binding",
        )
    if employee_record is not None:
        company_id, details = employee_record
        return employee_feishu_target(details, company_id)
    return None
