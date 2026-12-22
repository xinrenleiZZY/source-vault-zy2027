"""采购部 - 产品采购进度提醒 API"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.orm import Session

from app.reminder_db import get_db, init_reminder_db
from app.models.reminder import PurchasePerson
from app.services.purchase import (run_purchase_reminder, get_purchase_logs,
                                   get_purchase_log, SLOT_META)
from app.routers.product_schedules import REMINDER_SCHEDULER

router = APIRouter(prefix="/api/purchase", tags=["采购部-采购跟进"])

VALID_SLOTS = {"morning", "due", "evening", "nightly", "daily"}


class PersonCreate(BaseModel):
    name: str
    open_id: str = ""
    role: str = "采购"
    enabled: bool = True


class PersonUpdate(BaseModel):
    name: Optional[str] = None
    open_id: Optional[str] = None
    role: Optional[str] = None
    enabled: Optional[bool] = None


# ── 定时一键启动 ──

@router.get("/scheduler/status")
def scheduler_status():
    """采购提醒四项定时任务及独立启停状态。"""
    return REMINDER_SCHEDULER.purchase_scheduler_status()


@router.post("/scheduler/start")
def scheduler_start():
    """一键启动采购提醒定时调度"""
    REMINDER_SCHEDULER.set_purchase_scheduler(True)
    return {"status": "ok",
            "msg": "采购提醒定时调度已启动（恢复各任务上次配置）",
            "scheduler": REMINDER_SCHEDULER.purchase_scheduler_status()}


@router.post("/scheduler/stop")
def scheduler_stop():
    """一键停止采购提醒定时调度"""
    REMINDER_SCHEDULER.set_purchase_scheduler(False)
    return {"status": "ok",
            "msg": "采购提醒定时调度已全部停止，任务配置已保留",
            "scheduler": REMINDER_SCHEDULER.purchase_scheduler_status()}


@router.post("/scheduler/tasks/{slot}/start")
def scheduler_task_start(slot: str):
    if slot not in VALID_SLOTS - {"daily"}:
        raise HTTPException(404, "定时任务不存在")
    REMINDER_SCHEDULER.set_purchase_task(slot, True)
    return {"status": "ok", "msg": "任务已启动",
            "scheduler": REMINDER_SCHEDULER.purchase_scheduler_status()}


@router.post("/scheduler/tasks/{slot}/stop")
def scheduler_task_stop(slot: str):
    if slot not in VALID_SLOTS - {"daily"}:
        raise HTTPException(404, "定时任务不存在")
    REMINDER_SCHEDULER.set_purchase_task(slot, False)
    return {"status": "ok", "msg": "任务已停止",
            "scheduler": REMINDER_SCHEDULER.purchase_scheduler_status()}


# ── 手动触发 ──

@router.post("/trigger")
def trigger_reminder(slot: str, dry_run: bool = False):
    """手动触发一次采购提醒（slot: morning / due / evening / nightly）"""
    if slot not in VALID_SLOTS:
        raise HTTPException(
            400,
            f"无效的提醒时段 {slot}，可选：morning / due / evening / nightly；daily 仅保留历史兼容",
        )
    return run_purchase_reminder(slot, dry_run=dry_run)


# ── 执行日志 ──

@router.get("/logs")
def list_logs(limit: int = 20):
    """最近采购提醒执行日志（简短摘要列表）"""
    return {"logs": get_purchase_logs(limit=limit)}


@router.get("/logs/{log_id}")
def log_detail(log_id: int):
    """单条采购提醒执行日志详情（含完整运行日志）"""
    lg = get_purchase_log(log_id)
    if not lg:
        raise HTTPException(404, "日志不存在")
    return lg


# ── 采购人员管理 ──

@router.get("/persons")
def list_persons(db: Session = Depends(get_db)):
    persons = db.query(PurchasePerson).order_by(PurchasePerson.role, PurchasePerson.name).all()
    return [{"id": p.id, "name": p.name, "open_id": p.open_id,
             "role": p.role, "enabled": p.enabled} for p in persons]


@router.post("/persons")
def create_person(data: PersonCreate, db: Session = Depends(get_db)):
    p = PurchasePerson(name=data.name.strip(), open_id=data.open_id,
                       role=data.role, enabled=data.enabled)
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "msg": "创建成功"}


@router.put("/persons/{person_id}")
def update_person(person_id: int, data: PersonUpdate, db: Session = Depends(get_db)):
    p = db.query(PurchasePerson).filter(PurchasePerson.id == person_id).first()
    if not p:
        raise HTTPException(404, "人员不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return {"msg": "更新成功"}


@router.delete("/persons/{person_id}")
def delete_person(person_id: int, db: Session = Depends(get_db)):
    p = db.query(PurchasePerson).filter(PurchasePerson.id == person_id).first()
    if not p:
        raise HTTPException(404, "人员不存在")
    db.delete(p)
    db.commit()
    return {"msg": "删除成功"}
