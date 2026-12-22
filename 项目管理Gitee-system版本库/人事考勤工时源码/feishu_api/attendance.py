from __future__ import annotations

from .client import FeishuClient
from .attendance_endpoints import AttendanceEndpoints


class AttendanceApi:
    """Business-facing attendance API.

    This facade intentionally exposes read operations plus ``add_schedule``.
    Attendance-group and shift mutations are not available to business code.
    """

    WRITE_OPERATIONS = frozenset({"add_schedule"})

    def __init__(self, client: FeishuClient):
        self.client = client
        self.endpoints = AttendanceEndpoints(client)

    def list_groups(self) -> list[dict]:
        return self._list_pages(
            "/open-apis/attendance/v1/groups",
            "group_list",
        )

    def get_group(self, group_id: str) -> dict:
        return self.endpoints.get_group(group_id, dept_type="open_id")

    def list_group_users(self, group_id: str, *, page_size: int = 50) -> list[dict]:
        users: list[dict] = []
        page_token: str | None = None
        while True:
            data = self.endpoints.list_group_users(
                group_id,
                page_size=page_size,
                page_token=page_token,
            )
            users.extend(data.get("users") or [])
            page_token = data.get("page_token")
            if not data.get("has_more") or not page_token:
                break
        return users

    def list_shifts(self) -> list[dict]:
        return self._list_pages(
            "/open-apis/attendance/v1/shifts",
            "shift_list",
        )

    def get_shift(self, shift_id: str) -> dict:
        data = self.endpoints.get_shift(shift_id)
        return data.get("shift") or data

    def query_shift_by_name(self, shift_name: str) -> dict:
        data = self.endpoints.query_shift_by_name(shift_name)
        return data.get("shift") or data

    def query_schedules(
        self,
        *,
        group_id: str,
        user_ids: list[str],
        check_date_from: int,
        check_date_to: int,
        employee_type: str = "employee_id",
    ) -> list[dict]:
        """Query schedules without mutating attendance data."""
        if not user_ids:
            return []
        data = self.endpoints.query_schedule(
            {
                "user_ids": user_ids,
                "check_date_from": check_date_from,
                "check_date_to": check_date_to,
                "group_id": group_id,
            },
            employee_type=employee_type,
        )
        return data.get("user_daily_shifts") or []

    def add_schedule(
        self,
        *,
        group_id: str,
        daily_shifts: list[dict],
        operator_id: str,
    ) -> list[dict]:
        """Add schedules in batches of at most 50 records.

        Feishu exposes no physical schedule-delete endpoint. This method is the
        only attendance mutation intentionally exposed by the business facade.
        """
        if not daily_shifts:
            return []
        if not operator_id.strip():
            raise ValueError("operator_id is required for schedule writes")

        results: list[dict] = []
        for offset in range(0, len(daily_shifts), 50):
            data = self.endpoints.batch_create_schedule(
                group_id,
                daily_shifts[offset : offset + 50],
                operator_id=operator_id,
            )
            results.append(data or {})
        return results

    def _list_pages(self, path: str, item_key: str) -> list[dict]:
        items: list[dict] = []
        page_token: str | None = None
        while True:
            query: dict[str, str | int] = {"page_size": 50}
            if page_token:
                query["page_token"] = page_token
            payload = self.client.request("GET", path, query=query)
            if payload.get("code") != 0:
                raise RuntimeError(
                    f"Feishu attendance API failed: "
                    f"{payload.get('code')} {payload.get('msg')}"
                )
            data = payload.get("data") or {}
            items.extend(data.get(item_key) or [])
            page_token = data.get("page_token")
            if not data.get("has_more") or not page_token:
                break
        return items
