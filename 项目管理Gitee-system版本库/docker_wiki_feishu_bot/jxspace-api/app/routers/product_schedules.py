"""产品部 - 调度规则 API"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.reminder import ScheduleRule
from app.reminder_db import get_db
from app.services.scheduler import ReminderScheduler

router = APIRouter(prefix="/api/product/schedules", tags=["产品部-调度规则"])

REMINDER_SCHEDULER = ReminderScheduler()

DAY_OF_WEEK_MAP = {
    "每天": "*",
    "周一": "0", "周二": "1", "周三": "2", "周四": "3",
    "周五": "4", "周六": "5", "周日": "6",
    "工作日": "0-4", "周末": "5,6",
}


class ScheduleCreate(BaseModel):
    hour: int
    minute: int = 0
    mode: str
    day_of_week: str = "*"
    cron_expr: str = ""
    name: Optional[str] = None
    enabled: bool = True


class ScheduleUpdate(BaseModel):
    hour: Optional[int] = None
    minute: Optional[int] = None
    mode: Optional[str] = None
    day_of_week: Optional[str] = None
    cron_expr: Optional[str] = None
    name: Optional[str] = None
    enabled: Optional[bool] = None


def _fmt_dow(dow: str) -> str:
    """将 day_of_week 数值转中文显示"""
    rev = {v: k for k, v in DAY_OF_WEEK_MAP.items()}
    return rev.get(dow, f"周{dow}")


@router.get("")
def list_schedules(db: Session = Depends(get_db)):
    rules = db.query(ScheduleRule).order_by(ScheduleRule.hour, ScheduleRule.minute).all()
    return [{"id": r.id, "hour": r.hour, "minute": r.minute, "mode": r.mode,
             "name": r.name, "enabled": r.enabled,
             "day_of_week": r.day_of_week or "*",
             "day_of_week_label": _fmt_dow(r.day_of_week or "*"),
             "cron_expr": r.cron_expr or ""} for r in rules]


@router.post("")
def create_schedule(data: ScheduleCreate, db: Session = Depends(get_db)):
    rule = ScheduleRule(hour=data.hour, minute=data.minute, mode=data.mode,
                        day_of_week=data.day_of_week, cron_expr=data.cron_expr,
                        name=data.name or f"模式{data.mode} @ {data.hour:02d}:{data.minute:02d}",
                        enabled=data.enabled)
    db.add(rule)
    db.commit()
    db.refresh(rule)
    if REMINDER_SCHEDULER:
        REMINDER_SCHEDULER.refresh()
    return {"id": rule.id, "msg": "创建成功"}


@router.put("/{rule_id}")
def update_schedule(rule_id: int, data: ScheduleUpdate, db: Session = Depends(get_db)):
    rule = db.query(ScheduleRule).filter(ScheduleRule.id == rule_id).first()
    if not rule:
        raise HTTPException(404, "规则不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(rule, k, v)
    db.commit()
    if REMINDER_SCHEDULER:
        REMINDER_SCHEDULER.refresh()
    return {"msg": "更新成功"}


@router.delete("/{rule_id}")
def delete_schedule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.query(ScheduleRule).filter(ScheduleRule.id == rule_id).first()
    if not rule:
        raise HTTPException(404, "规则不存在")
    db.delete(rule)
    db.commit()
    if REMINDER_SCHEDULER:
        REMINDER_SCHEDULER.refresh()
    return {"msg": "删除成功"}
