"""自带调度：APScheduler + 配置持久化。

设计要点：
- 调度配置落 `_work/schedules.json`（APScheduler 用内存 JobStore，重启不会自己记住）；
- 可用 `KFW_SCHEDULER_ENABLED=false` 整体关掉，改由外部（Windows 计划任务 / 宿主系统）调 `/run`；
- `max_instances=1` + `coalesce=True`：错过多次只补跑一次，且不并发（与 `TaskService` 的锁双保险）；
- cron 语义与校验在 `cron.py`（那里处理了 APScheduler 的周字段歧义）。
"""

from __future__ import annotations

import json
import logging
from typing import Any
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from . import paths
from .contracts import RunRequest, ScheduleItem, SchedulePatch
from .cron import TASK_TIMEZONE, cron_trigger, validate_cron
from .service import TaskService
from .taskmeta import TASK_META

logger = logging.getLogger("kfw.scheduler")

DEFAULT_CRONS: dict[str, str] = {item.task: item.default_cron for item in TASK_META}


class TaskScheduler:
    """4 条任务的调度器（配置可持久化、可单独启停）。

    Attributes:
        _scheduler: APScheduler 实例（延迟到 `start()` 才创建）。
        _configs: `{task: {"enabled": bool, "cron": str}}`。
    """

    def __init__(self, service: TaskService) -> None:
        self._service = service
        self._scheduler: BackgroundScheduler | None = None
        self._configs: dict[str, dict[str, Any]] = {}
        self._running = False

    # ── 生命周期 ──
    def start(self) -> None:
        """加载配置并启动调度（可重复调用；已启动则直接返回）。

        Note:
            每次启动都**新建** `BackgroundScheduler` —— APScheduler 3.x 的实例
            `shutdown()` 后不可复用，而带 `--reload` 时会重启 lifespan。
        """
        if self._running:
            return
        if not paths.scheduler_enabled():
            logger.info("KFW_SCHEDULER_ENABLED=false，自带调度器不启动")
            return
        self._configs = self._load()
        self._scheduler = BackgroundScheduler(timezone=TASK_TIMEZONE)
        for task in DEFAULT_CRONS:
            self._apply(task)
        self._scheduler.start()
        self._running = True
        logger.info("自带调度器已启动：%s", {t: c["cron"] for t, c in self._configs.items()})

    def shutdown(self, wait: bool = False) -> None:
        """停止调度器。

        Args:
            wait: 是否等待正在执行的任务结束。
        """
        if not self._running or self._scheduler is None:
            return
        self._scheduler.shutdown(wait=wait)
        self._scheduler = None
        self._running = False
        logger.info("自带调度器已停止")

    # ── 查询 / 修改 ──
    def list_schedules(self) -> list[ScheduleItem]:
        """列出 4 条调度。

        Returns:
            调度项列表。
        """
        return [self._item(task) for task in DEFAULT_CRONS]

    def update(self, task: str, patch: SchedulePatch) -> ScheduleItem:
        """修改某条调度的启用状态 / cron。

        Args:
            task: 子命令名。
            patch: 变更内容（字段为 None 表示不改）。

        Returns:
            更新后的调度项。

        Raises:
            KeyError: 未知任务。
            ValueError: cron 非法。
        """
        self._require_task(task)
        current = self._ensure(task)
        if patch.cron is not None:
            current["cron"] = validate_cron(patch.cron)
        if patch.enabled is not None:
            current["enabled"] = bool(patch.enabled)
        self._apply(task)
        self._persist()
        return self._item(task)

    def set_enabled(self, task: str, enabled: bool) -> ScheduleItem:
        """启停某条调度。

        Args:
            task: 子命令名。
            enabled: True 启用 / False 暂停。

        Returns:
            更新后的调度项。
        """
        return self.update(task, SchedulePatch(enabled=enabled))

    # ── 内部 ──
    def _require_task(self, task: str) -> None:
        """校验任务名。

        Args:
            task: 子命令名。

        Raises:
            KeyError: 未知任务。
        """
        if task not in DEFAULT_CRONS:
            raise KeyError(f"未知任务：{task}")

    def _ensure(self, task: str) -> dict[str, Any]:
        """取（必要时初始化）某任务的配置。

        Args:
            task: 子命令名。

        Returns:
            该任务的配置字典。
        """
        if task not in self._configs:
            self._configs[task] = {
                "enabled": True,
                "cron": DEFAULT_CRONS.get(task, "0 9 * * *"),
            }
        return self._configs[task]

    def _apply(self, task: str) -> None:
        """把某任务的配置应用到 APScheduler。

        Args:
            task: 子命令名。
        """
        config = self._ensure(task)
        job_id = f"kfw-{task}"
        existing = self._scheduler.get_job(job_id) if self._scheduler is not None else None
        if existing is not None:
            existing.remove()
        if not config["enabled"] or self._scheduler is None:
            return
        self._scheduler.add_job(
            self._run_task,
            trigger=cron_trigger(config["cron"]),
            id=job_id,
            name=f"kfw:{task}",
            args=[task],
            max_instances=1,
            coalesce=True,
        )

    def _run_task(self, task: str) -> None:
        """调度回调：执行任务并记录结果。

        Args:
            task: 子命令名。
        """
        logger.info("[schedule] 触发 %s", task)
        response = self._service.run(task, RunRequest(), trigger="schedule")
        logger.info(
            "[schedule] %s 结束：ok=%s code=%s run_id=%s message=%s",
            task,
            response.ok,
            response.code.value,
            response.run_id,
            response.message,
        )

    def _item(self, task: str) -> ScheduleItem:
        """组装一条调度视图。

        Args:
            task: 子命令名。

        Returns:
            调度项。
        """
        config = self._ensure(task)
        job = self._scheduler.get_job(f"kfw-{task}") if self._scheduler is not None else None
        next_run = ""
        if job is not None and job.next_run_time is not None:
            next_run = job.next_run_time.astimezone(
                ZoneInfo(TASK_TIMEZONE)
            ).isoformat(timespec="seconds")
        return ScheduleItem(
            task=task,
            enabled=bool(config["enabled"]),
            cron=str(config["cron"]),
            next_run=next_run,
        )

    def _persist(self) -> None:
        """把配置写到 `_work/schedules.json`。"""
        path = paths.schedules_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(self._configs, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError as exc:
            logger.error("调度配置落盘失败：%s（%s）", path, exc, exc_info=True)

    def _load(self) -> dict[str, dict[str, Any]]:
        """读配置；缺失或损坏都退回默认值。

        Returns:
            `{task: 配置}`。
        """
        merged = {task: {"enabled": True, "cron": cron} for task, cron in DEFAULT_CRONS.items()}
        path = paths.schedules_file()
        if not path.is_file():
            return merged
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning("调度配置不可用，使用默认值：%s（%s）", path, exc)
            return merged
        for task, config in (saved or {}).items():
            if task not in merged or not isinstance(config, dict):
                continue
            try:
                merged[task] = {
                    "enabled": bool(config.get("enabled", True)),
                    "cron": validate_cron(str(config.get("cron") or DEFAULT_CRONS[task])),
                }
            except ValueError as exc:
                logger.warning("调度配置 %s 非法，用默认值：%s", task, exc)
        return merged
