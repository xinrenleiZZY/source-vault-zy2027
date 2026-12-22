"""对外契约模型（handlers 层输出，禁纯文本）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .enums import RunStatus, SkipReason, TaskName


class BaseResponse(BaseModel):
    """子命令的统一结构化响应。

    Attributes:
        status: 运行结果状态。
        task: 子命令名。
        target_date: 本次针对的目标日（ISO 字符串；`missing` 取「触发日 − 1」）。
        data: 业务数据（各子命令自定义结构）。
        message_sent: 是否真的发出了群消息。
        message: 失败原因 / 跳过原因 / 成功附言。
        warnings: 过程中的告警（不阻断流程）。
    """

    status: RunStatus = RunStatus.SUCCESS
    task: TaskName
    target_date: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    message_sent: bool = False
    message: str = ""
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def ok(
        cls,
        task: TaskName,
        *,
        target_date: str = "",
        data: dict[str, Any] | None = None,
        message_sent: bool = False,
        warnings: list[str] | None = None,
        message: str = "",
    ) -> BaseResponse:
        """构造成功响应。

        Args:
            task: 子命令名。
            target_date: 目标日 ISO 字符串。
            data: 业务数据。
            message_sent: 是否已发消息。
            warnings: 告警列表。
            message: 附言。

        Returns:
            成功响应实例。
        """
        return cls(
            status=RunStatus.SUCCESS,
            task=task,
            target_date=target_date,
            data=data or {},
            message_sent=message_sent,
            warnings=warnings or [],
            message=message,
        )

    @classmethod
    def skipped(
        cls, task: TaskName, reason: SkipReason, *, target_date: str = ""
    ) -> BaseResponse:
        """构造跳过响应。

        Args:
            task: 子命令名。
            reason: 跳过原因。
            target_date: 目标日 ISO 字符串。

        Returns:
            跳过响应实例（退出码仍为 0）。
        """
        return cls(
            status=RunStatus.SKIPPED,
            task=task,
            target_date=target_date,
            message=reason.value,
        )

    @classmethod
    def failed(
        cls, task: TaskName, message: str, *, target_date: str = ""
    ) -> BaseResponse:
        """构造失败响应。

        Args:
            task: 子命令名。
            message: 失败原因。
            target_date: 目标日 ISO 字符串。

        Returns:
            失败响应实例。
        """
        return cls(
            status=RunStatus.FAILED,
            task=task,
            target_date=target_date,
            message=message,
        )

    def to_json(self) -> str:
        """序列化成 JSON（中文不转义）。

        Returns:
            单行 JSON 字符串。
        """
        return self.model_dump_json(exclude_none=False)
