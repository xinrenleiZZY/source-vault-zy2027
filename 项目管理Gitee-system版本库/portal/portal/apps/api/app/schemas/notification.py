"""通知请求模型。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class NotificationUpsert(BaseModel):
    id: str = Field(..., min_length=1, max_length=200)
    title: str = Field(..., min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    type: Literal["info", "success", "warning", "error"] = "info"
    createdAt: int | None = Field(default=None, ge=0)
    href: str | None = Field(default=None, max_length=1000)


class NotificationReadRequest(BaseModel):
    read: bool = True


class NotificationDeliverRequest(NotificationUpsert):
    channels: list[Literal["portal", "feishu"]] = Field(
        default_factory=lambda: ["portal", "feishu"],
        description="送达渠道；门户收件箱和飞书提醒",
    )
    feishu_text: str | None = Field(
        default=None,
        max_length=4000,
        description="可选飞书正文；为空时使用标题、描述和链接生成",
    )

    @model_validator(mode="after")
    def validate_channels(self) -> "NotificationDeliverRequest":
        if not self.channels:
            raise ValueError("channels 不能为空")
        if len(self.channels) != len(set(self.channels)):
            raise ValueError("channels 不能包含重复值")
        return self


class AnnouncementSendRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    content: str | None = Field(default=None, max_length=4000)
    type: Literal["info", "success", "warning", "error"] = "info"
    href: str | None = Field(default=None, max_length=1000)
    audience_type: Literal["tenant_members", "users"] = "tenant_members"
    user_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_audience(self) -> "AnnouncementSendRequest":
        if len(self.user_ids) != len(set(self.user_ids)):
            raise ValueError("user_ids 不能包含重复值")
        if self.audience_type == "users" and not self.user_ids:
            raise ValueError("指定账号发送时 user_ids 不能为空")
        return self
