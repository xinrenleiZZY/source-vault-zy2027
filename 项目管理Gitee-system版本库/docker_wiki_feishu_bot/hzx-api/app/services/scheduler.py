"""产品部 - APScheduler 定时调度器"""
import os
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.reminder_db import SessionLocal
from app.models.reminder import ScheduleRule, PurchaseLog, PurchaseSetting


class ReminderScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self._job_map = {}

    def start(self):
        self.scheduler.start()
        if not self._product_is_external():
            self._load_from_db()
            self._load_builtin_jobs()
        self._restore_purchase_jobs()

    def shutdown(self):
        self.scheduler.shutdown(wait=False)

    @staticmethod
    def _purchase_is_external() -> bool:
        """采购进度已拆为独立服务时，主进程不再注册采购任务。"""
        return os.getenv("PURCHASE_BACKEND", "legacy").strip().lower() == "service"

    @staticmethod
    def _product_is_external() -> bool:
        """产品部已拆为独立服务时，主进程不再注册产品部任务。"""
        return os.getenv("PRODUCT_BACKEND", "legacy").strip().lower() == "service"

    def _load_builtin_jobs(self):
        """内置固定任务：
        - 每周四 08:00 异常任务清单
        - 工作时段（8:00-18:00）每半小时检查异常标记，有变化立即执行
        - 其余时间（0/4/20 点）每 4 小时同步异常标记
        """
        from app.services.reminder import (run_abnormal_report, run_mark_yellow_scheduled,
                                           run_mark_yellow_halfhour)

        # 每周四 08:00 发送设计异常任务清单
        trigger = CronTrigger(hour=8, minute=0, day_of_week=3)  # 3 = 周四
        job = self.scheduler.add_job(
            func=run_abnormal_report, trigger=trigger, args=[False],
            id="abnormal_weekly_report", replace_existing=True,
        )
        self._job_map["abnormal_weekly_report"] = job.id

        # 非工作时段（18:00 后 - 次日 8:00 前）每 4 小时同步一次：0/4/20 点
        yellow_trigger = CronTrigger(hour="0,4,20", minute=0)
        job2 = self.scheduler.add_job(
            func=run_mark_yellow_scheduled, trigger=yellow_trigger,
            id="abnormal_mark_yellow", replace_existing=True,
        )
        self._job_map["abnormal_mark_yellow"] = job2.id

        # 工作时段（8:00-18:00）每半小时检查：有变化立即执行，无变化静默
        halfhour_trigger = CronTrigger(hour="8-18", minute="*/30")
        job3 = self.scheduler.add_job(
            func=run_mark_yellow_halfhour, trigger=halfhour_trigger,
            id="abnormal_mark_yellow_halfhour", replace_existing=True,
        )
        self._job_map["abnormal_mark_yellow_halfhour"] = job3.id

    def _load_from_db(self):
        db = SessionLocal()
        try:
            rules = db.query(ScheduleRule).filter(ScheduleRule.enabled == True).all()
            for rule in rules:
                self._add_job(rule)
        finally:
            db.close()

    # ============================================================
    # 采购部 - 产品采购进度提醒调度
    # 周一、三、五 09:00 / 17:00 + 每天 09:30 到期 + 每天 23:00 同步/清理
    # ============================================================
    PURCHASE_TASKS = [
        {"slot": "morning", "job_id": "purchase_9", "time": "09:00",
         "frequency": "周一、周三、周五", "title": "上午填表检查",
         "description": "检查采购进度表，群发未完成记录并 @ 对应负责人。",
         "hour": 9, "minute": 0, "day_of_week": "0,2,4"},
        {"slot": "due", "job_id": "purchase_due", "time": "09:30",
         "frequency": "每天", "title": "合并到期提醒",
         "description": "汇总当天寄样到期和下单到期记录，合并为一条群消息并 @ 对应采购负责人。",
         "hour": 9, "minute": 30, "day_of_week": "*"},
        {"slot": "evening", "job_id": "purchase_17", "time": "17:00",
         "frequency": "周一、周三、周五", "title": "下午收尾检查",
         "description": "再次检查未填写的进度并提醒负责人当天更新。",
         "hour": 17, "minute": 0, "day_of_week": "0,2,4"},
        {"slot": "nightly", "job_id": "purchase_23", "time": "23:00",
         "frequency": "每天", "title": "夜间同步与清理",
         "description": "将源表增量同步到汇总表；每月第一个周一同时清理已下单历史数据。",
         "hour": 23, "minute": 0, "day_of_week": "*"},
    ]
    PURCHASE_JOB_IDS = [item["job_id"] for item in PURCHASE_TASKS]

    @staticmethod
    def _purchase_task(slot: str) -> dict:
        for task in ReminderScheduler.PURCHASE_TASKS:
            if task["slot"] == slot:
                return task
        raise KeyError(slot)

    @staticmethod
    def _purchase_setting_key(task: dict) -> str:
        return f"scheduler_task_{task['slot']}_enabled"

    def _set_purchase_job(self, task: dict, enabled: bool):
        from app.services.purchase import run_purchase_reminder

        job_id = task["job_id"]
        if enabled:
            trigger = CronTrigger(
                hour=task["hour"], minute=task["minute"],
                day_of_week=task["day_of_week"], timezone="Asia/Shanghai",
            )
            job = self.scheduler.add_job(
                func=run_purchase_reminder, trigger=trigger, args=[task["slot"]],
                id=job_id, name=task["title"], replace_existing=True,
            )
            self._job_map[job_id] = job.id
        elif job_id in self._job_map:
            try:
                self.scheduler.remove_job(self._job_map[job_id])
            except Exception:
                pass
            del self._job_map[job_id]

    def _set_purchase_jobs(self, enabled: bool):
        db = SessionLocal()
        try:
            states = {
                task["job_id"]: (
                    (db.query(PurchaseSetting)
                     .filter(PurchaseSetting.key == self._purchase_setting_key(task))
                     .first() or PurchaseSetting(value="1")).value != "0"
                )
                for task in self.PURCHASE_TASKS
            }
        finally:
            db.close()
        for task in self.PURCHASE_TASKS:
            self._set_purchase_job(task, enabled and states[task["job_id"]])

    def _restore_purchase_jobs(self):
        """应用启动时根据数据库开关恢复采购调度"""
        if self._purchase_is_external():
            return
        db = SessionLocal()
        try:
            row = db.query(PurchaseSetting).filter(PurchaseSetting.key == "scheduler_enabled").first()
            enabled = (row.value == "1") if row else False
        finally:
            db.close()
        self._set_purchase_jobs(enabled)

    def set_purchase_scheduler(self, enabled: bool):
        """一键启动/停止采购提醒定时调度"""
        if self._purchase_is_external():
            return
        self._set_purchase_jobs(enabled)
        db = SessionLocal()
        try:
            row = db.query(PurchaseSetting).filter(PurchaseSetting.key == "scheduler_enabled").first()
            if row:
                row.value = "1" if enabled else "0"
            else:
                db.add(PurchaseSetting(key="scheduler_enabled", value="1" if enabled else "0"))
            db.commit()
        finally:
            db.close()

    def set_purchase_task(self, slot: str, enabled: bool):
        """启停单个采购任务并持久化。"""
        if self._purchase_is_external():
            raise RuntimeError("采购任务由独立服务管理")
        task = self._purchase_task(slot)
        self._set_purchase_job(task, enabled)
        db = SessionLocal()
        try:
            key = self._purchase_setting_key(task)
            row = db.query(PurchaseSetting).filter(PurchaseSetting.key == key).first()
            if row:
                row.value = "1" if enabled else "0"
            else:
                db.add(PurchaseSetting(key=key, value="1" if enabled else "0"))
            global_row = db.query(PurchaseSetting).filter(
                PurchaseSetting.key == "scheduler_enabled"
            ).first()
            has_running = any(job_id in self._job_map for job_id in self.PURCHASE_JOB_IDS)
            global_value = "1" if enabled or has_running else "0"
            if global_row:
                global_row.value = global_value
            else:
                db.add(PurchaseSetting(key="scheduler_enabled", value=global_value))
            db.commit()
        finally:
            db.close()

    def purchase_scheduler_status(self) -> dict:
        if self._purchase_is_external():
            return {
                "enabled": False, "enabled_count": 0, "total_tasks": 4,
                "all_enabled": False, "days": "", "tasks": [], "slots": [],
            }

        db = SessionLocal()
        try:
            logs = (
                db.query(PurchaseLog)
                .filter(PurchaseLog.slot.in_(
                    [task["slot"] for task in self.PURCHASE_TASKS]
                ))
                .order_by(PurchaseLog.id.desc())
                .limit(400)
                .all()
            )
            last_by_slot = {}
            for log in logs:
                if log.slot in last_by_slot:
                    continue
                last_by_slot[log.slot] = {
                    "trigger_time": log.trigger_time.strftime("%Y-%m-%d %H:%M:%S"),
                    "status": log.status,
                    "sent_count": log.sent_count,
                    "detail": log.detail or "",
                }
        finally:
            db.close()

        from app.services.purchase import SLOT_META
        tasks = []
        for definition in self.PURCHASE_TASKS:
            job_id = definition["job_id"]
            running = job_id in self._job_map
            job = self.scheduler.get_job(job_id) if running else None
            last = last_by_slot.get(definition["slot"])
            tasks.append({
                **definition,
                "id": definition["slot"],
                "name": SLOT_META.get(definition["slot"], definition["title"]),
                "schedule": f"{definition['frequency']} {definition['time']}",
                "enabled": running,
                "running": running,
                "next_run": job.next_run_time.strftime("%Y-%m-%d %H:%M:%S")
                if job and job.next_run_time else None,
                "last_run": last["trigger_time"] if last else None,
                "last_status": last["status"] if last else None,
                "last_sent_count": last["sent_count"] if last else 0,
                "last_detail": last["detail"] if last else "",
            })
        enabled_count = sum(task["running"] for task in tasks)
        return {
            "enabled": enabled_count > 0,
            "global_enabled": enabled_count > 0,
            "enabled_count": enabled_count,
            "total_tasks": len(tasks),
            "all_enabled": enabled_count == len(tasks),
            "timezone": "Asia/Shanghai",
            "days": "每天 09:30 到期提醒、23:00 同步与清理 + 周一、周三、周五 09:00 / 17:00",
            "tasks": tasks,
            "slots": [
                {"slot": task["slot"], "time": task["time"],
                 "name": task["name"], "enabled": task["enabled"]}
                for task in tasks
            ],
        }

    def _build_trigger(self, rule: ScheduleRule) -> CronTrigger:
        """根据规则构建 CronTrigger，支持 cron_expr 和 day_of_week"""
        if rule.cron_expr:
            parts = rule.cron_expr.strip().split()
            if len(parts) >= 5:
                return CronTrigger(minute=parts[0], hour=parts[1],
                                   day=parts[2], month=parts[3], day_of_week=parts[4])
        # 兼容旧数据：使用 hour/minute/day_of_week
        dow = rule.day_of_week or "*"
        return CronTrigger(hour=rule.hour, minute=rule.minute, day_of_week=dow)

    def _add_job(self, rule: ScheduleRule):
        if rule.id in self._job_map:
            self.scheduler.remove_job(self._job_map[rule.id])
        trigger = self._build_trigger(rule)
        from app.services.reminder import run_reminder
        job = self.scheduler.add_job(func=run_reminder, trigger=trigger, args=[rule.mode],
                                     id=f"reminder_{rule.id}", replace_existing=True)
        self._job_map[rule.id] = job.id

    def _remove_job(self, rule_id: int):
        if rule_id in self._job_map:
            self.scheduler.remove_job(self._job_map[rule_id])
            del self._job_map[rule_id]

    def refresh(self):
        for job_id in list(self._job_map.values()):
            self.scheduler.remove_job(job_id)
        self._job_map.clear()
        self._load_from_db()

    def add_rule(self, hour: int, minute: int, mode: str, name: str = None,
                 day_of_week: str = "*", cron_expr: str = "") -> int:
        db = SessionLocal()
        try:
            rule = ScheduleRule(hour=hour, minute=minute, mode=mode,
                                day_of_week=day_of_week, cron_expr=cron_expr,
                                name=name or f"模式{mode} @ {hour:02d}:{minute:02d}")
            db.add(rule)
            db.commit()
            db.refresh(rule)
            self._add_job(rule)
            return rule.id
        finally:
            db.close()

    def update_rule(self, rule_id: int, **kwargs) -> bool:
        db = SessionLocal()
        try:
            rule = db.query(ScheduleRule).filter(ScheduleRule.id == rule_id).first()
            if not rule:
                return False
            for k, v in kwargs.items():
                setattr(rule, k, v)
            db.commit()
            if rule.enabled:
                self._add_job(rule)
            else:
                self._remove_job(rule_id)
            return True
        finally:
            db.close()

    def delete_rule(self, rule_id: int) -> bool:
        db = SessionLocal()
        try:
            rule = db.query(ScheduleRule).filter(ScheduleRule.id == rule_id).first()
            if not rule:
                return False
            self._remove_job(rule_id)
            db.delete(rule)
            db.commit()
            return True
        finally:
            db.close()
