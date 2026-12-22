"""产品部 - 群聊管理 API"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import GroupBotMapping, GroupChat
from ..services.bots import load_bot_accounts
from ..services.product_settings import (
    DESIGN_CHECK_CHAT_KEY,
    get_product_config,
    save_product_config,
)

router = APIRouter(prefix="/api/product/group-chats", tags=["产品部-群聊管理"])


class GroupChatCreate(BaseModel):
    name: str
    chat_id: str
    enabled: bool = True
    mode1: bool = True
    mode2: bool = True
    mode3: bool = True
    mode4: bool = True
    bot_app_id: Optional[str] = None


class GroupChatUpdate(BaseModel):
    name: Optional[str] = None
    chat_id: Optional[str] = None
    enabled: Optional[bool] = None
    mode1: Optional[bool] = None
    mode2: Optional[bool] = None
    mode3: Optional[bool] = None
    mode4: Optional[bool] = None
    design_check: Optional[bool] = None
    bot_app_id: Optional[str] = None


def _validate_bot_app_id(bot_app_id: str | None) -> str:
    clean_id = str(bot_app_id or "").strip()
    if not clean_id:
        return ""
    configured = {
        item["app_id"]
        for item in load_bot_accounts(include_secrets=False)
    }
    if clean_id not in configured:
        raise HTTPException(400, "指定的飞书机器人未配置")
    return clean_id


def _set_bot_mapping(
    db: Session,
    group_id: int,
    bot_app_id: str,
) -> None:
    mapping = (
        db.query(GroupBotMapping)
        .filter(GroupBotMapping.group_id == group_id)
        .first()
    )
    if not bot_app_id:
        if mapping:
            db.delete(mapping)
        return
    if mapping:
        mapping.bot_app_id = bot_app_id
    else:
        db.add(GroupBotMapping(group_id=group_id, bot_app_id=bot_app_id))


@router.get("/bots")
def list_bots():
    """返回可绑定机器人，不包含 app_secret。"""
    return load_bot_accounts(include_secrets=False)


@router.get("/design-check-target")
def get_design_check_target(db: Session = Depends(get_db)):
    """返回当前唯一的设计确认群，供回调监听服务实时读取。"""
    return {"chat_id": get_product_config(db)[DESIGN_CHECK_CHAT_KEY]}


@router.get("")
def list_group_chats(db: Session = Depends(get_db)):
    chats = db.query(GroupChat).order_by(GroupChat.name).all()
    design_check_chat_id = get_product_config(db)[DESIGN_CHECK_CHAT_KEY]
    mappings = {
        row.group_id: row.bot_app_id
        for row in db.query(GroupBotMapping)
    }
    return [{"id": c.id, "name": c.name, "chat_id": c.chat_id,
             "enabled": c.enabled, "mode1": c.mode1, "mode2": c.mode2,
             "mode3": c.mode3, "mode4": c.mode4,
             "design_check": c.chat_id == design_check_chat_id,
             "bot_app_id": mappings.get(c.id)}
            for c in chats]


@router.post("")
def create_group_chat(data: GroupChatCreate, db: Session = Depends(get_db)):
    existing = db.query(GroupChat).filter(GroupChat.chat_id == data.chat_id).first()
    if existing:
        raise HTTPException(400, "该群聊已存在")
    payload = data.model_dump()
    bot_app_id = _validate_bot_app_id(payload.pop("bot_app_id", None))
    gc = GroupChat(**payload)
    db.add(gc)
    db.flush()
    _set_bot_mapping(db, gc.id, bot_app_id)
    db.commit()
    db.refresh(gc)
    return {"id": gc.id, "bot_app_id": bot_app_id, "msg": "创建成功"}


@router.put("/{chat_id}")
def update_group_chat(chat_id: int, data: GroupChatUpdate, db: Session = Depends(get_db)):
    gc = db.query(GroupChat).filter(GroupChat.id == chat_id).first()
    if not gc:
        raise HTTPException(404, "群聊不存在")
    payload = data.model_dump(exclude_unset=True)
    design_check = payload.pop("design_check", None)
    current_design_chat_id = get_product_config(db)[DESIGN_CHECK_CHAT_KEY]
    if design_check is False and gc.chat_id == current_design_chat_id:
        raise HTTPException(400, "设计确认必须保留一个群")
    old_chat_id = gc.chat_id
    if "bot_app_id" in payload:
        bot_app_id = _validate_bot_app_id(payload.pop("bot_app_id"))
        _set_bot_mapping(db, gc.id, bot_app_id)
    for k, v in payload.items():
        setattr(gc, k, v)
    db.commit()
    if design_check is True:
        save_product_config(db, {DESIGN_CHECK_CHAT_KEY: gc.chat_id})
    elif old_chat_id == current_design_chat_id and gc.chat_id != old_chat_id:
        save_product_config(db, {DESIGN_CHECK_CHAT_KEY: gc.chat_id})
    return {"msg": "更新成功"}


@router.delete("/{chat_id}")
def delete_group_chat(chat_id: int, db: Session = Depends(get_db)):
    gc = db.query(GroupChat).filter(GroupChat.id == chat_id).first()
    if not gc:
        raise HTTPException(404, "群聊不存在")
    if gc.chat_id == get_product_config(db)[DESIGN_CHECK_CHAT_KEY]:
        raise HTTPException(400, "请先将其他群设置为设计确认群，再删除当前群")
    db.query(GroupBotMapping).filter(
        GroupBotMapping.group_id == chat_id
    ).delete(synchronize_session=False)
    db.delete(gc)
    db.commit()
    return {"msg": "删除成功"}
