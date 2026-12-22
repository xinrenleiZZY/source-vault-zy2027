"""采购进度业务服务和运行记录。"""
from __future__ import annotations

from datetime import datetime

from .db import SessionLocal, init_db
from .models import PurchaseLog, PurchasePerson
from .runner import SLOT_META, run_legacy

SCHEDULE_BY_SLOT = {
    "morning": "周一、周三、周五 09:00",
    "due": "每天 09:30",
    "evening": "周一、周三、周五 17:00",
    "nightly": "每天 23:00",
    "daily": "每天 09:30（历史兼容）",
}
SCHEDULE_FALLBACK = "每天 09:30 / 23:00 + 周一、周三、周五 09:00 / 17:00"


def list_persons() -> list[dict]:
    db = SessionLocal()
    try:
        persons = db.query(PurchasePerson).order_by(
            PurchasePerson.role, PurchasePerson.name
        ).all()
        return [
            {
                "id": person.id,
                "name": person.name,
                "open_id": person.open_id,
                "role": person.role,
                "enabled": person.enabled,
            }
            for person in persons
        ]
    finally:
        db.close()


def create_person(data: dict) -> dict:
    db = SessionLocal()
    try:
        person = PurchasePerson(
            name=str(data["name"]).strip(),
            open_id=data.get("open_id", ""),
            role=data.get("role", "采购"),
            enabled=data.get("enabled", True),
        )
        db.add(person)
        db.commit()
        db.refresh(person)
        return {"id": person.id, "msg": "创建成功"}
    finally:
        db.close()


def update_person(person_id: int, data: dict) -> dict | None:
    db = SessionLocal()
    try:
        person = db.query(PurchasePerson).filter(PurchasePerson.id == person_id).first()
        if not person:
            return None
        for key, value in data.items():
            setattr(person, key, value)
        db.commit()
        return {"msg": "更新成功"}
    finally:
        db.close()


def delete_person(person_id: int) -> bool:
    db = SessionLocal()
    try:
        person = db.query(PurchasePerson).filter(PurchasePerson.id == person_id).first()
        if not person:
            return False
        db.delete(person)
        db.commit()
        return True
    finally:
        db.close()


def run_purchase_reminder(slot: str, dry_run: bool = False) -> dict:
    init_db()
    result = {
        "status": "success",
        "slot": slot,
        "slot_name": SLOT_META.get(slot, slot),
        "schedule": SCHEDULE_BY_SLOT.get(slot, SCHEDULE_FALLBACK),
        "trigger_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sent_count": 0,
        "detail": "",
        "full_detail": "",
        "log_id": 0,
    }
    try:
        result.update(run_legacy(slot, dry_run=dry_run))
    except Exception as exc:  # noqa: BLE001
        result["status"] = "failed"
        result["detail"] = f"{type(exc).__name__}: {exc}"

    _save_log(result)
    return result


def _save_log(result: dict) -> None:
    db = SessionLocal()
    try:
        log = PurchaseLog(
            slot=result.get("slot", ""),
            status=result.get("status", "success"),
            sent_count=int(result.get("sent_count", 0) or 0),
            detail=result.get("detail", ""),
            full_detail=result.get("full_detail", ""),
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        result["log_id"] = log.id
    finally:
        db.close()


def list_logs(limit: int = 20) -> list[dict]:
    db = SessionLocal()
    try:
        logs = db.query(PurchaseLog).order_by(PurchaseLog.id.desc()).limit(limit).all()
        return [
            {
                "id": log.id,
                "trigger_time": log.trigger_time.strftime("%Y-%m-%d %H:%M:%S"),
                "slot": log.slot,
                "slot_name": SLOT_META.get(log.slot, log.slot),
                "status": log.status,
                "sent_count": log.sent_count,
                "detail": log.detail,
            }
            for log in logs
        ]
    finally:
        db.close()


def get_log(log_id: int) -> dict | None:
    db = SessionLocal()
    try:
        log = db.query(PurchaseLog).filter(PurchaseLog.id == log_id).first()
        if not log:
            return None
        return {
            "id": log.id,
            "trigger_time": log.trigger_time.strftime("%Y-%m-%d %H:%M:%S"),
            "slot": log.slot,
            "slot_name": SLOT_META.get(log.slot, log.slot),
            "status": log.status,
            "sent_count": log.sent_count,
            "detail": log.detail,
            "full_detail": log.full_detail or "",
        }
    finally:
        db.close()
