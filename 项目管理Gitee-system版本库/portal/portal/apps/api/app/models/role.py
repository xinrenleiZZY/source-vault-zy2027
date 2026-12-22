"""
Role 模型 + 两个 M2M 关联表：user_roles、app_roles。

注意：关联表必须在首次使用（import）前定义好，因此放在本文件顶部。
其他模型（User / App）会从本文件 import 对应的关联表对象。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    func,
)
from sqlalchemy.orm import relationship

from app.database import Base


# ---------------------------------------------------------------------------
# Association tables (M2M)
# ---------------------------------------------------------------------------
user_roles = Table(
    "user_roles",
    Base.metadata,
    Column(
        "user_id",
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "role_id",
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


app_roles = Table(
    "app_roles",
    Base.metadata,
    Column(
        "app_id",
        Integer,
        ForeignKey("apps.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "role_id",
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


# ---------------------------------------------------------------------------
# Role model
# ---------------------------------------------------------------------------
class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(String(200), nullable=True)
    is_system = Column(Boolean, default=False, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # ---- relationships ----
    users = relationship(
        "User",
        secondary=user_roles,
        back_populates="roles",
        lazy="selectin",
    )
    apps = relationship(
        "App",
        secondary=app_roles,
        back_populates="roles",
        lazy="selectin",
    )
    vms = relationship(
        "VirtualMachine",
        secondary="vm_roles",
        back_populates="roles",
        lazy="selectin",
        overlaps="roles",
    )

    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return f"<Role id={self.id} name='{self.name}' system={self.is_system}>"
