"""飞书审批 approval-v4 只读请求构造方法包（默认不联网，不碰增删改）。

仅封装审批业务域中的「查询 / 读取」类接口：

* ``GET`` 读取接口；
* 语义为查询的 ``POST`` 接口（``instances/query``、``tasks/search``、
  ``instances/search_cc``、``instances/preview``）——这些接口不产生数据变更，
  仅用于查询或预览，故纳入只读层。

**不包含**的写操作（请直接使用全量层 ``approval_endpoints.py``）：
创建/更新审批定义、创建/撤回/抄送审批实例、创建/删除/清空评论、
同意/拒绝/退回/转交/加签/重新提交审批任务、订阅/取消订阅事件、
同步/校验三方审批实例、发送/更新审批 Bot 消息等。

设计目标（与 ``feishu_api.attendance_endpoints`` 保持一致）
----------------------------------------------------------
* ``client=None`` 时为 dry-run，只返回 :class:`ApprovalRequest`，不触碰网络；
* 传入 :class:`feishu_api.client.FeishuClient` 时，同样的方法调用即发起请求并返回 ``data``。

用法::

    from feishu_api.approval_read_endpoints import ApprovalReadEndpoints

    ep = ApprovalReadEndpoints()                  # dry-run
    req = ep.query_instances(approval_code="7C468A54-...", instance_status="PENDING")

    # 对接后：
    # ep = ApprovalReadEndpoints(client=FeishuClient(app))
    # data = ep.query_instances(...)

路径与参数以官方 approval-v4 文档为准：
https://open.feishu.cn/document/server-docs/approval-v4/approval-overview
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from ._base import ApiSpec, EndpointGroup

if TYPE_CHECKING:  # pragma: no cover
    from .client import FeishuClient

PREFIX = "/open-apis/approval/v4"

# query_user_tasks 的任务分组主题（topic）
TOPIC_TODO = "1"          # 待办审批
TOPIC_DONE = "2"          # 已办审批
TOPIC_STARTED = "3"       # 已发起审批
TOPIC_CC_UNREAD = "17"    # 未读知会
TOPIC_CC_READ = "18"      # 已读知会


class FeishuApprovalError(RuntimeError):
    """结构化审批 API 错误，保留 code 与原始 msg 以便审计与排查。"""

    def __init__(
        self,
        message: str,
        *,
        code: int | str | None = None,
        raw_message: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.raw_message = raw_message


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    """一次审批只读 API 调用的完整描述（不包含 token）。"""

    method: str
    path: str
    query: dict[str, Any] = field(default_factory=dict)
    body: dict[str, Any] | None = None
    scopes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "query": self.query,
            "body": self.body,
            "scopes": list(self.scopes),
        }


def _clean(values: dict[str, Any]) -> dict[str, Any]:
    """剔除值为 None 的键，避免把可选参数显式置空传给飞书。"""
    return {k: v for k, v in values.items() if v is not None}


class ApprovalReadEndpoints(EndpointGroup):
    """approval-v4 只读接口方法集合。

    ``client`` 为空时所有方法返回 :class:`ApprovalRequest`（dry-run）；
    传入 ``FeishuClient`` 时方法会真实调用并返回响应体中的 ``data``。

    继承 :class:`EndpointGroup` 以获得 ``build`` / ``methods`` / ``describe``
    等自省能力，并满足端点模块的通用测试契约；实际请求由各方法显式构造。
    """

    module = "审批"

    # 只读方法元数据（方法名 -> ApiSpec），供 endpoints.list_groups 统计、
    # build() 构造与通用测试校验。path 中的 :param 为占位符，与全量层一致。
    api_index: dict[str, ApiSpec] = {
        "get_approval": ApiSpec(
            title="查看指定审批定义", method="GET",
            path="/open-apis/approval/v4/approvals/:approval_code",
            scopes=("approval:approval", "approval:approval:readonly", "approval:definition"),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval/get.md",
        ),
        "list_instance_codes": ApiSpec(
            title="批量获取审批实例 ID", method="GET",
            path="/open-apis/approval/v4/instances",
            scopes=("approval:approval", "approval:approval:readonly", "approval:instance"),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/list.md",
        ),
        "get_instance": ApiSpec(
            title="获取单个审批实例详情", method="GET",
            path="/open-apis/approval/v4/instances/:instance_id",
            scopes=("approval:approval", "approval:approval:readonly", "approval:instance"),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/get.md",
        ),
        "list_comments": ApiSpec(
            title="获取评论", method="GET",
            path="/open-apis/approval/v4/instances/:instance_id/comments",
            scopes=("approval:approval", "approval:approval:readonly", "approval:instance.comment"),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance-comment/list.md",
        ),
        "query_instances": ApiSpec(
            title="查询实例列表", method="POST",
            path="/open-apis/approval/v4/instances/query",
            scopes=("approval:approval.list:readonly",),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/query-2.md",
        ),
        "search_cc": ApiSpec(
            title="查询抄送列表", method="POST",
            path="/open-apis/approval/v4/instances/search_cc",
            scopes=("approval:approval.list:readonly",),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/search_cc.md",
        ),
        "preview_instance": ApiSpec(
            title="预览审批流程", method="POST",
            path="/open-apis/approval/v4/instances/preview",
            scopes=("approval:approval:readonly",),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/instance/approval-preview.md",
        ),
        "query_user_tasks": ApiSpec(
            title="查询用户的任务列表", method="GET",
            path="/open-apis/approval/v4/tasks/query",
            scopes=("approval:approval:readonly",),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/query.md",
        ),
        "search_tasks": ApiSpec(
            title="查询任务列表", method="POST",
            path="/open-apis/approval/v4/tasks/search",
            scopes=("approval:approval.list:readonly", "approval:approval:readonly"),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/approval-search/search.md",
        ),
        "get_external_approval": ApiSpec(
            title="查看指定三方审批定义", method="GET",
            path="/open-apis/approval/v4/external_approvals/:approval_code",
            scopes=("approval:approval", "approval:external_approval"),
            doc_url="https://open.feishu.cn/document/approval-v4/external_approval/get.md",
        ),
        "list_external_tasks": ApiSpec(
            title="获取三方审批任务状态", method="GET",
            path="/open-apis/approval/v4/external_tasks",
            scopes=("approval:approval", "approval:approval:readonly", "approval:external_task"),
            doc_url="https://open.feishu.cn/document/server-docs/approval-v4/external_task/list.md",
        ),
    }

    def __init__(self, client: "FeishuClient | None" = None) -> None:
        super().__init__(client=client)

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    @staticmethod
    def _path_segment(value: Any) -> str:
        return quote(str(value), safe="")

    def _finish(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        scopes: tuple[str, ...] = (),
    ) -> "ApprovalRequest | Any":
        request = ApprovalRequest(
            method=method,
            path=path,
            query=_clean(query or {}),
            body=body,
            scopes=scopes,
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
            raise FeishuApprovalError(
                f"Feishu approval API failed: {code} {payload.get('msg')}",
                code=code,
                raw_message=payload.get("msg"),
            )
        return payload.get("data")

    # ================================================================== #
    # 审批定义（只读）
    # ================================================================== #
    def get_approval(
        self,
        approval_code: str,
        *,
        locale: str | None = None,
        with_admin_id: bool | None = None,
        user_id_type: str | None = None,
        with_option: bool | None = None,
        user_id: str | None = None,
        nested_mutable_group: bool | None = None,
    ) -> "ApprovalRequest | Any":
        """查看指定审批定义 · GET /approval/v4/approvals/:approval_code

        根据审批定义 Code 获取审批定义的名称、状态、表单控件与节点等信息。
        """
        path = f"{PREFIX}/approvals/{self._path_segment(approval_code)}"
        query = {
            "locale": locale,
            "with_admin_id": with_admin_id,
            "user_id_type": user_id_type,
            "with_option": with_option,
            "user_id": user_id,
            "nested_mutable_group": nested_mutable_group,
        }
        return self._finish(
            "GET", path, query=query,
            scopes=("approval:approval", "approval:approval:readonly", "approval:definition"),
        )

    # ================================================================== #
    # 审批实例（只读）
    # ================================================================== #
    def list_instance_codes(
        self,
        *,
        approval_code: str,
        start_time: str,
        end_time: str,
        page_size: int | None = None,
        page_token: str | None = None,
    ) -> "ApprovalRequest | Any":
        """批量获取审批实例 ID · GET /approval/v4/instances

        根据 ``approval_code`` 拉取某审批定义下的实例 Code 列表，按创建时间升序。

        注意：``start_time`` / ``end_time`` 为毫秒时间戳，单次查询时间范围不要超过 10 小时。
        """
        query = {
            "approval_code": approval_code,
            "start_time": start_time,
            "end_time": end_time,
            "page_size": page_size,
            "page_token": page_token,
        }
        return self._finish(
            "GET", f"{PREFIX}/instances", query=query,
            scopes=("approval:approval", "approval:approval:readonly", "approval:instance"),
        )

    def get_instance(
        self,
        instance_id: str,
        *,
        locale: str | None = None,
        user_id: str | None = None,
        user_id_type: str | None = None,
        nested_mutable_group: bool | None = None,
    ) -> "ApprovalRequest | Any":
        """获取单个审批实例详情 · GET /approval/v4/instances/:instance_id

        返回实例名称、创建时间、发起人、状态、任务列表、时间线（timeline）等。
        """
        path = f"{PREFIX}/instances/{self._path_segment(instance_id)}"
        query = {
            "locale": locale,
            "user_id": user_id,
            "user_id_type": user_id_type,
            "nested_mutable_group": nested_mutable_group,
        }
        return self._finish(
            "GET", path, query=query,
            scopes=("approval:approval", "approval:approval:readonly", "approval:instance"),
        )

    def list_comments(
        self,
        instance_id: str,
        *,
        user_id: str,
        user_id_type: str | None = None,
        page_token: str | None = None,
        page_size: int | None = None,
    ) -> "ApprovalRequest | Any":
        """获取评论 · GET /approval/v4/instances/:instance_id/comments

        获取某个审批实例下全部评论与评论回复（不含审批同意/拒绝/转交附加的理由或意见）。
        """
        path = (
            f"{PREFIX}/instances/{self._path_segment(instance_id)}/comments"
        )
        query = {
            "user_id": user_id,
            "user_id_type": user_id_type,
            "page_token": page_token,
            "page_size": page_size,
        }
        return self._finish(
            "GET", path, query=query,
            scopes=(
                "approval:approval",
                "approval:approval:readonly",
                "approval:instance.comment",
            ),
        )

    def query_instances(
        self,
        *,
        user_id: str | None = None,
        approval_code: str | None = None,
        instance_code: str | None = None,
        instance_external_id: str | None = None,
        group_external_id: str | None = None,
        instance_title: str | None = None,
        instance_status: str | None = None,
        instance_start_time_from: str | None = None,
        instance_start_time_to: str | None = None,
        locale: str | None = None,
        page_size: int | None = None,
        page_token: str | None = None,
        user_id_type: str | None = None,
    ) -> "ApprovalRequest | Any":
        """查询实例列表 · POST /approval/v4/instances/query（只读查询）

        多条件查询审批实例列表。注意：

        * ``user_id``、``approval_code``、``instance_code``、``instance_external_id``、
          ``group_external_id`` 不能同时为空；
        * ``approval_code`` 与 ``group_external_id`` 取并集，``instance_code`` 与
          ``instance_external_id`` 取并集，其余条件取交集；
        * 被撤销的实例会被过滤，故单页条目数可能小于 ``page_size``；
        * 查询结果可能存在延迟，实时性要求高时请改用 :meth:`list_instance_codes`。
        """
        body = _clean({
            "user_id": user_id,
            "approval_code": approval_code,
            "instance_code": instance_code,
            "instance_external_id": instance_external_id,
            "group_external_id": group_external_id,
            "instance_title": instance_title,
            "instance_status": instance_status,
            "instance_start_time_from": instance_start_time_from,
            "instance_start_time_to": instance_start_time_to,
            "locale": locale,
        })
        query = {
            "page_size": page_size,
            "page_token": page_token,
            "user_id_type": user_id_type,
        }
        return self._finish(
            "POST", f"{PREFIX}/instances/query", query=query, body=body,
            scopes=("approval:approval.list:readonly",),
        )

    def search_cc(
        self,
        *,
        user_id: str | None = None,
        approval_code: str | None = None,
        instance_code: str | None = None,
        instance_external_id: str | None = None,
        group_external_id: str | None = None,
        cc_title: str | None = None,
        read_status: str | None = None,
        cc_create_time_from: str | None = None,
        cc_create_time_to: str | None = None,
        locale: str | None = None,
        page_size: int | None = None,
        page_token: str | None = None,
        user_id_type: str | None = None,
    ) -> "ApprovalRequest | Any":
        """查询抄送列表 · POST /approval/v4/instances/search_cc（只读查询）

        多条件查询审批抄送列表。过滤条件取交集/并集规则同 :meth:`query_instances`。
        """
        body = _clean({
            "user_id": user_id,
            "approval_code": approval_code,
            "instance_code": instance_code,
            "instance_external_id": instance_external_id,
            "group_external_id": group_external_id,
            "cc_title": cc_title,
            "read_status": read_status,
            "cc_create_time_from": cc_create_time_from,
            "cc_create_time_to": cc_create_time_to,
            "locale": locale,
        })
        query = {
            "page_size": page_size,
            "page_token": page_token,
            "user_id_type": user_id_type,
        }
        return self._finish(
            "POST", f"{PREFIX}/instances/search_cc", query=query, body=body,
            scopes=("approval:approval.list:readonly",),
        )

    def preview_instance(
        self,
        *,
        user_id: str,
        user_id_type: str | None = None,
        approval_code: str | None = None,
        department_id: str | None = None,
        form: str | None = None,
        instance_code: str | None = None,
        task_id: str | None = None,
    ) -> "ApprovalRequest | Any":
        """预览审批流程 · POST /approval/v4/instances/preview（只读预览，不产生数据变更）

        两种用法：

        * 创建实例之前预览整个流程：传 ``approval_code`` + ``user_id``（发起人）
          + ``form``（多部门时还需 ``department_id``）；
        * 创建实例之后预览某任务后续流程：传 ``instance_code`` + ``task_id``
          + ``user_id``（任务审批人）。
        """
        body = _clean({
            "approval_code": approval_code,
            "user_id": user_id,
            "department_id": department_id,
            "form": form,
            "instance_code": instance_code,
            "task_id": task_id,
        })
        query = {"user_id_type": user_id_type}
        return self._finish(
            "POST", f"{PREFIX}/instances/preview", query=query, body=body,
            scopes=("approval:approval:readonly",),
        )

    # ================================================================== #
    # 审批任务（只读）
    # ================================================================== #
    def query_user_tasks(
        self,
        *,
        user_id: str,
        topic: str,
        page_size: int | None = None,
        page_token: str | None = None,
        user_id_type: str | None = None,
    ) -> "ApprovalRequest | Any":
        """查询用户的任务列表 · GET /approval/v4/tasks/query

        根据用户与任务分组查询任务列表。``topic`` 可选值见模块常量：
        ``TOPIC_TODO`` / ``TOPIC_DONE`` / ``TOPIC_STARTED`` /
        ``TOPIC_CC_UNREAD`` / ``TOPIC_CC_READ``。
        """
        query = {
            "user_id": user_id,
            "topic": topic,
            "page_size": page_size,
            "page_token": page_token,
            "user_id_type": user_id_type,
        }
        return self._finish(
            "GET", f"{PREFIX}/tasks/query", query=query,
            scopes=("approval:approval:readonly",),
        )

    def search_tasks(
        self,
        *,
        user_id: str | None = None,
        approval_code: str | None = None,
        instance_code: str | None = None,
        instance_external_id: str | None = None,
        group_external_id: str | None = None,
        task_title: str | None = None,
        task_status: str | None = None,
        task_start_time_from: str | None = None,
        task_start_time_to: str | None = None,
        locale: str | None = None,
        task_status_list: list[str] | None = None,
        order: int | None = None,
        page_size: int | None = None,
        page_token: str | None = None,
        user_id_type: str | None = None,
    ) -> "ApprovalRequest | Any":
        """查询任务列表 · POST /approval/v4/tasks/search（只读查询）

        多条件查询审批任务列表。过滤条件取交集/并集规则同 :meth:`query_instances`。
        当填写 ``task_status_list`` 时，``task_status`` 失效。
        """
        body = _clean({
            "user_id": user_id,
            "approval_code": approval_code,
            "instance_code": instance_code,
            "instance_external_id": instance_external_id,
            "group_external_id": group_external_id,
            "task_title": task_title,
            "task_status": task_status,
            "task_start_time_from": task_start_time_from,
            "task_start_time_to": task_start_time_to,
            "locale": locale,
            "task_status_list": task_status_list,
            "order": order,
        })
        query = {
            "page_size": page_size,
            "page_token": page_token,
            "user_id_type": user_id_type,
        }
        return self._finish(
            "POST", f"{PREFIX}/tasks/search", query=query, body=body,
            scopes=("approval:approval.list:readonly", "approval:approval:readonly"),
        )

    # ================================================================== #
    # 三方审批（只读）
    # ================================================================== #
    def get_external_approval(
        self,
        approval_code: str,
        *,
        user_id_type: str | None = None,
    ) -> "ApprovalRequest | Any":
        """查看指定三方审批定义 · GET /approval/v4/external_approvals/:approval_code"""
        path = f"{PREFIX}/external_approvals/{self._path_segment(approval_code)}"
        query = {"user_id_type": user_id_type}
        return self._finish(
            "GET", path, query=query,
            scopes=("approval:approval", "approval:external_approval"),
        )

    def list_external_tasks(
        self,
        *,
        approval_codes: list[str] | None = None,
        instance_ids: list[str] | None = None,
        user_ids: list[str] | None = None,
        status: str | None = None,
        page_size: int | None = None,
        page_token: str | None = None,
    ) -> "ApprovalRequest | Any":
        """获取三方审批任务状态 · GET /approval/v4/external_tasks（带请求体的 GET）

        支持按实例 / 用户 / 状态组合查询。注意：

        * 按实例查：``instance_ids`` 必填；
        * 按用户查：``approval_codes``、``user_ids``、``status`` 必填；
        * 按状态查全部：``approval_codes``、``status`` 必填。
        """
        body = _clean({
            "approval_codes": approval_codes,
            "instance_ids": instance_ids,
            "user_ids": user_ids,
            "status": status,
        })
        query = {"page_size": page_size, "page_token": page_token}
        return self._finish(
            "GET", f"{PREFIX}/external_tasks", query=query, body=body or None,
            scopes=(
                "approval:approval",
                "approval:approval:readonly",
                "approval:external_task",
            ),
        )
