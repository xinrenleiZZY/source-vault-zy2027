"""产品部 - 数据库模型"""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text

from app.reminder_db import Base


class ScheduleRule(Base):
    """定时调度规则"""
    __tablename__ = "schedule_rules"
    id = Column(Integer, primary_key=True, index=True)
    hour = Column(Integer, nullable=False, default=9)
    minute = Column(Integer, default=0)
    day_of_week = Column(String(20), default="*")  # *, 0-6 (mon-sun), 0,1,3
    cron_expr = Column(String(100), default="")   # 自定义 cron 表达式，非空时优先
    mode = Column(String(10), nullable=False)
    name = Column(String(100))
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class PersonSetting(Base):
    """人员提醒设置"""
    __tablename__ = "person_settings"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    role = Column(String(20), nullable=False)
    open_id = Column(String(100), default="")
    enabled = Column(Boolean, default=True)
    mode1 = Column(Boolean, default=True)
    mode2 = Column(Boolean, default=True)
    mode3 = Column(Boolean, default=True)
    mode4 = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ReminderLog(Base):
    """任务执行日志"""
    __tablename__ = "reminder_logs"
    id = Column(Integer, primary_key=True, index=True)
    trigger_time = Column(DateTime, default=datetime.now)
    mode = Column(String(10))
    mode_name = Column(String(100))
    status = Column(String(20), default="success")
    total_records = Column(Integer, default=0)
    active_tasks = Column(Integer, default=0)
    sent_count = Column(Integer, default=0)
    updated_count = Column(Integer, default=0)
    detail = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class ReminderRecord(Base):
    """每条提醒的记录"""
    __tablename__ = "reminder_records"
    id = Column(Integer, primary_key=True, index=True)
    log_id = Column(Integer, index=True)
    person_name = Column(String(100))
    role = Column(String(20))
    open_id = Column(String(100))
    mode = Column(String(10))
    task_name = Column(String(200))
    task_end_date = Column(String(20))
    task_progress = Column(String(20))
    sent = Column(Boolean, default=True)
    msg_id = Column(String(100), default="")
    created_at = Column(DateTime, default=datetime.now)


class GroupChat(Base):
    """群聊管理"""
    __tablename__ = "group_chats"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    chat_id = Column(String(100), nullable=False, unique=True)
    enabled = Column(Boolean, default=True)
    mode1 = Column(Boolean, default=True)
    mode2 = Column(Boolean, default=True)
    mode3 = Column(Boolean, default=True)
    mode4 = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class AbnormalReport(Base):
    """设计异常任务清单汇报记录"""
    __tablename__ = "abnormal_reports"
    id = Column(Integer, primary_key=True, index=True)
    report_date = Column(String(20), index=True)      # 汇报日期 2026-08-14
    week_label = Column(String(20), default="")        # 周目标签，如 2026-W33
    trigger_time = Column(DateTime, default=datetime.now)
    mode = Column(String(20), default="abnormal")     # abnormal / 模式4 等触发来源
    total_count = Column(Integer, default=0)           # 汇总任务数
    overdue_count = Column(Integer, default=0)         # 超过要求结束时间
    no_reason_count = Column(Integer, default=0)       # 到期未填原因
    pending_count = Column(Integer, default=0)         # 待确认
    sent_chats = Column(Integer, default=0)            # 发送群数
    summary = Column(Text, default="{}")               # 明细 JSON（异常任务清单）
    created_at = Column(DateTime, default=datetime.now)


# ============================================================
# 采购部 - 产品采购进度提醒
# ============================================================

class PurchasePerson(Base):
    """采购人员提醒设置"""
    __tablename__ = "purchase_persons"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    open_id = Column(String(100), default="")
    role = Column(String(20), default="采购")           # 采购 / 负责人 / 金萍
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class PurchaseSetting(Base):
    """采购提醒系统设置（key-value）"""
    __tablename__ = "purchase_settings"
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(50), unique=True, nullable=False)
    value = Column(String(200), default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class PurchaseLog(Base):
    """采购提醒执行日志"""
    __tablename__ = "purchase_logs"
    id = Column(Integer, primary_key=True, index=True)
    trigger_time = Column(DateTime, default=datetime.now)
    slot = Column(String(20))                          # morning / afternoon / evening / daily
    status = Column(String(20), default="success")     # success / skipped / failed
    sent_count = Column(Integer, default=0)
    detail = Column(Text, default="")                  # 简短摘要（列表展示）
    full_detail = Column(Text, default="")             # 完整运行日志（详情页展示）
    created_at = Column(DateTime, default=datetime.now)
