"""一轮执行的互斥闸门与最近状态（调度器与 API 手动触发共用）。"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, is_dataclass
from typing import Any, Callable

from backend.schedule_run import run_once

__all__ = ["Runner"]

# 与 main.py 的入口口径一致：这三类异常才逐层往外抛。
_RUN_ERRORS = (OSError, RuntimeError, ValueError)


def _outcome_dict(outcome: Any) -> dict[str, Any]:
    """dataclass / pydantic 结果 → 字段字典（去掉 message，免得挤占 /status 响应）。

    Args:
        outcome: 一轮执行的返回值（可能是 dataclass、pydantic 模型或别的）。

    Returns:
        字段字典；认不出来就返回空字典。
    """
    if is_dataclass(outcome) and not isinstance(outcome, type):
        data = asdict(outcome)
    elif hasattr(outcome, "model_dump"):
        data = dict(outcome.model_dump())
    else:
        return {}
    data.pop("message", None)
    return data


class Runner:
    """进程内唯一的「跑一轮」执行体：互斥、防重入、留最近一次结果。

    Attributes:
        running: 当前是否有一轮在跑。
        last_started: 最近一次开始时间戳（秒）。
        last_finished: 最近一次结束时间戳（秒）。
        last_error: 最近一次失败原因（成功为空串）。
        last_outcome: 最近一次跑完的摘要（dataclass 转字典，去掉 message）。
    """

    def __init__(self, func: Callable[[], Any] | None = None) -> None:
        """初始化。

        Args:
            func: 要执行的函数；None 时用分类主流程 `run_once`。
        """
        self._func = func or run_once
        self._lock = threading.Lock()
        self.running = False
        self.last_started = 0.0
        self.last_finished = 0.0
        self.last_error = ""
        self.last_outcome: dict[str, Any] = {}

    def tick(self, dry_run: bool | None = None) -> None:
        """调度器入口：跑一轮；异常记到 `last_error`，不让定时线程炸掉。"""
        try:
            self.run_blocking(dry_run=dry_run)
        except _RUN_ERRORS as exc:
            self.last_error = str(exc)

    def run_blocking(self, dry_run: bool | None = None) -> dict[str, Any]:
        """同步跑一轮；已有任务在跑时直接返回 `already-running`。

        Args:
            dry_run: `True`=模拟执行（不写回/不发群），`None`=按环境配置。

        Returns:
            `{"status": ...}` 加本轮摘要。
        """
        if not self._lock.acquire(blocking=False):
            return {"status": "already-running"}
        self.running = True
        self.last_started = time.time()
        try:
            outcome = self._func(dry_run=dry_run)
            self.last_outcome = _outcome_dict(outcome)
            self.last_error = ""
            return {"status": "ok", **self.last_outcome}
        except _RUN_ERRORS as exc:
            self.last_error = str(exc)
            return {"status": "failed", "error": str(exc)}
        finally:
            self.running = False
            self.last_finished = time.time()
            self._lock.release()

    def trigger(self, dry_run: bool | None = None) -> dict[str, Any]:
        """API 手动触发：后台线程跑一轮，立刻返回。

        Args:
            dry_run: `True`=模拟执行，`False`=真实执行，`None`=按环境配置。

        Returns:
            `{"status": "started"}` 或 `{"status": "already-running"}`。
        """
        if self.running:
            return {"status": "already-running"}
        thread = threading.Thread(
            target=self.tick, args=(dry_run,), name="product-category-run", daemon=True
        )
        thread.start()
        return {"status": "started"}

    def snapshot(self) -> dict[str, Any]:
        """状态快照（`/health` 与页面用）。"""
        return {
            "running": self.running,
            "last_started": self.last_started,
            "last_finished": self.last_finished,
            "last_error": self.last_error,
            "last_outcome": dict(self.last_outcome),
        }
