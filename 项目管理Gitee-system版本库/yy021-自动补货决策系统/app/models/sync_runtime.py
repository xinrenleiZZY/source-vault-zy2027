"""运行期同步计划、变更事件与数据刷新状态。"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SyncSchedule(Base):
    """每个同步接口独立运行的周期和状态。"""

    __tablename__ = "sync_schedules"

    sync_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    interval_minutes: Mapped[int] = mapped_column(Integer, default=10)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=900)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    running_until: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_status: Mapped[str | None] = mapped_column(String(20))
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class DataChangeEvent(Base):
    """一次同步任务提交后产生的变更批次。"""

    __tablename__ = "data_change_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    sync_key: Mapped[str] = mapped_column(String(40), index=True)
    changed_asins_json: Mapped[str] = mapped_column(Text, default="[]")
    changed_count: Mapped[int] = mapped_column(Integer, default=0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    refresh_revision: Mapped[int | None] = mapped_column(BigInteger)


class DataRefreshState(Base):
    """刷新协调器单例状态，记录当前已发布的完整数据版本。"""

    __tablename__ = "data_refresh_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    revision: Mapped[int] = mapped_column(BigInteger, default=0)
    last_event_id: Mapped[int] = mapped_column(BigInteger, default=0)
    last_refresh_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_status: Mapped[str | None] = mapped_column(String(20))
    last_error: Mapped[str | None] = mapped_column(Text)
    running_until: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class SyncAutomationState(Base):
    """独立同步循环的全局启停与每日运行时间窗。"""

    __tablename__ = "sync_automation_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    timed_window_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    window_start: Mapped[str] = mapped_column(String(5), default="08:00")
    window_end: Mapped[str] = mapped_column(String(5), default="21:00")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)


class StationRiskCooldown(Base):
    """领星服务站账号级风控冷却状态。

    429 按服务站档案共享，而不是只暂停命中限流的单个接口。状态持久化后，
    API、scheduler 重启都不会丢掉冷却期。
    """

    __tablename__ = "station_risk_cooldowns"

    profile_key: Mapped[str] = mapped_column(String(16), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="ready", index=True)
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    retry_after_seconds: Mapped[int | None] = mapped_column(Integer)
    http_status: Mapped[int | None] = mapped_column(Integer)
    route: Mapped[str | None] = mapped_column(String(40))
    endpoint: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    trigger_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )
