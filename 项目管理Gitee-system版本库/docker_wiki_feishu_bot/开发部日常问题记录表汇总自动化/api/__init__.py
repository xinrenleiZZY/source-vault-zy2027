"""API 封装：把 4 个 core 子命令包装成 HTTP 服务。

分层（依赖单向：`api → service/scheduler → runner/cron → contracts/paths`）：

- `paths`      路径与运行参数（不 import core）
- `contracts`  HTTP 契约、执行结果、结果码（纯模型）
- `taskmeta`   4 个任务的元信息（`api` 与 `scheduler` 共用）
- `cron`       cron 归一与校验（处理 APScheduler 的周字段歧义）
- `runner`     子进程调 core，翻译结果
- `service`    编排：并发保护、组装统一响应
- `scheduler`  自带 APScheduler（可整体关闭，改由外部定时调用）
- `api`        FastAPI 路由（6 个端点）
- `app`        服务入口

⚠️ 本 `__init__` 只导出**纯 Python 层**（不 import fastapi / apscheduler），
这样只想复用契约或子进程桥时不必安装 Web 依赖；
路由与服务入口请显式 `from api.api import router` / `from api.app import app`。
"""

from __future__ import annotations

from . import paths, runner
from .contracts import (
    ApiResponse,
    ErrorCode,
    LogTail,
    RunOutcome,
    RunParams,
    RunRequest,
    ScheduleItem,
    SchedulePatch,
    TaskMeta,
)
from .service import TaskService
from .taskmeta import TASK_META, meta_of

__all__ = [
    "ApiResponse",
    "ErrorCode",
    "LogTail",
    "RunOutcome",
    "RunParams",
    "RunRequest",
    "ScheduleItem",
    "SchedulePatch",
    "TASK_META",
    "TaskMeta",
    "TaskService",
    "meta_of",
    "paths",
    "runner",
]
