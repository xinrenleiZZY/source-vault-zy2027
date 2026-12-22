"""采购进度模块的四项定时任务及启停状态。"""
from __future__ import annotations

from functools import partial
from threading import RLock
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import func

from .config import SCHEDULER_ENABLED
from .db import SessionLocal
from .models import PurchaseLog, PurchaseSetting
from .runner import SLOT_META
from .services import run_purchase_reminder

SCHEDULER_TIMEZONE = "Asia/Shanghai"
GLOBAL_SETTING_KEY = "scheduler_enabled"


def _task(
    slot: str,
    job_id: str,
    time: str,
    frequency: str,
    title: str,
    description: str,
    hour: int,
    minute: int,
    day_of_week: str,
) -> dict[str, Any]:
    return {
        "id": slot,
        "slot": slot,
        "job_id": job_id,
        "time": time,
        "frequency": frequency,
        "title": title,
        "name": SLOT_META[slot],
        "description": description,
        "schedule": f"{frequency} {time}",
        "hour": hour,
        "minute": minute,
        "day_of_week": day_of_week,
    }


TASKS = [
    _task(
        "morning",
        "purchase_9",
        "09:00",
        "周一、周三、周五",
        "上午填表检查",
        "检查采购进度表，群发未完成记录并 @ 对应负责人。",
        9,
        0,
        "0,2,4",
    ),
    _task(
        "due",
        "purchase_due",
        "09:30",
        "每天",
        "合并到期提醒",
        "汇总当天寄样到期和下单到期记录，合并为一条群消息并 @ 对应采购负责人。",
        9,
        30,
        "*",
    ),
    _task(
        "evening",
        "purchase_17",
        "17:00",
        "周一、周三、周五",
        "下午收尾检查",
        "再次检查未填写的采购进度，提醒相关负责人在当天完成更新。",
        17,
        0,
        "0,2,4",
    ),
    _task(
        "nightly",
        "purchase_23",
        "23:00",
        "每天",
        "夜间同步与清理",
        "将源表增量同步到汇总表；每月第一个周一同时清理已下单历史数据。",
        23,
        0,
        "*",
    ),
]
TASK_BY_SLOT = {item["slot"]: item for item in TASKS}


def _setting_key(task: dict[str, Any]) -> str:
    return f"scheduler_task_{task['slot']}_enabled"


def _read_setting(db, key: str) -> str | None:
    row = db.query(PurchaseSetting).filter(PurchaseSetting.key == key).first()
    return row.value if row else None


def _write_setting(db, key: str, value: str) -> None:
    row = db.query(PurchaseSetting).filter(PurchaseSetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(PurchaseSetting(key=key, value=value))


class PurchaseScheduler:
    """管理四项固定业务任务，单项启停状态持久化在 purchase_settings。"""

    JOBS = [
        (
            item["job_id"],
            item["hour"],
            item["minute"],
            item["slot"],
            item["day_of_week"],
        )
        for item in TASKS
    ]

    def __init__(self) -> None:
        self.scheduler = BackgroundScheduler(timezone=SCHEDULER_TIMEZONE)
        self._job_ids: set[str] = set()
        self._lock = RLock()

    def start(self) -> None:
        with self._lock:
            if not self.scheduler.running:
                self.scheduler.start()
            # 灰度期间主系统仍可能是 legacy，默认不在服务内恢复定时任务，
            # 避免两个进程同时发送提醒。
            if SCHEDULER_ENABLED:
                self._restore()

    def shutdown(self) -> None:
        with self._lock:
            if self.scheduler.running:
                self.scheduler.shutdown(wait=False)

    def _restore(self) -> None:
        db = SessionLocal()
        try:
            global_enabled = _read_setting(db, GLOBAL_SETTING_KEY) == "1"
            states = {
                task["job_id"]: (
                    _read_setting(db, _setting_key(task)) != "0"
                    if global_enabled
                    else False
                )
                for task in TASKS
            }
        finally:
            db.close()

        for task in TASKS:
            if states[task["job_id"]]:
                self._add_job(task)

    def _add_job(self, task: dict[str, Any]) -> None:
        job_id = task["job_id"]
        if job_id in self._job_ids:
            try:
                self.scheduler.remove_job(job_id)
            except Exception:  # noqa: BLE001
                pass
            self._job_ids.discard(job_id)

        self.scheduler.add_job(
            partial(run_purchase_reminder, task["slot"]),
            CronTrigger(
                hour=task["hour"],
                minute=task["minute"],
                day_of_week=task["day_of_week"],
                timezone=SCHEDULER_TIMEZONE,
            ),
            id=job_id,
            name=task["title"],
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=300,
        )
        self._job_ids.add(job_id)

    def _remove_job(self, task: dict[str, Any]) -> None:
        job_id = task["job_id"]
        if job_id not in self._job_ids:
            return
        try:
            self.scheduler.remove_job(job_id)
        except Exception:  # noqa: BLE001
            pass
        self._job_ids.discard(job_id)

    def _remove_all_jobs(self) -> None:
        for task in TASKS:
            self._remove_job(task)

    def set_enabled(self, enabled: bool) -> None:
        """总开关：启动时恢复各任务上次的独立启停配置。"""
        with self._lock:
            db = SessionLocal()
            try:
                task_states = {
                    task["job_id"]: _read_setting(db, _setting_key(task)) != "0"
                    for task in TASKS
                }
                _write_setting(db, GLOBAL_SETTING_KEY, "1" if enabled else "0")
                db.commit()
            finally:
                db.close()

            if not enabled:
                self._remove_all_jobs()
                return

            for task in TASKS:
                if task_states[task["job_id"]]:
                    self._add_job(task)

    def set_task_enabled(self, slot: str, enabled: bool) -> dict[str, Any]:
        task = self.get_task(slot)
        with self._lock:
            if enabled:
                self._add_job(task)
            else:
                self._remove_job(task)

            db = SessionLocal()
            try:
                _write_setting(db, _setting_key(task), "1" if enabled else "0")
                if enabled:
                    _write_setting(db, GLOBAL_SETTING_KEY, "1")
                elif not self._job_ids:
                    _write_setting(db, GLOBAL_SETTING_KEY, "0")
                db.commit()
            finally:
                db.close()
        return self.status()

    @staticmethod
    def get_task(slot: str) -> dict[str, Any]:
        task = TASK_BY_SLOT.get(slot)
        if not task:
            raise KeyError(slot)
        return task

    def _last_runs(self) -> dict[str, dict[str, Any]]:
        slots = [task["slot"] for task in TASKS]
        db = SessionLocal()
        try:
            latest_ids = (
                db.query(func.max(PurchaseLog.id).label("id"))
                .filter(PurchaseLog.slot.in_(slots))
                .group_by(PurchaseLog.slot)
                .subquery()
            )
            logs = (
                db.query(PurchaseLog)
                .join(latest_ids, PurchaseLog.id == latest_ids.c.id)
                .all()
            )
            result: dict[str, dict[str, Any]] = {}
            for log in logs:
                if log.slot in result:
                    continue
                result[log.slot] = {
                    "trigger_time": log.trigger_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "status": log.status,
                    "sent_count": log.sent_count,
                    "detail": log.detail or "",
                }
        finally:
            db.close()
        return result

    def health_summary(self) -> dict[str, Any]:
        """返回不查询历史日志的轻量状态，供容器和平台健康检查使用。"""
        return {
            "enabled": bool(self._job_ids),
            "alive": bool(getattr(self.scheduler, "running", False)),
            "enabled_count": len(self._job_ids),
            "total_tasks": len(TASKS),
            "timezone": SCHEDULER_TIMEZONE,
        }

    def _next_run(self, task: dict[str, Any]) -> str | None:
        if task["job_id"] not in self._job_ids:
            return None
        job = self.scheduler.get_job(task["job_id"])
        if not job or not job.next_run_time:
            return None
        return job.next_run_time.strftime("%Y-%m-%d %H:%M:%S")

    def status(self) -> dict[str, Any]:
        last_runs = self._last_runs()
        tasks = []
        for task in TASKS:
            running = task["job_id"] in self._job_ids
            last_run = last_runs.get(task["slot"])
            tasks.append(
                {
                    **task,
                    "enabled": running,
                    "running": running,
                    "next_run": self._next_run(task),
                    "last_run": last_run["trigger_time"] if last_run else None,
                    "last_status": last_run["status"] if last_run else None,
                    "last_sent_count": last_run["sent_count"] if last_run else 0,
                    "last_detail": last_run["detail"] if last_run else "",
                }
            )

        enabled_count = sum(item["running"] for item in tasks)
        return {
            "enabled": enabled_count > 0,
            "global_enabled": enabled_count > 0,
            "enabled_count": enabled_count,
            "total_tasks": len(tasks),
            "all_enabled": enabled_count == len(tasks),
            "timezone": SCHEDULER_TIMEZONE,
            "days": "每天 09:30 到期提醒、23:00 同步与清理 + 周一、周三、周五 09:00 / 17:00",
            "tasks": tasks,
            # 兼容旧前端：沿用原 slots 字段。
            "slots": [
                {
                    "slot": item["slot"],
                    "time": item["time"],
                    "name": item["name"],
                    "enabled": item["enabled"],
                }
                for item in tasks
            ],
        }


purchase_scheduler = PurchaseScheduler()
