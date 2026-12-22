"""采购进度模块数据模型。

表名保持与现有系统一致，第一版直接复用同一个 PostgreSQL。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Index, Integer, String, Text

from .db import Base


class PurchasePerson(Base):
    __tablename__ = "purchase_persons"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    open_id = Column(String(100), default="")
    role = Column(String(20), default="采购")
    enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class PurchaseSetting(Base):
    __tablename__ = "purchase_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(50), unique=True, nullable=False)
    value = Column(String(200), default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class PurchaseLog(Base):
    __tablename__ = "purchase_logs"
    __table_args__ = (
        Index("ix_purchase_logs_slot_id", "slot", "id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trigger_time = Column(DateTime, default=datetime.now)
    slot = Column(String(20))
    status = Column(String(20), default="success")
    sent_count = Column(Integer, default=0)
    detail = Column(Text, default="")
    full_detail = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)
