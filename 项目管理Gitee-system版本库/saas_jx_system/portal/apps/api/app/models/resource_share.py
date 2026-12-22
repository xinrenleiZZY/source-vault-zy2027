"""Explicit cross-tenant resource sharing.

Applications and virtual machines have one owning tenant. A share row exposes
an owned resource to one target tenant; the target tenant must accept it before
it can assign the resource to its own local roles.
"""
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    text,
)

from app.database import Base


class PortalResourceShare(Base):
    __tablename__ = "portal_resource_share"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('app', 'vm')",
            name="ck_portal_resource_share_type",
        ),
        CheckConstraint(
            "status IN ("
            "'pending', 'active', 'rejected', "
            "'revoked_by_owner', 'revoked_by_target', 'expired'"
            ")",
            name="ck_portal_resource_share_status",
        ),
        CheckConstraint(
            "owner_tenant_id <> target_tenant_id",
            name="ck_portal_resource_share_distinct_tenants",
        ),
        Index(
            "uq_portal_resource_share_open",
            "resource_type",
            "resource_id",
            "target_tenant_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'active')"),
        ),
        Index(
            "ix_portal_resource_share_owner",
            "owner_tenant_id",
            "resource_type",
            "resource_id",
        ),
        Index(
            "ix_portal_resource_share_target",
            "target_tenant_id",
            "status",
        ),
    )

    id = Column(BigInteger, primary_key=True)
    resource_type = Column(String(16), nullable=False)
    resource_id = Column(BigInteger, nullable=False)
    owner_tenant_id = Column(
        BigInteger,
        ForeignKey("iam_tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    target_tenant_id = Column(
        BigInteger,
        ForeignKey("iam_tenant.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status = Column(String(32), nullable=False, default="pending")
    requested_by = Column(BigInteger, nullable=True)
    responded_by = Column(BigInteger, nullable=True)
    responded_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )
