"""产品部配置中心 API。"""
from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ProductSetting
from ..services.bots import load_bot_accounts
from ..services.product_settings import (
    DESIGN_CHECK_BOT_KEY,
    DESIGN_FOLLOWUP_BOT_KEY,
    WIKI_NODE_TOKEN_KEY,
    default_product_config,
    get_product_config,
    save_product_config,
)

router = APIRouter(prefix="/api/product/settings", tags=["产品部-配置中心"])
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


class ProductConfigUpdate(BaseModel):
    design_followup_bot_app_id: str = Field(min_length=1, max_length=64)
    design_check_bot_app_id: str = Field(min_length=1, max_length=64)
    wiki_node_token: str = Field(min_length=8, max_length=128)


def _validate_bot_app_id(app_id: str, label: str) -> str:
    clean_id = app_id.strip()
    configured = {
        item["app_id"]
        for item in load_bot_accounts(include_secrets=False)
    }
    if clean_id not in configured:
        raise HTTPException(400, f"{label}对应的机器人未配置")
    return clean_id


def _latest_update(db: Session) -> str | None:
    row = (
        db.query(ProductSetting)
        .order_by(ProductSetting.updated_at.desc())
        .first()
    )
    value = row.updated_at if row else None
    return value.isoformat() if isinstance(value, datetime) else None


def _response(db: Session) -> dict:
    config = get_product_config(db)
    return {
        "config": config,
        "defaults": default_product_config(),
        "bots": load_bot_accounts(include_secrets=False),
        "updated_at": _latest_update(db),
    }


@router.get("")
def read_settings(db: Session = Depends(get_db)):
    return _response(db)


@router.put("")
def update_settings(data: ProductConfigUpdate, db: Session = Depends(get_db)):
    followup_app_id = _validate_bot_app_id(
        data.design_followup_bot_app_id,
        "设计跟进默认机器人",
    )
    design_check_app_id = _validate_bot_app_id(
        data.design_check_bot_app_id,
        "设计确认默认机器人",
    )
    wiki_token = data.wiki_node_token.strip()
    if not TOKEN_PATTERN.fullmatch(wiki_token):
        raise HTTPException(400, "Wiki 节点 Token 格式不正确")

    save_product_config(
        db,
        {
            DESIGN_FOLLOWUP_BOT_KEY: followup_app_id,
            DESIGN_CHECK_BOT_KEY: design_check_app_id,
            WIKI_NODE_TOKEN_KEY: wiki_token,
        },
    )
    return {"message": "配置已保存，下一次任务运行立即生效", **_response(db)}
