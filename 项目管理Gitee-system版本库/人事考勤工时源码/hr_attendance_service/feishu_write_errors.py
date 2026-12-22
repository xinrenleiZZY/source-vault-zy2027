from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from feishu_api.attendance_endpoints import (
    FeishuAttendanceError,
    FeishuScheduleNotEffectiveError,
)


def _format_feishu_date(value: Any) -> str:
    text = str(value)
    if len(text) != 8 or not text.isdigit():
        return text
    try:
        return datetime.strptime(text, "%Y%m%d").date().isoformat()
    except ValueError:
        return text


def _parse_unresolved_rows(raw_message: Any) -> dict[str, list[str]]:
    if not isinstance(raw_message, str):
        return {}
    try:
        payload = json.loads(raw_message)
    except (TypeError, ValueError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {
        str(user_id): [
            _format_feishu_date(value)
            for value in (dates if isinstance(dates, list) else [dates])
        ]
        for user_id, dates in payload.items()
    }


def explain_schedule_write_error(
    exc: Exception,
    *,
    employees_by_user_id: dict[str, Any],
    group_names: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Convert Feishu schedule errors into persisted, user-readable records."""

    if isinstance(exc, FeishuScheduleNotEffectiveError):
        unresolved = _parse_unresolved_rows(exc.raw_message)
        errors: list[dict[str, Any]] = []
        for user_id, dates in unresolved.items():
            employee = employees_by_user_id.get(user_id)
            group_id = (
                getattr(employee, "attendance_group_id", None)
                if employee
                else None
            )
            errors.append(
                {
                    "code": "FEISHU_SCHEDULE_NOT_EFFECTIVE",
                    "message": "飞书返回部分人员或日期未生效",
                    "reason": (
                        "人员未加入目标考勤组、考勤组与人员不匹配，"
                        "或目标日期不接受排班；请先核验飞书考勤组成员。"
                    ),
                    "employee_id": (
                        getattr(employee, "attendance_employee_id", None)
                        if employee
                        else None
                    ),
                    "user_id": user_id,
                    "employee_name": (
                        getattr(employee, "employee_name", None)
                        if employee
                        else None
                    ),
                    "group_id": group_id,
                    "group_name": group_names.get(group_id or "", group_id),
                    "dates": dates,
                    "raw_message": str(exc.raw_message),
                }
            )
        if errors:
            return errors, {
                "ok": False,
                "error_type": type(exc).__name__,
                "error_code": exc.code,
                "raw_message": exc.raw_message,
            }

    code = exc.code if isinstance(exc, FeishuAttendanceError) else None
    raw_message = (
        exc.raw_message if isinstance(exc, FeishuAttendanceError) else str(exc)
    )
    reason = (
        "飞书接口返回错误，请检查机器人权限、飞书操作人和考勤配置。"
        if code is not None
        else "无法连接飞书或飞书接口调用失败，请检查网络、机器人凭证后重试。"
    )
    return (
        [
            {
                "code": "FEISHU_SCHEDULE_WRITE_FAILED",
                "message": str(exc),
                "reason": reason,
                "raw_message": str(raw_message),
            }
        ],
        {
            "ok": False,
            "error_type": type(exc).__name__,
            "error_code": code,
            "raw_message": raw_message,
        },
    )
