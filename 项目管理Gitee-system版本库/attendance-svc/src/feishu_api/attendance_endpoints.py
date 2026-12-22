"""飞书考勤 attendance-v1 请求构造方法包（默认不联网）。

设计目标
--------
* 先把「方法 + 路径 + 查询参数 + 请求体」标准地构造出来，供人工核对与单测；
* 真正对接时，只需传入 ``FeishuClient``，同样的方法调用即会发起请求并返回 ``data``；
* 默认 ``client=None`` 时为 dry-run，只返回 :class:`AttendanceRequest`，不触碰网络。

用法::

    from feishu_api.attendance_endpoints import AttendanceEndpoints

    ep = AttendanceEndpoints()                 # dry-run
    req = ep.batch_create_schedule(group_id="673...", user_daily_shifts=[...])

    # 对接后：
    # ep = AttendanceEndpoints(client=FeishuClient(app))
    # data = ep.batch_create_schedule(...)

路径以官方 attendance-v1 文档为准；详见 ``docs/飞书考勤API清单.md``。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from .client import FeishuClient


PREFIX = "/open-apis/attendance/v1"
DEFAULT_EMPLOYEE_TYPE = "employee_id"


class FeishuAttendanceError(RuntimeError):
    """Structured attendance API error retained for audit and diagnostics."""

    def __init__(
        self,
        message: str,
        *,
        code: int | str | None = None,
        raw_message: Any = None,
    ):
        super().__init__(message)
        self.code = code
        self.raw_message = raw_message


class FeishuScheduleNotEffectiveError(FeishuAttendanceError):
    """Feishu accepted the request but rejected one or more user/date rows."""


@dataclass(frozen=True, slots=True)
class AttendanceRequest:
    """一次考勤 API 调用的完整描述（不包含 token）。"""

    method: str
    path: str
    query: dict[str, Any] = field(default_factory=dict)
    body: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "query": self.query,
            "body": self.body,
        }


class AttendanceEndpoints:
    """按资源分组的 attendance-v1 接口方法集合。

    ``client`` 为空时所有方法返回 :class:`AttendanceRequest`（dry-run）；
    传入 ``FeishuClient`` 时方法会真实调用并返回响应体中的 ``data``。
    """

    def __init__(self, client: "FeishuClient | None" = None):
        self.client = client

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    def _finish(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        strict_schedule_msg: bool = False,
    ) -> "AttendanceRequest | dict":
        request = AttendanceRequest(
            method=method,
            path=path,
            query={key: value for key, value in (query or {}).items() if value is not None},
            body=body,
        )
        if self.client is None:
            return request

        payload = self.client.request(
            method,
            request.path,
            query=request.query or None,
            body=request.body,
        )
        code = payload.get("code")
        if code != 0:
            raise FeishuAttendanceError(
                f"Feishu attendance API failed: {code} {payload.get('msg')}",
                code=code,
                raw_message=payload.get("msg"),
            )
        if strict_schedule_msg and _schedule_not_effective(payload.get("msg")):
            raise FeishuScheduleNotEffectiveError(
                f"attendance schedule partially not effective: {payload.get('msg')}",
                code=code,
                raw_message=payload.get("msg"),
            )
        return payload.get("data")

    @staticmethod
    def _employee_query(employee_type: str | None, **extra: Any) -> dict[str, Any]:
        query = {"employee_type": employee_type or DEFAULT_EMPLOYEE_TYPE}
        query.update(extra)
        return query

    # ------------------------------------------------------------------ #
    # 1. 考勤班次
    # ------------------------------------------------------------------ #
    def create_shift(
        self,
        shift: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """创建班次。``shift`` 为官方请求体，如 ``{"shift_name": "A班", ...}``。"""
        return self._finish(
            "POST",
            f"{PREFIX}/shifts",
            query=self._employee_query(employee_type),
            body=shift,
        )

    def delete_shift(self, shift_id: str) -> "AttendanceRequest | dict":
        return self._finish("DELETE", f"{PREFIX}/shifts/{shift_id}")

    def get_shift(
        self,
        shift_id: str,
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        return self._finish(
            "GET",
            f"{PREFIX}/shifts/{shift_id}",
            query=self._employee_query(employee_type),
        )

    def query_shift_by_name(
        self,
        shift_name: str,
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        return self._finish(
            "POST",
            f"{PREFIX}/shifts/query",
            query=self._employee_query(employee_type),
            body={"shift_name": shift_name},
        )

    def list_shifts(
        self,
        *,
        page_size: int = 50,
        page_token: str | None = None,
    ) -> "AttendanceRequest | dict":
        return self._finish(
            "GET",
            f"{PREFIX}/shifts",
            query={"page_size": page_size, "page_token": page_token},
        )

    # ------------------------------------------------------------------ #
    # 2. 考勤排班
    # ------------------------------------------------------------------ #
    def batch_create_schedule(
        self,
        group_id: str,
        user_daily_shifts: list[dict[str, Any]],
        *,
        operator_id: str | None = None,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """创建或修改排班表（单次 ≤50 条，``shift_id=0`` 表示休息）。"""
        body: dict[str, Any] = {"user_daily_shifts": user_daily_shifts}
        if operator_id:
            body["operator_id"] = operator_id
        return self._finish(
            "POST",
            f"{PREFIX}/user_daily_shifts/batch_create",
            query=self._employee_query(employee_type),
            body=body,
            strict_schedule_msg=True,
        )

    def query_schedule(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """查询排班表。body 形如 ``{user_ids, check_date_from, check_date_to, group_id?}``。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_daily_shifts/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def batch_create_temp_schedule(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """创建或修改临时排班（付费功能）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_daily_shifts/batch_create_temp",
            query=self._employee_query(employee_type),
            body=body,
        )

    # ------------------------------------------------------------------ #
    # 3. 考勤组管理
    # ------------------------------------------------------------------ #
    def create_or_update_group(
        self,
        group: dict[str, Any],
        *,
        employee_type: str | None = None,
        dept_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        query = self._employee_query(employee_type)
        if dept_type:
            query["dept_type"] = dept_type
        return self._finish("POST", f"{PREFIX}/groups", query=query, body=group)

    def delete_group(self, group_id: str) -> "AttendanceRequest | dict":
        return self._finish("DELETE", f"{PREFIX}/groups/{group_id}")

    def get_group(
        self,
        group_id: str,
        *,
        employee_type: str | None = None,
        dept_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        query = self._employee_query(employee_type)
        if dept_type:
            query["dept_type"] = dept_type
        return self._finish("GET", f"{PREFIX}/groups/{group_id}", query=query)

    def search_group(self, group_name: str) -> "AttendanceRequest | dict":
        return self._finish(
            "POST",
            f"{PREFIX}/groups/search",
            body={"group_name": group_name},
        )

    def list_groups(
        self,
        *,
        page_size: int = 50,
        page_token: str | None = None,
    ) -> "AttendanceRequest | dict":
        return self._finish(
            "GET",
            f"{PREFIX}/groups",
            query={"page_size": page_size, "page_token": page_token},
        )

    def list_group_users(
        self,
        group_id: str,
        *,
        employee_type: str | None = None,
        dept_type: str | None = "open_id",
        member_clock_type: int = 0,
        page_size: int = 50,
        page_token: str | None = None,
    ) -> "AttendanceRequest | dict":
        query = self._employee_query(
            employee_type,
            page_size=page_size,
            page_token=page_token,
            member_clock_type=member_clock_type,
        )
        if dept_type:
            query["dept_type"] = dept_type
        return self._finish(
            "GET",
            f"{PREFIX}/groups/{group_id}/list_user",
            query=query,
        )

    # ------------------------------------------------------------------ #
    # 4. 考勤用户管理（人脸）
    # ------------------------------------------------------------------ #
    def query_user_settings(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """批量查询用户人脸识别信息。body 形如 ``{user_ids, type}``。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_settings/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def modify_user_settings(self, body: dict[str, Any]) -> "AttendanceRequest | dict":
        """修改用户人脸识别信息。body 形如 ``{user_id, face_photo:{file_id}}``。"""
        return self._finish("PUT", f"{PREFIX}/user_settings/modify", body=body)

    # ------------------------------------------------------------------ #
    # 5. 考勤统计
    # ------------------------------------------------------------------ #
    def query_stats(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """查询统计数据（≤200 人，跨度 ≤31 天）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_stats_datas/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def query_stats_fields(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """查询统计表头。body 形如 ``{locale, stats_type, user_id}``。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_stats_fields/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    # ------------------------------------------------------------------ #
    # 6. 假勤审批
    # ------------------------------------------------------------------ #
    def query_approvals(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """获取审批数据（请假/加班/外出/出差，已通过）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_approvals/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def create_approval(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """写入第三方审批结果。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_approvals",
            query=self._employee_query(employee_type),
            body=body,
        )

    def process_approval(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """通知审批状态更新。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_approvals/process",
            query=self._employee_query(employee_type),
            body=body,
        )

    # ------------------------------------------------------------------ #
    # 7. 考勤补卡
    # ------------------------------------------------------------------ #
    def create_remedy(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """通知补卡审批发起（写入第三方补卡数据）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_task_remedys",
            query=self._employee_query(employee_type),
            body=body,
        )

    def query_remedys(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """获取补卡记录。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_task_remedys/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def query_allowed_remedys(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """获取用户某天可补卡时间。body 形如 ``{user_id, check_date}``。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_task_remedys/query_user_allowed_remedys",
            query=self._employee_query(employee_type),
            body=body,
        )

    # ------------------------------------------------------------------ #
    # 8. 归档报表
    # ------------------------------------------------------------------ #
    def list_archive_rules(
        self,
        *,
        page_size: int = 50,
        page_token: str | None = None,
    ) -> "AttendanceRequest | dict":
        return self._finish(
            "GET",
            f"{PREFIX}/archive_rules",
            query={"page_size": page_size, "page_token": page_token},
        )

    def upload_archive_report(self, body: dict[str, Any]) -> "AttendanceRequest | dict":
        return self._finish(
            "POST",
            f"{PREFIX}/archive_rule/upload_report",
            body=body,
        )

    def del_archive_report(self, body: dict[str, Any]) -> "AttendanceRequest | dict":
        return self._finish(
            "POST",
            f"{PREFIX}/archive_rule/del_report",
            body=body,
        )

    def query_archive_fields(self, body: dict[str, Any]) -> "AttendanceRequest | dict":
        return self._finish(
            "POST",
            f"{PREFIX}/archive_rule/user_stats_fields/query",
            body=body,
        )

    # ------------------------------------------------------------------ #
    # 9. 打卡信息管理
    # ------------------------------------------------------------------ #
    def query_user_tasks(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """查询打卡结果（按天汇总的上下班打卡状态）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_tasks/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def batch_query_flows(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """批量查询打卡流水（含位置/方式/风险）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_flows/query",
            query=self._employee_query(employee_type),
            body=body,
        )

    def import_flows(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """导入打卡流水（单次 ≤50 条）。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_flows/batch_create",
            query=self._employee_query(employee_type),
            body=body,
        )

    def delete_flows(
        self,
        body: dict[str, Any],
        *,
        employee_type: str | None = None,
    ) -> "AttendanceRequest | dict":
        """删除打卡流水。"""
        return self._finish(
            "POST",
            f"{PREFIX}/user_flows/batch_del",
            query=self._employee_query(employee_type),
            body=body,
        )


def _schedule_not_effective(msg: Any) -> bool:
    """判断 batch_create 的 ``code=0`` 是否其实有人员未生效。

    飞书在部分人员未生效时仍返回 ``code=0``，但 ``msg`` 形如
    ``{人员A:[2026-12-01, 2026-12-02]}``。这里以「同时含 '{' 和 '['」判定。
    """
    if not isinstance(msg, str):
        return False
    return "{" in msg and "[" in msg
