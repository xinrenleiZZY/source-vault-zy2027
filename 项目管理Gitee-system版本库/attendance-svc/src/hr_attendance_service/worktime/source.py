from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
import json
from typing import Any
from zoneinfo import ZoneInfo

from feishu_api.approval_read_endpoints import ApprovalReadEndpoints
from feishu_api.attendance import AttendanceApi
from feishu_api.attendance_endpoints import AttendanceEndpoints
from feishu_api.client import FeishuClient

from .models import EmployeeProfile
from .rules import approval_category

MAX_STATS_USERS = 200
MAX_STATS_ROWS = 1000
MAX_STATS_DAYS = 31
MAX_APPROVAL_DAYS = 30


@dataclass(slots=True)
class ApprovalCatalog:
    codes_by_category: dict[str, list[str]] = field(default_factory=dict)
    names_by_code: dict[str, str] = field(default_factory=dict)

    def add(self, code: str, name: str) -> None:
        if code not in self.names_by_code:
            self.names_by_code[code] = name
        category = approval_category(name)
        if not category:
            return
        values = self.codes_by_category.setdefault(category, [])
        if code not in values:
            values.append(code)


class FeishuWorktimeSource:
    """Read-only adapter for worktime facts. No approval or attendance writes exist here."""

    def __init__(self, client: FeishuClient) -> None:
        self.client = client
        self.attendance = AttendanceApi(client)
        self.attendance_endpoints = AttendanceEndpoints(client)
        self.approvals = ApprovalReadEndpoints(client)
        self.snapshot_recorder: Any = None

    def _record(
        self,
        source_type: str,
        source_key: str,
        request_payload: dict[str, Any],
        response_payload: dict[str, Any],
    ) -> None:
        if self.snapshot_recorder is not None:
            self.snapshot_recorder(
                source_type,
                source_key,
                request_payload,
                response_payload,
            )

    def list_groups(self) -> list[dict[str, Any]]:
        result = self.attendance.list_groups()
        self._record("attendance_groups", "all", {"page_size": 50}, {"group_list": result})
        return result

    def list_group_members(
        self,
        group_ids: list[str] | tuple[str, ...],
    ) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for group_id in group_ids:
            users = self.attendance.list_group_users(str(group_id))
            self._record(
                "attendance_group_members",
                str(group_id),
                {"group_id": str(group_id), "page_size": 50},
                {"users": users},
            )
            result[str(group_id)] = sorted(
                {
                    str(item["user_id"])
                    for item in users
                    if item.get("user_id")
                }
            )
        return result

    def batch_profiles(self, user_ids: list[str]) -> dict[str, EmployeeProfile]:
        profiles: dict[str, EmployeeProfile] = {}
        for offset in range(0, len(user_ids), 50):
            chunk = user_ids[offset : offset + 50]
            payload = self.client.request(
                "GET",
                "/open-apis/contact/v3/users/batch",
                query={"user_ids": chunk, "user_id_type": "user_id"},
            )
            items = (payload.get("data") or {}).get("items") or []
            self._record(
                "contact_users_batch",
                f"offset-{offset}",
                {"user_ids": chunk, "user_id_type": "user_id"},
                {"items": items},
            )
            for item in items:
                user_id = str(item.get("user_id") or "").strip()
                if not user_id:
                    continue
                status = item.get("status")
                resigned = bool(status.get("is_resigned")) if isinstance(status, dict) else False
                profiles[user_id] = EmployeeProfile(
                    employee_id=user_id,
                    user_id=user_id,
                    name=str(item.get("name") or user_id),
                    department_ids=tuple(
                        str(value)
                        for value in item.get("department_ids") or []
                        if value
                    ),
                    job_title=_job_title_name(item.get("job_title")),
                    status="RESIGNED" if resigned else "ACTIVE",
                    resigned=resigned,
                )
        return profiles

    def enrich_profiles_from_directory(
        self,
        profiles: dict[str, EmployeeProfile],
    ) -> dict[str, EmployeeProfile]:
        enriched = dict(profiles)
        departments = sorted(
            {
                department_id
                for profile in profiles.values()
                for department_id in profile.department_ids
            }
        )
        for department_id in departments:
            for employee in self._directory_employees(department_id):
                base = employee.get("base_info") or {}
                work = employee.get("work_info") or {}
                employee_id = str(
                    base.get("employee_id") or employee.get("employee_id") or ""
                ).strip()
                current = enriched.get(employee_id)
                if not current:
                    continue
                job_title = _job_title_name(work.get("job_title")) or current.job_title
                enriched[employee_id] = replace(current, job_title=job_title)
        return enriched

    def _directory_employees(self, department_id: str) -> list[dict[str, Any]]:
        conditions = [
            {
                "field": "base_info.departments.department_id",
                "operator": "eq",
                "value": json.dumps(department_id, ensure_ascii=False),
            },
            {
                "field": "work_info.staff_status",
                "operator": "eq",
                "value": "1",
            },
        ]
        body = {
            "filter": {"conditions": conditions},
            "required_fields": [
                "base_info.employee_id",
                "base_info.name.name",
                "work_info.job_number",
                "work_info.job_title.job_title_id",
                "work_info.job_title.job_title_name",
                "work_info.staff_status",
            ],
            "page_request": {"page_size": 100, "page_token": ""},
        }
        employees: list[dict[str, Any]] = []
        while True:
            payload = self.client.request(
                "POST",
                "/open-apis/directory/v1/employees/filter",
                query={
                    "employee_id_type": "employee_id",
                    "department_id_type": "open_department_id",
                },
                body=body,
            )
            data = payload.get("data") or {}
            employees.extend(data.get("employees") or [])
            page = data.get("page_response") or {}
            token = str(page.get("page_token") or data.get("page_token") or "")
            if not (page.get("has_more") or data.get("has_more")) or not token:
                break
            body["page_request"]["page_token"] = token
        return employees
    def stats_fields(self, start_date: date, end_date: date) -> list[dict[str, Any]]:
        payload = self.attendance_endpoints.query_stats_fields(
            {
                "locale": "zh",
                "stats_type": "daily",
                "start_date": int(start_date.strftime("%Y%m%d")),
                "end_date": int(end_date.strftime("%Y%m%d")),
            },
            employee_type="employee_id",
        )
        fields = (payload.get("user_stats_field") or {}).get("fields") or []
        self._record(
            "attendance_stats_fields",
            f"{start_date:%Y%m%d}-{end_date:%Y%m%d}",
            {"stats_type": "daily", "start_date": str(start_date), "end_date": str(end_date)},
            {"fields": fields},
        )
        return [
            child
            for group in fields
            for child in (group.get("child_fields") or [])
        ]

    def query_daily_stats(
        self,
        *,
        user_ids: list[str],
        start_date: date,
        end_date: date,
        operator_employee_id: str,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        rows: list[dict[str, Any]] = []
        invalid: list[str] = []
        span_days = (end_date - start_date).days + 1
        batch_size = min(MAX_STATS_USERS, max(1, MAX_STATS_ROWS // span_days))
        for offset in range(0, len(user_ids), batch_size):
            payload = self.attendance_endpoints.query_stats(
                {
                    "locale": "zh",
                    "stats_type": "daily",
                    "start_date": int(start_date.strftime("%Y%m%d")),
                    "end_date": int(end_date.strftime("%Y%m%d")),
                    "user_ids": user_ids[offset : offset + batch_size],
                    "need_history": True,
                    "current_group_only": False,
                    "user_id": operator_employee_id,
                },
                employee_type="employee_id",
            )
            batch_rows = payload.get("user_datas") or []
            self._record(
                "attendance_daily_stats",
                f"users-{offset}-{offset + len(user_ids[offset : offset + batch_size])}",
                {
                    "start_date": str(start_date),
                    "end_date": str(end_date),
                    "user_ids": user_ids[offset : offset + batch_size],
                    "operator_employee_id": operator_employee_id,
                },
                {
                    "user_datas": batch_rows,
                    "invalid_user_list": payload.get("invalid_user_list") or [],
                },
            )
            rows.extend(batch_rows)
            invalid.extend(str(item) for item in payload.get("invalid_user_list") or [])
        return rows, sorted(set(invalid))

    def discover_approval_catalog(self, user_ids: list[str]) -> ApprovalCatalog:
        catalog = ApprovalCatalog()
        for user_id in user_ids:
            payload = self.approvals.query_user_tasks(
                user_id=user_id,
                topic="3",
                page_size=200,
                user_id_type="user_id",
            )
            tasks = payload.get("tasks") or []
            self._record(
                "approval_user_tasks",
                user_id,
                {"user_id": user_id, "topic": "3"},
                {"tasks": tasks},
            )
            for task in tasks:
                code = str(task.get("definition_code") or "").strip()
                name = str(task.get("definition_name") or "").strip()
                if code and name:
                    catalog.add(code, name)
        return catalog

    def query_approval_instances(
        self,
        *,
        approval_code: str,
        period_start: date,
        period_end: date,
        timezone_name: str,
    ) -> list[dict[str, Any]]:
        zone = ZoneInfo(timezone_name)
        cursor = datetime.combine(
            period_start - timedelta(days=31),
            datetime.min.time(),
            zone,
        )
        horizon = datetime.combine(
            period_end + timedelta(days=32),
            datetime.min.time(),
            zone,
        )
        result: list[dict[str, Any]] = []
        page_index = 0
        while cursor < horizon:
            until = min(cursor + timedelta(days=MAX_APPROVAL_DAYS), horizon)
            page_token = ""
            while True:
                payload = self.approvals.query_instances(
                    approval_code=approval_code,
                    instance_status="APPROVED",
                    instance_start_time_from=str(int(cursor.timestamp() * 1000)),
                    instance_start_time_to=str(int(until.timestamp() * 1000)),
                    locale="zh-CN",
                    page_size=200,
                    page_token=page_token or None,
                    user_id_type="user_id",
                )
                page_index += 1
                page_rows = payload.get("instance_list") or []
                self._record(
                    "approval_instances",
                    f"{approval_code[:64]}-{page_index}",
                    {
                        "approval_code": approval_code,
                        "start_time_from": str(int(cursor.timestamp() * 1000)),
                        "start_time_to": str(int(until.timestamp() * 1000)),
                    },
                    {"instance_list": page_rows},
                )
                result.extend(page_rows)
                if not payload.get("has_more") or not payload.get("page_token"):
                    break
                page_token = str(payload["page_token"])
            cursor = until
        return result

    def get_approval_definition(self, approval_code: str) -> dict[str, Any]:
        result = self.approvals.get_approval(
            approval_code,
            locale="zh-CN",
            user_id_type="user_id",
            nested_mutable_group=True,
            with_option=True,
        )
        self._record(
            "approval_definition",
            approval_code,
            {"approval_code": approval_code},
            result,
        )
        return result

    def get_approval_instance(
        self,
        instance_code: str,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        result = self.approvals.get_instance(
            instance_code,
            locale="zh-CN",
            user_id=user_id,
            user_id_type="user_id",
            nested_mutable_group=True,
        )
        self._record(
            "approval_instance",
            instance_code,
            {"instance_code": instance_code},
            result,
        )
        return result


def _job_title_name(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return str(
            value.get("name")
            or value.get("job_title_name")
            or value.get("title")
            or ""
        ).strip()
    return ""
