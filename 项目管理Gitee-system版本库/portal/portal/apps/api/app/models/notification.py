"""Tenant-scoped account notification and announcement models."""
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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


class Notification(Base):
    """每个账号独立保存通知及已读、确认状态。"""

    __tablename__ = "notifications"

    tenant_id = Column(BigInteger, primary_key=True, nullable=False)
    username = Column(String(50), primary_key=True, nullable=False)
    id = Column(String(200), primary_key=True, nullable=False)
    type = Column(String(20), nullable=False, default="info")
    title = Column(String(300), nullable=False)
    description = Column(Text, nullable=True)
    href = Column(String(1000), nullable=True)
    created_at = Column(BigInteger, nullable=False)
    read_at = Column(BigInteger, nullable=True)
    acknowledged_at = Column(BigInteger, nullable=True)
    updated_at = Column(BigInteger, nullable=False)

    __table_args__ = (
        Index(
            "ix_notifications_tenant_username_created",
            "tenant_id",
            "username",
            "created_at",
        ),
    )


class PortalAnnouncement(Base):
    __tablename__ = "portal_announcement"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    title = Column(String(300), nullable=False)
    content = Column(Text, nullable=True)
    type = Column(String(20), nullable=False, default="info")
    href = Column(String(1000), nullable=True)
    audience_type = Column(String(32), nullable=False)
    audience_meta = Column(JSONB, nullable=False, default=dict)
    sync_feishu = Column(Boolean, nullable=False, default=False)
    feishu_sent_count = Column(Integer, nullable=False, default=0)
    feishu_unbound_count = Column(Integer, nullable=False, default=0)
    feishu_failed_count = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="sent")
    created_by = Column(BigInteger, nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    sent_at = Column(DateTime(timezone=True), nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class PortalAnnouncementRecipient(Base):
    __tablename__ = "portal_announcement_recipient"

    announcement_id = Column(
        BigInteger,
        ForeignKey("portal_announcement.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id = Column(
        BigInteger,
        ForeignKey("iam_user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    notification_id = Column(String(200), nullable=False)
    feishu_status = Column(String(32), nullable=True)
    feishu_message = Column(Text, nullable=True)
    feishu_sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PortalNotificationNameMapping(Base):
    """Resolved external notification names mapped to IAM portal users."""

    __tablename__ = "portal_notification_name_mapping"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "normalized_name",
            "user_id",
            name="uq_portal_notification_name_mapping",
        ),
        Index(
            "ix_portal_notification_name_tenant_name",
            "tenant_id",
            "normalized_name",
        ),
    )

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    original_name = Column(String(100), nullable=False)
    normalized_name = Column(String(100), nullable=False)
    user_id = Column(
        BigInteger,
        ForeignKey("iam_user.id", ondelete="CASCADE"),
        nullable=False,
    )
    match_field = Column(String(32), nullable=False)
    created_by = Column(BigInteger, nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
