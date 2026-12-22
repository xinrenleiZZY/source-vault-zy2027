"""API 契约：请求 / 响应模型 + 结果码。

- 所有端点返回**同一外壳** `ApiResponse`，业务数据塞 `data`；
  调用方只需一套解析逻辑，不用为每个端点写分支。
- `ErrorCode` 是机器可读的结果码，前端按码分支，**不要解析中文 message**。
- core 退出码到结果码的翻译在 `runner.py`（它才是干翻译的）。
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

RunStatus = Literal["success", "skipped", "failed"]

TRUNCATE: int = 8000
"""落盘的 stdout / stderr 截断长度，防止单条记录过大。"""
class ErrorCode(str, Enum):
    """机器可读的结果码。"""

    SUCCESS = "success"
    SKIPPED = "skipped"
    BAD_REQUEST = "bad_request"
    NOT_FOUND = "not_found"
    UNAUTHORIZED = "unauthorized"
    BUSY = "busy"
    INTERNAL = "internal"
    TIMEOUT = "timeout"
    BAD_MODULE = "bad_module"
    BAD_ROLE = "bad_role"
    SUMMARY_STRUCTURE = "summary_structure"
    SUMMARY_LOCATE = "summary_locate"
    CORE_FAILED = "core_failed"
    CONFIG_MISSING = "config_missing"
    FEISHU_AUTH = "feishu_auth"


HTTP_STATUS: dict[ErrorCode, int] = {
    ErrorCode.SUCCESS: 200,
    ErrorCode.SKIPPED: 200,
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.BUSY: 409,
    ErrorCode.TIMEOUT: 504,
    ErrorCode.CONFIG_MISSING: 503,
    ErrorCode.FEISHU_AUTH: 503,
    ErrorCode.CORE_FAILED: 500,
    ErrorCode.BAD_MODULE: 500,
    ErrorCode.BAD_ROLE: 500,
    ErrorCode.SUMMARY_STRUCTURE: 500,
    ErrorCode.SUMMARY_LOCATE: 500,
    ErrorCode.INTERNAL: 500,
}
"""结果码 → HTTP 状态码。"""


class RunParams(BaseModel):
    """一次运行的入参（决定命令行与环境变量）。

    Attributes:
        date: 目标日 `YYYY-MM-DD`；为空表示"由 core 取当天"。
        refresh_roster: 是否强制刷新群成员名单。
        dry_run: 是否强制演练；None 表示跟随 core 的 `.env`。
    """

    date: str = ""
    refresh_roster: bool = False
    dry_run: bool | None = None


class RunRequest(BaseModel):
    """`POST /tasks/{task}/run` 的请求体（字段全可选）。

    Attributes:
        date: 目标日；语义随任务不同，见 `/meta`。
        refresh_roster: 强制刷新名单。
        dry_run: 本次强制演练 / 强制真实执行。
    """

    date: str = ""
    refresh_roster: bool = False
    dry_run: bool | None = None


class RunOutcome(BaseModel):
    """一次 core 调用的执行结果（进程内传递，不落盘）。

    Attributes:
        run_id: 形如 `20261016-173001-check-a1b2`（日志与响应里用来对齐）。
        duration: 耗时（秒）。
        exit_code: core 退出码（或 `RunnerExit` 伪码）。
        status: 结果状态。
        code: 归一后的结果码。
        message: 人话消息（失败原因 / 跳过原因 / 成功附言）。
        result: core 输出的结构化响应全文。
        stdout: core 的 stdout（截断）。
        stderr: core 的 stderr（截断）。
    """

    run_id: str
    duration: float = 0.0
    exit_code: int = 0
    status: RunStatus = "success"
    code: ErrorCode = ErrorCode.SUCCESS
    message: str = ""
    result: dict[str, Any] | None = None
    stdout: str = ""
    stderr: str = ""


class ApiResponse(BaseModel):
    """所有端点的统一外壳。

    Attributes:
        ok: 是否成功（`skipped` 也算成功——业务上"无需处理"）。
        code: 机器可读结果码。
        message: 人话消息。
        data: 业务数据。
        run_id: 触发类端点返回的运行号。
    """

    ok: bool = True
    code: ErrorCode = ErrorCode.SUCCESS
    message: str = ""
    data: dict[str, Any] | None = None
    run_id: str = ""

    @classmethod
    def success(
        cls, *, data: dict[str, Any] | None = None, message: str = "", run_id: str = ""
    ) -> ApiResponse:
        """构造成功响应。

        Args:
            data: 业务数据。
            message: 附言。
            run_id: 运行号。

        Returns:
            响应实例。
        """
        return cls(ok=True, code=ErrorCode.SUCCESS, message=message, data=data, run_id=run_id)

    @classmethod
    def fail(
        cls, code: ErrorCode, message: str, *, data: dict[str, Any] | None = None
    ) -> ApiResponse:
        """构造失败响应。

        Args:
            code: 结果码。
            message: 人话消息。
            data: 附加数据。

        Returns:
            响应实例。
        """
        ok = code in (ErrorCode.SUCCESS, ErrorCode.SKIPPED)
        return cls(ok=ok, code=code, message=message, data=data)


class TaskMeta(BaseModel):
    """单个任务的元信息（前端据此**动态渲染**按钮，不用硬编码）。

    Attributes:
        task: 子命令名。
        title: 页面标题。
        description: 一句话说明。
        date_semantics: `date` 参数的含义（最易传错，必须展示）。
        default_cron: 建议的 cron。
        dangerous: 是否会产生真实副作用（发群消息 / 写表）。
    """

    task: str
    title: str
    description: str
    date_semantics: str
    default_cron: str
    dangerous: bool = True


class ScheduleItem(BaseModel):
    """调度项视图。

    Attributes:
        task: 子命令名。
        enabled: 是否启用。
        cron: 5 字段 cron 表达式。
        next_run: 下次触发时间。
    """

    task: str
    enabled: bool
    cron: str
    next_run: str = ""


class SchedulePatch(BaseModel):
    """`PUT /schedules/{task}` 的请求体。

    Attributes:
        enabled: 启用状态；None 表示不改。
        cron: cron 表达式；None 表示不改。
    """

    enabled: bool | None = None
    cron: str | None = None


class ConfigUpdate(BaseModel):
    """`PUT /config` 的请求体。

    Attributes:
        content: 完整 `.env` 原文（保留注释与空行）。
        revision: 页面加载时的内容版本，用于防止覆盖他人的修改。
    """

    content: str = Field(max_length=262_144)
    revision: str = ""


class LogTail(BaseModel):
    """日志尾巴。

    Attributes:
        path: 文件路径。
        mtime: 最后修改时间。
        lines: 末尾若干行。
    """

    path: str = ""
    mtime: str = ""
    lines: list[str] = Field(default_factory=list)


def build_run_id(task: str) -> str:
    """生成运行号（时间戳前缀便于排序与对齐日志）。

    Args:
        task: 子命令名。

    Returns:
        形如 `20261016-173001-check-a1b2`。
    """
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{task}-{uuid4().hex[:4]}"


def truncate(text: str, limit: int = TRUNCATE) -> str:
    """截断长文本。

    Args:
        text: 原文。
        limit: 上限字符数。

    Returns:
        截断后的文本（超长时补省略标记）。
    """
    return text if len(text) <= limit else text[:limit] + f"\n...[已截断 {len(text) - limit} 字符]"
