"""通知请求模型。"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class NotificationUpsert(BaseModel):
    id: str = Field(..., min_length=1, max_length=200)
    title: str = Field(..., min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    type: Literal["info", "success", "warning", "error"] = "info"
    createdAt: int | None = Field(default=None, ge=0)
    href: str | None = Field(default=None, max_length=1000)


class NotificationReadRequest(BaseModel):
    read: bool = True


class NotificationItem(BaseModel):
    id: str
    type: Literal["info", "success", "warning", "error"]
    title: str
    description: str | None = None
    href: str | None = None
    createdAt: int
    read: bool
    acknowledged: bool


class NotificationListResponse(BaseModel):
    items: list[NotificationItem]
    total: int
    unread_count: int


class NotificationUnreadCountResponse(BaseModel):
    unread_count: int


class NotificationItemResponse(BaseModel):
    item: NotificationItem


class NotificationOperationResponse(BaseModel):
    ok: bool


class NotificationReadAllResponse(NotificationOperationResponse):
    updated: int


class FeishuDeliveryResult(BaseModel):
    requested: bool
    status: Literal[
        "not_requested",
        "sent",
        "failed",
        "skipped_no_binding",
    ]
    message: str = ""


class NotificationDeliveryChannels(BaseModel):
    portal: bool
    feishu: FeishuDeliveryResult


class NotificationDeliverResponse(BaseModel):
    ok: bool
    item: NotificationItem | None = None
    delivery: NotificationDeliveryChannels


class NotificationDeliverRequest(NotificationUpsert):
    channels: list[Literal["portal", "feishu"]] = Field(
        default_factory=lambda: ["portal", "feishu"],
        description="送达渠道：portal 写入当前账号站内通知，feishu 发送飞书交互卡片。",
    )
    feishu_text: str | None = Field(
        default=None,
        max_length=4000,
        description="兼容字段：可选飞书卡片正文；为空时使用 description 生成卡片正文。",
    )

    @model_validator(mode="after")
    def validate_channels(self) -> "NotificationDeliverRequest":
        if not self.channels:
            raise ValueError("channels 不能为空")
        if len(self.channels) != len(set(self.channels)):
            raise ValueError("channels 不能包含重复值")
        return self


class AnnouncementSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        ...,
        min_length=1,
        max_length=300,
        description="公告标题。",
    )
    content: str | None = Field(
        default=None,
        max_length=4000,
        description="公告正文；同时用于站内通知和飞书卡片正文。",
    )
    type: Literal["info", "success", "warning", "error"] = Field(
        default="info",
        description="公告类型；error 在飞书卡片中使用红色紧急样式。",
    )
    href: str | None = Field(
        default=None,
        max_length=1000,
        description="详情链接，支持站内相对路径、HTTP 和 HTTPS；飞书卡片显示按钮。",
    )
    audience_type: Literal["tenant_members", "users"] = Field(
        default="tenant_members",
        description="tenant_members 表示当前租户人员，users 表示指定 IAM 用户。",
    )
    user_uids: list[int] = Field(
        default_factory=list,
        description="指定账号时必填；元素必须是 IAM 用户 UID（用户列表中的 uid），不能使用旧门户 id。",
    )
    user_names: list[str] = Field(
        default_factory=list,
        max_length=200,
        description=(
            "第三方系统按姓名投递时使用。按当前租户门户用户的显示名、用户名或"
            "已确认员工真实姓名精确匹配并解析为 IAM UID；与 user_uids 二选一。"
        ),
    )
    employee_name: str | list[str] | None = Field(
        default=None,
        description=(
            "第三方人事系统按员工真实姓名投递时使用，支持单个字符串或字符串数组。"
            "只匹配当前租户已确认员工信息中的 employee_name / real_name，"
            "与 user_uids、user_names 三选一。"
        ),
    )
    draft_id: int | None = Field(
        default=None,
        ge=1,
        description="套用草稿发送时传入；重复提交已发送草稿会幂等返回，不重复发送。",
    )
    sync_feishu: bool = Field(
        default=False,
        description=(
            "是否同步发送飞书交互卡片。优先使用飞书通知绑定及小汇助手(新)，"
            "缺失时回退到员工信息中的公司考勤机器人和对应 open_id，两者都没有才跳过。"
        ),
    )

    @model_validator(mode="after")
    def validate_audience(self) -> "AnnouncementSendRequest":
        sources = sum(
            (
                bool(self.user_uids),
                bool(self.user_names),
                bool(self.employee_names),
            )
        )
        if sources > 1:
            raise ValueError(
                "user_uids、user_names 与 employee_name 只能提供一个"
            )
        if any(len(value) > 100 for value in self.employee_names):
            raise ValueError("employee_name 单项长度不能超过 100")
        if len(self.employee_names) > 200:
            raise ValueError("employee_name 最多提供 200 个")
        selected = self.selected_user_ids
        if len(selected) != len(set(selected)):
            raise ValueError("指定账号不能包含重复值")
        if (
            self.audience_type == "users"
            and not selected
            and not self.user_names
            and not self.employee_names
        ):
            raise ValueError(
                "指定账号发送时 user_uids、user_names 或 employee_name 必须提供一个"
            )
        return self

    @property
    def selected_user_ids(self) -> list[int]:
        return self.user_uids

    @property
    def employee_names(self) -> list[str]:
        if self.employee_name is None:
            return []
        values = (
            self.employee_name
            if isinstance(self.employee_name, list)
            else [self.employee_name]
        )
        return [str(value).strip() for value in values if str(value).strip()]


class AnnouncementDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        default="",
        max_length=300,
        description="草稿标题，允许为空。",
    )
    content: str | None = Field(
        default=None,
        max_length=4000,
        description="草稿正文。",
    )
    type: Literal["info", "success", "warning", "error"] = Field(
        default="info",
        description="公告类型。",
    )
    href: str | None = Field(
        default=None,
        max_length=1000,
        description="详情链接，支持站内相对路径、HTTP 和 HTTPS。",
    )
    audience_type: Literal["tenant_members", "users"] = Field(
        default="tenant_members",
        description="草稿选择的投递范围。",
    )
    user_uids: list[int] = Field(
        default_factory=list,
        description="草稿选择的 IAM 用户 UID；可暂未选择。",
    )
    user_names: list[str] = Field(
        default_factory=list,
        description="草稿按姓名选择的门户用户；保存时会解析并持久化映射。",
    )
    employee_name: str | list[str] | None = Field(
        default=None,
        description=(
            "草稿按已确认员工真实姓名选择门户用户；支持字符串或数组，"
            "保存时解析并持久化映射。"
        ),
    )
    sync_feishu: bool = Field(
        default=False,
        description=(
            "发送草稿时是否同步飞书卡片；发送时按通知绑定、员工考勤机器人顺序回退。"
        ),
    )

    @model_validator(mode="after")
    def validate_audience(self) -> "AnnouncementDraftRequest":
        sources = sum(
            (
                bool(self.user_uids),
                bool(self.user_names),
                bool(self.employee_names),
            )
        )
        if sources > 1:
            raise ValueError(
                "user_uids、user_names 与 employee_name 只能提供一个"
            )
        if any(len(value) > 100 for value in self.employee_names):
            raise ValueError("employee_name 单项长度不能超过 100")
        if len(self.employee_names) > 200:
            raise ValueError("employee_name 最多提供 200 个")
        selected = self.selected_user_ids
        if len(selected) != len(set(selected)):
            raise ValueError("指定账号不能包含重复值")
        return self

    @property
    def selected_user_ids(self) -> list[int]:
        return self.user_uids

    @property
    def employee_names(self) -> list[str]:
        if self.employee_name is None:
            return []
        values = (
            self.employee_name
            if isinstance(self.employee_name, list)
            else [self.employee_name]
        )
        return [str(value).strip() for value in values if str(value).strip()]


class AnnouncementNameMapping(BaseModel):
    input_name: str
    normalized_name: str
    user_uid: int
    username: str
    display_name: str | None = None
    match_field: Literal["display_name", "username", "employee_name"]


class AnnouncementSendResponse(BaseModel):
    id: int
    tenant_id: int
    title: str
    audience_type: Literal["tenant_members", "users"]
    user_uids: list[int]
    user_names: list[str]
    employee_names: list[str]
    name_mappings: list[AnnouncementNameMapping]
    recipient_count: int
    sync_feishu: bool
    feishu_sent_count: int = Field(description="成功发送的飞书卡片数量。")
    feishu_unbound_count: int = Field(
        description="通知绑定与员工考勤机器人均不可用时跳过的数量。"
    )
    feishu_failed_count: int = Field(
        description="飞书机器人凭据缺失、接口失败等发送失败数量。"
    )
    already_sent: bool
    created_at: datetime | None = None
    sent_at: datetime | None = None


class AnnouncementSentItem(BaseModel):
    id: int
    title: str
    content: str | None = None
    type: Literal["info", "success", "warning", "error"]
    href: str | None = None
    audience_type: Literal["tenant_members", "users"]
    user_uids: list[int]
    user_names: list[str]
    employee_names: list[str]
    name_mappings: list[AnnouncementNameMapping]
    status: str
    recipient_count: int
    sync_feishu: bool
    feishu_sent_count: int
    feishu_unbound_count: int
    feishu_failed_count: int
    created_by: int | None = None
    created_at: datetime
    sent_at: datetime | None = None
    updated_at: datetime


class AnnouncementDraftItem(BaseModel):
    id: int
    title: str
    content: str | None = None
    type: Literal["info", "success", "warning", "error"]
    href: str | None = None
    audience_type: Literal["tenant_members", "users"]
    user_uids: list[int]
    user_names: list[str]
    employee_names: list[str]
    name_mappings: list[AnnouncementNameMapping]
    sync_feishu: bool
    status: str
    created_by: int | None = None
    created_at: datetime
    updated_at: datetime


class AnnouncementSentListResponse(BaseModel):
    items: list[AnnouncementSentItem]
    total: int


class AnnouncementDraftListResponse(BaseModel):
    items: list[AnnouncementDraftItem]
    total: int


class AnnouncementArchiveResponse(BaseModel):
    ok: bool
    id: int
