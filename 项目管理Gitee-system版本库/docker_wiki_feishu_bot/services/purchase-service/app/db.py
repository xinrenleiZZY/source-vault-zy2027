"""采购进度模块数据库。"""
from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "")

if DATABASE_URL:
    connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=not DATABASE_URL.startswith("sqlite"),
        connect_args=connect_args,
    )
else:
    data_dir = Path(__file__).resolve().parents[1] / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{data_dir / 'purchase.db'}",
        connect_args={"check_same_thread": False},
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from .models import PurchaseLog

    Base.metadata.create_all(bind=engine)
    # create_all 不会为已存在的生产表补建新增索引，这里显式做幂等补建。
    for index in PurchaseLog.__table__.indexes:
        index.create(bind=engine, checkfirst=True)
