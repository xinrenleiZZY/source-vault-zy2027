"""产品部 - APScheduler 定时调度器"""
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from ..config import SCHEDULER_ENABLED
from ..db import SessionLocal
from ..models import ScheduleRule


class ReminderScheduler:
    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self._job_map = {}

    def start(self):
        self.scheduler.start()
        if SCHEDULER_ENABLED:
            self._load_from_db()
            self._load_builtin_jobs()

    def shutdown(self):
        self.scheduler.shutdown(wait=False)

    def _load_builtin_jobs(self):
        """内置固定任务：
        - 每周四 08:00 异常任务清单
        - 工作日 09:00 发送设计任务承接确认
        - 工作日 09:30 汇总未回复人员
        - 工作时段（8:00-18:00）每半小时检查异常标记，有变化立即执行
        - 其余时间（0/4/20 点）每 4 小时同步异常标记
        """
        from .design_checks import (
            finalize_design_check,
            reconcile_design_check_messages,
            send_design_check,
        )
        from .reminder import run_abnormal_report, run_mark_yellow_halfhour, run_mark_yellow_scheduled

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

        design_check_trigger = CronTrigger(
            day_of_week="mon-fri",
            hour=9,
            minute=0,
        )
        job4 = self.scheduler.add_job(
            func=send_design_check,
            trigger=design_check_trigger,
            kwargs={"trigger_source": "schedule"},
            id="design_check_daily_send",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._job_map["design_check_daily_send"] = job4.id

        # 私聊卡片发出后只补查名单人员自己的私聊，不扫描群消息。
        design_check_reconcile_1 = CronTrigger(
            day_of_week="mon-fri",
            hour=9,
            minute=20,
        )
        reconcile_job_1 = self.scheduler.add_job(
            func=reconcile_design_check_messages,
            trigger=design_check_reconcile_1,
            id="design_check_reconcile_0920",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._job_map[reconcile_job_1.id] = reconcile_job_1.id

        design_check_reconcile_2 = CronTrigger(
            day_of_week="mon-fri",
            hour=9,
            minute=29,
            second=30,
        )
        reconcile_job_2 = self.scheduler.add_job(
            func=reconcile_design_check_messages,
            trigger=design_check_reconcile_2,
            id="design_check_reconcile_092930",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._job_map[reconcile_job_2.id] = reconcile_job_2.id

        design_check_summary_trigger = CronTrigger(
            day_of_week="mon-fri",
            hour=9,
            minute=30,
        )
        job5 = self.scheduler.add_job(
            func=finalize_design_check,
            trigger=design_check_summary_trigger,
            id="design_check_daily_summary",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._job_map["design_check_daily_summary"] = job5.id

    def _load_from_db(self):
        db = SessionLocal()
        try:
            rules = db.query(ScheduleRule).filter(ScheduleRule.enabled == True).all()
            for rule in rules:
                self._add_job(rule)
        finally:
            db.close()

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
        from .reminder import run_reminder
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
