"""
App 模型 - 门户中的外部子系统应用。
通过 app_roles 关联表与 Role 多对多（控制哪些角色可见该应用）。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import relationship

from app.database import Base
from app.models.role import app_roles


class App(Base):
    __tablename__ = "apps"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(BigInteger, nullable=False, default=1, index=True)
    app_code = Column(String(64), nullable=True)
    name = Column(String(100), nullable=False, index=True)
    url = Column(String(500), nullable=False)
    # 支持 Emoji 或上传到 OSS 后的图片 URL。
    icon = Column(String(500), default="📦", nullable=False)
    description = Column(String(500), nullable=True)
    category = Column(String(50), nullable=True)
    health_check_url = Column(String(500), nullable=True)
    health_check_enabled = Column(Boolean, default=True, nullable=False)
    # 打开方式：new_tab（新标签页，默认）| self（当前页跳转，一般不用）
    open_mode = Column(String(20), default="new_tab", nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)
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
        secondary=app_roles,
        back_populates="apps",
        lazy="selectin",
    )

    # ------------------------------------------------------------------
    @property
    def role_names(self) -> list[str]:
        return [r.name for r in self.roles] if self.roles else []

    def __repr__(self) -> str:
        return f"<App id={self.id} name='{self.name}' url='{self.url}'>"
