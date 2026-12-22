"""
门户使用分析模型。

包含用户收藏、在线状态、访问事件和虚拟机连接会话。
所有时间统一以 UTC 入库，展示时再按门户时区换算。
"""
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    SmallInteger,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


class Favorite(Base):
    """用户收藏，resource_type 为 app / vm。"""

    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "resource_type",
            "resource_id",
            name="uq_favorite_user_resource",
        ),
        Index("ix_favorite_user_type", "user_id", "resource_type"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False, default=1, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    resource_type = Column(String(20), nullable=False)
    resource_id = Column(Integer, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class UserPresence(Base):
    """浏览器标签页在线心跳。"""

    __tablename__ = "user_presence"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "session_id", name="uq_user_presence_tenant_session"
        ),
        Index("ix_user_presence_last_seen", "last_seen"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False, default=1, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id = Column(String(80), nullable=False)
    ip = Column(String(80), nullable=False)
    user_agent = Column(String(500), nullable=True)
    first_seen = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_seen = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class VisitorEvent(Base):
    """门户页面访问和应用点击事件。"""

    __tablename__ = "visitor_events"
    __table_args__ = (
        Index("ix_visitor_events_created_at", "created_at"),
        Index("ix_visitor_events_ip_created", "ip", "created_at"),
        Index("ix_visitor_events_app_type_created", "app_id", "event_type", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False, default=1, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    app_id = Column(
        Integer,
        ForeignKey("apps.id", ondelete="SET NULL"),
        nullable=True,
    )
    username = Column(String(80), nullable=True)
    display_name = Column(String(100), nullable=True)
    ip = Column(String(80), nullable=False)
    path = Column(String(500), nullable=False)
    user_agent = Column(String(500), nullable=True)
    event_type = Column(String(20), nullable=False, default="page")
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class VMConnectionSession(Base):
    """虚拟机连接会话，用于占用状态、次数统计和退出检测。"""

    __tablename__ = "vm_connection_sessions"
    __table_args__ = (
        Index("ix_vm_session_vm_heartbeat", "vm_id", "last_heartbeat_at"),
        Index("ix_vm_session_connected_at", "connected_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False, default=1, index=True)
    vm_id = Column(
        Integer,
        ForeignKey("vms.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    username = Column(String(80), nullable=True)
    display_name = Column(String(100), nullable=True)
    client_ip = Column(String(80), nullable=False)
    session_token = Column(String(100), unique=True, nullable=False)
    connected_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    # 票据创建后为 NULL；连接器成功启动 mstsc 并发出首次心跳后才写入。
    activated_at = Column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    ended_at = Column(DateTime(timezone=True), nullable=True)
    end_reason = Column(String(40), nullable=True)


class XiaohuiUsageEvent(Base):
    """小汇问答使用事件，用于总频次、人员排行和补货侧使用统计。"""

    __tablename__ = "xiaohui_usage_event"
    __table_args__ = (
        Index(
            "ix_xiaohui_usage_tenant_created",
            "tenant_id",
            "created_at",
        ),
        Index(
            "ix_xiaohui_usage_tenant_actor",
            "tenant_id",
            "actor_id",
            "created_at",
        ),
        Index(
            "ix_xiaohui_usage_tenant_source_created",
            "tenant_id",
            "source",
            "created_at",
        ),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False)
    source = Column(String(24), nullable=False, default="api")
    actor_type = Column(String(24), nullable=False)
    actor_id = Column(String(128), nullable=False)
    actor_name = Column(String(200))
    actor_username = Column(String(100))
    principal_user_id = Column(Integer)
    chat_id = Column(String(128))
    bot_name = Column(String(120))
    bot_app_id = Column(String(100))
    message_id = Column(String(128))
    query_hash = Column(String(64), nullable=False)
    answer_mode = Column(String(64))
    tool_names = Column(JSONB, nullable=False, default=list)
    tool_details = Column(JSONB, nullable=False, default=list)
    replenishment_used = Column(Boolean, nullable=False, default=False)
    replenishment_asins = Column(JSONB, nullable=False, default=list)
    image_count = Column(SmallInteger, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="success")
    duration_ms = Column(Integer)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class AiConversation(Base):
    """账号级小汇历史会话：会话、消息与图片引用集中存一行。"""

    __tablename__ = "ai_conversation"
    __table_args__ = (
        Index(
            "ix_ai_conversation_owner",
            "tenant_id",
            "user_id",
            "deleted_at",
            "archived_at",
            "pinned_at",
            "last_message_at",
        ),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False)
    user_id = Column(Integer, nullable=False)
    title = Column(String(120), nullable=False, default="新对话")
    messages = Column(JSONB, nullable=False, default=list)
    pinned_at = Column(DateTime(timezone=True))
    archived_at = Column(DateTime(timezone=True))
    last_message_at = Column(DateTime(timezone=True))
    message_count = Column(Integer, nullable=False, default=0)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    deleted_at = Column(DateTime(timezone=True))
