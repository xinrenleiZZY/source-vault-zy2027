"""产品部运行配置的读取与持久化。"""
from __future__ import annotations

import os

from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import ProductSetting

DESIGN_FOLLOWUP_BOT_KEY = "design_followup_bot_app_id"
DESIGN_CHECK_BOT_KEY = "design_check_bot_app_id"
DESIGN_CHECK_CHAT_KEY = "design_check_chat_id"
WIKI_NODE_TOKEN_KEY = "wiki_node_token"

CONFIG_KEYS = (
    DESIGN_FOLLOWUP_BOT_KEY,
    DESIGN_CHECK_BOT_KEY,
    DESIGN_CHECK_CHAT_KEY,
    WIKI_NODE_TOKEN_KEY,
)

DEFAULT_FOLLOWUP_BOT_APP_ID = (
    os.getenv("DESIGN_FOLLOWUP_BOT_APP_ID", "").strip()
    or "cli_aa63224f03381d0f"
)
DEFAULT_DESIGN_CHECK_BOT_APP_ID = (
    os.getenv("DESIGN_CHECK_BOT_APP_ID", "").strip()
    or DEFAULT_FOLLOWUP_BOT_APP_ID
)
DEFAULT_DESIGN_CHECK_CHAT_ID = (
    os.getenv("DESIGN_CHECK_CHAT_ID", "").strip()
    or "oc_573f1235277381b02df28ba6c2f01609"
)
DEFAULT_WIKI_NODE_TOKEN = (
    os.getenv("WIKI_NODE_TOKEN", "").strip()
    or "HTY8bgZXiaruIrsDmurcKEM4nee"
)


def default_product_config() -> dict[str, str]:
    """返回未在配置中心保存时使用的兜底值。"""
    return {
        DESIGN_FOLLOWUP_BOT_KEY: DEFAULT_FOLLOWUP_BOT_APP_ID,
        DESIGN_CHECK_BOT_KEY: DEFAULT_DESIGN_CHECK_BOT_APP_ID,
        DESIGN_CHECK_CHAT_KEY: DEFAULT_DESIGN_CHECK_CHAT_ID,
        WIKI_NODE_TOKEN_KEY: DEFAULT_WIKI_NODE_TOKEN,
    }


def get_product_config(db: Session | None = None) -> dict[str, str]:
    """读取当前配置；数据库中的值优先于环境变量默认值。"""
    owns_session = db is None
    session = db or SessionLocal()
    result = default_product_config()
    try:
        rows = (
            session.query(ProductSetting)
            .filter(ProductSetting.key.in_(CONFIG_KEYS))
            .all()
        )
        for row in rows:
            value = str(row.value or "").strip()
            if value:
                result[row.key] = value
        return result
    finally:
        if owns_session:
            session.close()


def save_product_config(db: Session, values: dict[str, str]) -> dict[str, str]:
    """保存配置中心字段并返回保存后的完整配置。"""
    rows = {
        row.key: row
        for row in db.query(ProductSetting)
        .filter(ProductSetting.key.in_(CONFIG_KEYS))
        .all()
    }
    for key in CONFIG_KEYS:
        if key not in values:
            continue
        value = str(values[key] or "").strip()
        row = rows.get(key)
        if row:
            row.value = value
        else:
            db.add(ProductSetting(key=key, value=value))
    db.commit()
    return get_product_config(db)


def get_wiki_node_token() -> str:
    return get_product_config()[WIKI_NODE_TOKEN_KEY]


def get_followup_bot_app_id() -> str:
    return get_product_config()[DESIGN_FOLLOWUP_BOT_KEY]


def get_design_check_bot_app_id() -> str:
    return get_product_config()[DESIGN_CHECK_BOT_KEY]


def get_design_check_chat_id() -> str:
    return get_product_config()[DESIGN_CHECK_CHAT_KEY]
