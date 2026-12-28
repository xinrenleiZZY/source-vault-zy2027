"""产品部 - 数据库模型"""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from .db import Base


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


class PersonBotIdentity(Base):
    """人员在指定飞书机器人下的身份。"""

    __tablename__ = "person_bot_identities"
    __table_args__ = (
        UniqueConstraint(
            "person_id",
            "bot_app_id",
            name="uq_person_bot_identity",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(Integer, nullable=False, index=True)
    bot_app_id = Column(String(64), nullable=False, index=True)
    open_id = Column(String(100), nullable=False, default="")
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


class GroupBotMapping(Base):
    """群聊与飞书机器人的一对一映射。"""

    __tablename__ = "group_bot_mappings"
    __table_args__ = (
        UniqueConstraint("group_id", name="uq_group_bot_mapping_group"),
    )

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, nullable=False, index=True)
    bot_app_id = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class DesignPerson(Base):
    """需要参与每日任务承接确认的设计人员。"""

    __tablename__ = "design_persons"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    open_id = Column(String(100), nullable=False, unique=True, index=True)
    enabled = Column(Boolean, default=True, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class DesignCheckBatch(Base):
    """某个日期的一次任务承接确认批次。"""

    __tablename__ = "design_check_batches"
    __table_args__ = (
        UniqueConstraint(
            "check_date", "chat_id", "is_test", name="uq_design_check_batch"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    check_date = Column(String(10), nullable=False, index=True)
    chat_id = Column(String(100), nullable=False, index=True)
    chat_name = Column(String(100), nullable=False, default="")
    bot_app_id = Column(String(64), nullable=False, default="")
    message_id = Column(String(100), nullable=False, default="", index=True)
    deadline_at = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False, default="open")
    is_test = Column(Boolean, nullable=False, default=False, index=True)
    trigger_source = Column(String(20), nullable=False, default="schedule")
    summary_message_id = Column(String(100), nullable=False, default="")
    summary_sent_at = Column(DateTime, nullable=True)
    error = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class DesignCheckRecipient(Base):
    """批次内冻结的设计人员及回复记录。"""

    __tablename__ = "design_check_recipients"
    __table_args__ = (
        UniqueConstraint(
            "batch_id", "open_id", name="uq_design_check_recipient"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, nullable=False, index=True)
    person_id = Column(Integer, nullable=True, index=True)
    name = Column(String(100), nullable=False)
    open_id = Column(String(100), nullable=False, index=True)
    answer = Column(String(30), nullable=True)
    answer_label = Column(String(50), nullable=False, default="")
    response_source = Column(String(20), nullable=False, default="")
    response_message_id = Column(String(100), nullable=False, default="")
    response_text = Column(Text, nullable=False, default="")
    responded_at = Column(DateTime, nullable=True)
    is_late = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class DesignCheckResponseEvent(Base):
    """每次按钮或文字回复尝试，保留覆盖和拒绝的审计记录。"""

    __tablename__ = "design_check_response_events"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, nullable=False, index=True)
    recipient_id = Column(Integer, nullable=False, index=True)
    person_name = Column(String(100), nullable=False)
    open_id = Column(String(100), nullable=False, index=True)
    previous_answer = Column(String(30), nullable=False, default="")
    answer = Column(String(30), nullable=False, default="")
    answer_label = Column(String(50), nullable=False, default="")
    source = Column(String(20), nullable=False, default="")
    message_id = Column(String(100), nullable=False, default="")
    raw_text = Column(Text, nullable=False, default="")
    result = Column(String(30), nullable=False, default="")
    accepted = Column(Boolean, nullable=False, default=False)
    attempted_at = Column(DateTime, default=datetime.now, nullable=False)


class DesignCheckSummaryDelivery(Base):
    """设计确认汇总的分通道投递记录，避免部分成功时重复发送。"""

    __tablename__ = "design_check_summary_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "batch_id", "channel", name="uq_design_check_summary_delivery"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, nullable=False, index=True)
    channel = Column(String(30), nullable=False)
    target = Column(String(100), nullable=False, default="")
    status = Column(String(20), nullable=False, default="pending")
    message_id = Column(String(100), nullable=False, default="")
    error = Column(Text, nullable=False, default="")
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class DesignCheckRecipientDelivery(Base):
    """逐人确认卡片及结果回执的投递记录。"""

    __tablename__ = "design_check_recipient_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "batch_id",
            "recipient_id",
            "channel",
            name="uq_design_check_recipient_delivery",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, nullable=False, index=True)
    recipient_id = Column(Integer, nullable=False, index=True)
    channel = Column(String(30), nullable=False)
    target = Column(String(100), nullable=False, default="")
    status = Column(String(20), nullable=False, default="pending")
    message_id = Column(String(100), nullable=False, default="")
    receipt_message_id = Column(String(100), nullable=False, default="")
    receipt_text = Column(Text, nullable=False, default="")
    error = Column(Text, nullable=False, default="")
    sent_at = Column(DateTime, nullable=True)
    receipt_updated_at = Column(DateTime, nullable=True)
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


class ProductSetting(Base):
    """产品部模块的运行配置。"""

    __tablename__ = "product_settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


