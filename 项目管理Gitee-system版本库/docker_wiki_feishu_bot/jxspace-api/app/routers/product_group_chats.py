"""产品部 - 群聊管理 API"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.reminder import GroupChat
from app.reminder_db import get_db

router = APIRouter(prefix="/api/product/group-chats", tags=["产品部-群聊管理"])


class GroupChatCreate(BaseModel):
    name: str
    chat_id: str
    enabled: bool = True
    mode1: bool = True
    mode2: bool = True
    mode3: bool = True
    mode4: bool = True


class GroupChatUpdate(BaseModel):
    name: Optional[str] = None
    chat_id: Optional[str] = None
    enabled: Optional[bool] = None
    mode1: Optional[bool] = None
    mode2: Optional[bool] = None
    mode3: Optional[bool] = None
    mode4: Optional[bool] = None


@router.get("")
def list_group_chats(db: Session = Depends(get_db)):
    chats = db.query(GroupChat).order_by(GroupChat.name).all()
    return [{"id": c.id, "name": c.name, "chat_id": c.chat_id,
             "enabled": c.enabled, "mode1": c.mode1, "mode2": c.mode2,
             "mode3": c.mode3, "mode4": c.mode4}
            for c in chats]


@router.post("")
def create_group_chat(data: GroupChatCreate, db: Session = Depends(get_db)):
    existing = db.query(GroupChat).filter(GroupChat.chat_id == data.chat_id).first()
    if existing:
        raise HTTPException(400, "该群聊已存在")
    gc = GroupChat(**data.model_dump())
    db.add(gc)
    db.commit()
    db.refresh(gc)
    return {"id": gc.id, "msg": "创建成功"}


@router.put("/{chat_id}")
def update_group_chat(chat_id: int, data: GroupChatUpdate, db: Session = Depends(get_db)):
    gc = db.query(GroupChat).filter(GroupChat.id == chat_id).first()
    if not gc:
        raise HTTPException(404, "群聊不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(gc, k, v)
    db.commit()
    return {"msg": "更新成功"}


@router.delete("/{chat_id}")
def delete_group_chat(chat_id: int, db: Session = Depends(get_db)):
    gc = db.query(GroupChat).filter(GroupChat.id == chat_id).first()
    if not gc:
        raise HTTPException(404, "群聊不存在")
    db.delete(gc)
    db.commit()
    return {"msg": "删除成功"}
