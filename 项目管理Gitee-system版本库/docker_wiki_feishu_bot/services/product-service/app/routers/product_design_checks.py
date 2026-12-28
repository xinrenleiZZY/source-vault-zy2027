"""产品部 - 设计任务承接确认 API。"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from feishu_api_bot import get_tenant_access_token

from ..db import get_db
from ..models import (
    DesignPerson,
    GroupBotMapping,
    GroupChat,
    PersonBotIdentity,
    PersonSetting,
)
from ..services.bots import get_bot_by_app_id
from ..services.design_checks import (
    ensure_design_batch,
    deliver_design_receipt,
    finalize_design_check,
    get_design_check_stats,
    record_design_response,
    send_design_check,
)
from ..services.product_settings import get_design_check_chat_id

router = APIRouter(
    prefix="/api/product/design-checks",
    tags=["产品部-设计任务承接确认"],
)


class DesignPersonCreate(BaseModel):
    name: str
    open_id: str
    enabled: bool = True
    sort_order: int = 0


class DesignPersonUpdate(BaseModel):
    name: Optional[str] = None
    open_id: Optional[str] = None
    enabled: Optional[bool] = None
    sort_order: Optional[int] = None


class DesignResponseCreate(BaseModel):
    open_id: str
    answer: str
    source: str = "button"
    batch_id: Optional[int] = None
    response_message_id: str = ""
    parent_message_id: str = ""
    root_message_id: str = ""
    raw_text: str = ""


def _simple_person_name(name: str) -> str:
    return re.sub(
        r"^(开发设计[A-B]班-|设计[A-B]班-|开发助理[A-B]班-|开发[A-B]班-|开发-)",
        "",
        name.strip(),
    )


@router.get("/persons")
def list_design_persons(db: Session = Depends(get_db)):
    people = (
        db.query(DesignPerson)
        .order_by(DesignPerson.sort_order, DesignPerson.name)
        .all()
    )
    return [
        {
            "id": item.id,
            "name": item.name,
            "open_id": item.open_id,
            "enabled": item.enabled,
            "sort_order": item.sort_order,
        }
        for item in people
    ]


@router.post("/persons")
def create_design_person(data: DesignPersonCreate, db: Session = Depends(get_db)):
    if db.query(DesignPerson).filter(DesignPerson.open_id == data.open_id).first():
        raise HTTPException(400, "该 open_id 已存在")
    item = DesignPerson(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "msg": "创建成功"}


@router.put("/persons/{person_id}")
def update_design_person(
    person_id: int,
    data: DesignPersonUpdate,
    db: Session = Depends(get_db),
):
    item = db.get(DesignPerson, person_id)
    if not item:
        raise HTTPException(404, "设计人员不存在")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    db.commit()
    return {"msg": "更新成功"}


@router.delete("/persons/{person_id}")
def delete_design_person(person_id: int, db: Session = Depends(get_db)):
    item = db.get(DesignPerson, person_id)
    if not item:
        raise HTTPException(404, "设计人员不存在")
    db.delete(item)
    db.commit()
    return {"msg": "删除成功"}


@router.post("/persons/import-group")
def import_design_persons(db: Session = Depends(get_db)):
    """从指定群同步名称包含“设计”的成员，不删除现有名单。"""
    target_chat_id = get_design_check_chat_id()
    group = db.query(GroupChat).filter(GroupChat.chat_id == target_chat_id).first()
    mapping = (
        db.query(GroupBotMapping)
        .filter(GroupBotMapping.group_id == group.id)
        .first()
        if group
        else None
    )
    if not mapping:
        raise HTTPException(400, "目标群未绑定机器人")
    bot = get_bot_by_app_id(mapping.bot_app_id, include_secrets=True)
    if not bot:
        raise HTTPException(400, "机器人配置不可用")

    ok, token = get_tenant_access_token(bot["app_id"], bot["app_secret"])
    if not ok:
        raise HTTPException(502, f"获取飞书 Token 失败: {token}")
    response = requests.get(
        f"https://open.feishu.cn/open-apis/im/v1/chats/{target_chat_id}/members",
        params={"member_id_type": "open_id", "page_size": 100},
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )
    try:
        payload = response.json()
    except ValueError as exc:
        raise HTTPException(502, "飞书群成员接口返回无效数据") from exc
    if response.status_code != 200 or payload.get("code") != 0:
        raise HTTPException(502, f"读取群成员失败: {payload}")

    existing = {
        item.open_id: item
        for item in db.query(DesignPerson).all()
    }
    added = 0
    updated = 0
    for member in payload.get("data", {}).get("items", []):
        name = str(member.get("name") or "").strip()
        open_id = str(member.get("member_id") or "").strip()
        if not open_id.startswith("ou_") or "设计" not in name or "助理" in name:
            continue
        person = existing.get(open_id)
        if person:
            person.name = name
            updated += 1
        else:
            db.add(DesignPerson(name=name, open_id=open_id, enabled=True))
            added += 1
    db.flush()

    settings_by_name = {
        item.name: item
        for item in db.query(PersonSetting).all()
    }
    identities = {
        (item.person_id, item.bot_app_id): item
        for item in db.query(PersonBotIdentity).filter(
            PersonBotIdentity.bot_app_id == mapping.bot_app_id
        )
    }
    for design_person in db.query(DesignPerson).all():
        setting = settings_by_name.get(_simple_person_name(design_person.name))
        if not setting:
            continue
        identity = identities.get((setting.id, mapping.bot_app_id))
        if identity:
            identity.open_id = design_person.open_id
        else:
            db.add(
                PersonBotIdentity(
                    person_id=setting.id,
                    bot_app_id=mapping.bot_app_id,
                    open_id=design_person.open_id,
                )
            )
    db.commit()
    return {"added": added, "updated": updated, "msg": "设计人员同步完成"}


@router.post("/trigger")
def trigger_design_check(
    check_date: Optional[str] = None,
    is_test: bool = True,
    deadline_minutes: int = 30,
    chat_id: Optional[str] = None,
):
    try:
        day = date.fromisoformat(check_date) if check_date else date.today()
        return send_design_check(
            check_date=day,
            is_test=is_test,
            deadline_minutes=deadline_minutes,
            trigger_source="manual",
            chat_id=chat_id,
        )
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.post("/backfill-batch")
def backfill_batch(
    check_date: Optional[str] = None,
    is_test: bool = False,
    deadline_minutes: int = 0,
):
    """仅创建名单快照，不发送卡片。使用于测试或补偿。"""
    try:
        day = date.fromisoformat(check_date) if check_date else date.today()
        return ensure_design_batch(
            check_date=day,
            is_test=is_test,
            deadline_minutes=max(1, deadline_minutes or 30),
            trigger_source="manual",
        )
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.post("/finalize")
def finalize(
    check_date: Optional[str] = None,
    batch_id: Optional[int] = None,
):
    try:
        day = date.fromisoformat(check_date) if check_date else None
        return finalize_design_check(check_date=day, batch_id=batch_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@router.post("/schedule-finalize")
def schedule_finalize(batch_id: int, run_at: str):
    """为当前测试批次临时注册一次性汇总任务。"""
    from apscheduler.triggers.date import DateTrigger

    from .product_schedules import REMINDER_SCHEDULER

    try:
        run_time = datetime.fromisoformat(run_at)
    except ValueError as exc:
        raise HTTPException(400, "run_at 必须是 ISO 时间") from exc
    if run_time.tzinfo is None:
        run_time = run_time.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
    job = REMINDER_SCHEDULER.scheduler.add_job(
        func=finalize_design_check,
        trigger=DateTrigger(run_date=run_time),
        kwargs={"batch_id": batch_id},
        id=f"design_check_finalize_{batch_id}",
        replace_existing=True,
        misfire_grace_time=120,
        max_instances=1,
    )
    return {
        "status": "scheduled",
        "batch_id": batch_id,
        "job_id": job.id,
        "run_at": run_time.isoformat(),
    }


@router.post("/responses")
def create_response(
    data: DesignResponseCreate,
    background_tasks: BackgroundTasks,
):
    result = record_design_response(
        open_id=data.open_id,
        answer=data.answer,
        source=data.source,
        batch_id=data.batch_id,
        response_message_id=data.response_message_id,
        parent_message_id=data.parent_message_id,
        root_message_id=data.root_message_id,
        raw_text=data.raw_text,
    )
    if result.get("status") == "accepted":
        background_tasks.add_task(
            deliver_design_receipt,
            batch_id=result["batch_id"],
            recipient_id=result["recipient_id"],
        )
    return result


@router.get("/stats")
def stats(check_date: Optional[str] = None):
    try:
        day = date.fromisoformat(check_date) if check_date else date.today()
        return get_design_check_stats(day)
    except ValueError as exc:
        raise HTTPException(400, "日期格式必须为 YYYY-MM-DD") from exc
