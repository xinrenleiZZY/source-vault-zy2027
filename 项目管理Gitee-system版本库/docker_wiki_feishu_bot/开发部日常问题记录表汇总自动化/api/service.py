"""任务编排：并发保护 + 调 core + 组装统一响应。

路由层不放业务逻辑，全部在这里；`api.py` 只做参数校验与包装。
"""

from __future__ import annotations

import logging
import threading

from . import runner
from .contracts import (
    ApiResponse,
    ErrorCode,
    RunOutcome,
    RunParams,
    RunRequest,
    TaskMeta,
    build_run_id,
)
from .taskmeta import meta_of

logger = logging.getLogger("kfw.service")


class TaskService:
    """任务编排服务（每个任务串行，任务之间互不阻塞）。

    Attributes:
        _locks: 每个任务一把锁，防止「手动点 + 定时触发」撞车。
    """

    def __init__(self) -> None:
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock_for(self, task: str) -> threading.Lock:
        """取任务对应的锁（惰性创建）。

        Args:
            task: 子命令名。

        Returns:
            该任务独占的锁。
        """
        with self._guard:
            return self._locks.setdefault(task, threading.Lock())

    def meta(self, task: str) -> TaskMeta | None:
        """取任务元信息（顺便用于校验任务名）。

        Args:
            task: 子命令名。

        Returns:
            元信息；未知任务返回 None。
        """
        return meta_of(task)

    def run(self, task: str, request: RunRequest, *, trigger: str = "manual") -> ApiResponse:
        """同步执行一次任务。

        Args:
            task: 子命令名。
            request: 请求体。
            trigger: 触发来源。

        Returns:
            统一响应；正在运行时返回 `busy`。
        """
        if meta_of(task) is None:
            return ApiResponse.fail(ErrorCode.BAD_REQUEST, f"未知任务：{task}")
        params = _params_of(request)
        lock = self._lock_for(task)
        if not lock.acquire(blocking=False):
            return ApiResponse.fail(ErrorCode.BUSY, f"{task} 正在执行中，请稍后再试")
        try:
            outcome = runner.run(task, params, trigger=trigger)
        finally:
            lock.release()
        return to_response(outcome, task)

    def submit(self, task: str, request: RunRequest) -> ApiResponse:
        """异步提交（先占号后执行，前端拿 run_id 去查日志）。

        Args:
            task: 子命令名。
            request: 请求体。

        Returns:
            统一响应；`run_id` 立即可用。
        """
        if meta_of(task) is None:
            return ApiResponse.fail(ErrorCode.BAD_REQUEST, f"未知任务：{task}")
        params = _params_of(request)
        lock = self._lock_for(task)
        if not lock.acquire(blocking=False):
            return ApiResponse.fail(ErrorCode.BUSY, f"{task} 正在执行中，请稍后再试")
        run_id = build_run_id(task)

        def _worker() -> None:
            try:
                outcome = runner.run(task, params, trigger="manual", run_id=run_id)
                logger.info("[%s] 异步执行结束：%s", run_id, outcome.status)
            finally:
                lock.release()

        threading.Thread(target=_worker, name=f"kfw-{task}", daemon=True).start()
        logger.info("[%s] 已异步提交任务 %s", run_id, task)
        return ApiResponse.success(
            run_id=run_id,
            message=f"已提交，执行结果请查看 /tasks/{task}/log",
            data={"task": task},
        )


def _params_of(request: RunRequest) -> RunParams:
    """把请求体转成 core 入参。

    Args:
        request: 请求体。

    Returns:
        `RunParams`。
    """
    return RunParams(
        date=request.date.strip(),
        refresh_roster=request.refresh_roster,
        dry_run=request.dry_run,
    )


def to_response(outcome: RunOutcome, task: str) -> ApiResponse:
    """把执行结果转成统一响应。

    Args:
        outcome: 执行结果。
        task: 子命令名。

    Returns:
        统一响应（`skipped` 也算成功——业务上"无需处理"）。
    """
    code = outcome.code if outcome.status == "failed" else ErrorCode.SUCCESS
    if outcome.status == "skipped" and code is ErrorCode.SUCCESS:
        code = ErrorCode.SKIPPED
    return ApiResponse(
        ok=outcome.status != "failed",
        code=code,
        message=outcome.message or _default_message(outcome, task),
        run_id=outcome.run_id,
        data={
            "task": task,
            "status": outcome.status,
            "duration": outcome.duration,
            "exit_code": outcome.exit_code,
            "result": outcome.result,
        },
    )


def _default_message(outcome: RunOutcome, task: str) -> str:
    """给出兜底消息（成功/跳过时 core 不回 message）。

    Args:
        outcome: 执行结果。
        task: 子命令名。

    Returns:
        人话消息。
    """
    if outcome.status == "success":
        return f"{task} 执行成功（耗时 {outcome.duration}s）"
    if outcome.status == "skipped":
        return f"{task} 无需处理，已跳过"
    return f"{task} 执行失败（退出码 {outcome.exit_code}）"
