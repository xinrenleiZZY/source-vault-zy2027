"""Tenant-scoped account notification and announcement models."""
from __future__ import annotations

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Index, String, Text, func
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
    status = Column(String(20), nullable=False, default="sent")
    created_by = Column(BigInteger, nullable=True)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    sent_at = Column(DateTime(timezone=True), nullable=True)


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
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
