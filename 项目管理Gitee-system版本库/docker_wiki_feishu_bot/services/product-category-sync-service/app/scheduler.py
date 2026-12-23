"""插件内置调度器（平台 `module.json.tasks` 只是目录展示，不会启动调度）。"""

from __future__ import annotations

from typing import Any, Callable, Mapping

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .timetable import CRON_JOBS, TIMEZONE

__all__ = ["build_scheduler"]


def build_scheduler(jobs: Mapping[str, Callable[[], Any]]) -> BackgroundScheduler:
    """按 `timetable.CRON_JOBS` 建调度器（装配好、未 start；启动后等下一个触发点）。

    Args:
        jobs: `job 名 → 要执行的函数`（对应 `CRON_JOBS[i]["job"]`）。

    Returns:
        BackgroundScheduler 实例。
    """
    scheduler = BackgroundScheduler(timezone=TIMEZONE)
    for spec in CRON_JOBS:
        func = jobs.get(spec["job"])
        if func is None:
            continue
        scheduler.add_job(
            func,
            trigger=CronTrigger(
                minute=spec["minute"],
                hour=spec["hour"],
                day_of_week=spec["day_of_week"],
                timezone=TIMEZONE,
            ),
            id=spec["id"],
            max_instances=1,
            coalesce=True,
            misfire_grace_time=600,
        )
    return scheduler
