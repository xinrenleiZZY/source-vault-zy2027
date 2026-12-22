"""门户账号与飞书身份绑定。"""
from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func

from app.database import Base


class FeishuBinding(Base):
    """仅保存发消息所需的飞书身份标识，不保存用户 access token。"""

    __tablename__ = "feishu_bindings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    open_id = Column(String(200), unique=True, nullable=False)
    union_id = Column(String(200), nullable=True)
    feishu_name = Column(String(200), nullable=True)
    avatar_url = Column(String(1000), nullable=True)
    bound_at = Column(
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
