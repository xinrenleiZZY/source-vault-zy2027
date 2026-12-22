"""
虚拟机模型 — 企业内网可连接虚拟机列表。
通过 vm_roles 关联表与 Role 多对多（控制哪些角色可见该虚拟机）。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.database import Base


# M2M 关联表：vm_roles
vm_roles = Table(
    "vm_roles",
    Base.metadata,
    Column("vm_id", Integer, ForeignKey("vms.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)


class VirtualMachine(Base):
    __tablename__ = "vms"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False, default=1, index=True)
    name = Column(String(100), nullable=False, index=True)
    ip = Column(String(100), nullable=False)
    port = Column(Integer, default=3389, nullable=False)
    username = Column(String(100), nullable=True)
    # Fernet 密文包含版本前缀和认证标签，长度高于原明文上限。
    password = Column(String(1000), nullable=True)
    password_cipher = Column(Text, nullable=True)
    password_key_version = Column(String(32), nullable=True)
    password_updated_at = Column(DateTime(timezone=True), nullable=True)
    description = Column(String(500), nullable=True)
    sort_order = Column(Integer, default=0, nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # ---- relationships ----
    roles = relationship(
        "Role",
        secondary=vm_roles,
        back_populates="vms",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<VM id={self.id} name='{self.name}' ip='{self.ip}'>"
