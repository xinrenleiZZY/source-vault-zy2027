"""
User 模型，通过 user_roles 关联表与 Role 多对多。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.role import user_roles


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    # bcrypt 哈希后约 60 字符，留 255 保险
    password = Column(String(255), nullable=False)
    display_name = Column(String(100), nullable=True)
    email = Column(String(200), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # ---- relationships ----
    roles = relationship(
        "Role",
        secondary=user_roles,
        back_populates="users",
        lazy="selectin",
    )

    # ------------------------------------------------------------------
    @property
    def role_names(self) -> list[str]:
        """便捷属性：返回角色名称列表（例如 JWT / me 接口）。"""
        return [r.name for r in self.roles] if self.roles else []

    def __repr__(self) -> str:
        return f"<User id={self.id} username='{self.username}' enabled={self.enabled}>"
