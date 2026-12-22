"""产品部 - 提醒触发与人员管理 API"""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import PersonBotIdentity, PersonSetting
from ..services.bots import find_settings_file, load_bot_accounts
from ..services.reminder import run_reminder, scan_persons_from_analysis

router = APIRouter(prefix="/api/product/reminders", tags=["产品部-提醒管理"])


def _find_settings_json():
    """查找 settings.json 文件"""
    return find_settings_file()


class PersonCreate(BaseModel):
    name: str
    role: str
    open_id: str = ""
    enabled: bool = True
    mode1: bool = True
    mode2: bool = True
    mode3: bool = True
    mode4: bool = True
    open_ids: Optional[dict[str, str]] = None


class PersonUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    open_id: Optional[str] = None
    enabled: Optional[bool] = None
    mode1: Optional[bool] = None
    mode2: Optional[bool] = None
    mode3: Optional[bool] = None
    mode4: Optional[bool] = None
    open_ids: Optional[dict[str, str]] = None


def _validate_open_ids(open_ids: dict[str, str] | None) -> dict[str, str]:
    if open_ids is None:
        return {}
    configured = {
        item["app_id"]
        for item in load_bot_accounts(include_secrets=False)
    }
    unknown = set(open_ids) - configured
    if unknown:
        raise HTTPException(400, "人员身份包含未配置的飞书机器人")
    return {
        str(app_id).strip(): str(open_id or "").strip()
        for app_id, open_id in open_ids.items()
    }


def _sync_person_identities(
    db: Session,
    person_id: int,
    open_ids: dict[str, str],
) -> None:
    db.query(PersonBotIdentity).filter(
        PersonBotIdentity.person_id == person_id
    ).delete(synchronize_session=False)
    for app_id, open_id in open_ids.items():
        if app_id and open_id:
            db.add(PersonBotIdentity(
                person_id=person_id,
                bot_app_id=app_id,
                open_id=open_id,
            ))


@router.get("/bots")
def list_reminder_bots():
    """返回可配置身份和群发的机器人，不包含 app_secret。"""
    return load_bot_accounts(include_secrets=False)


@router.get("/persons")
def list_persons(db: Session = Depends(get_db)):
    persons = db.query(PersonSetting).order_by(PersonSetting.role, PersonSetting.name).all()
    identities: dict[int, dict[str, str]] = {}
    for row in db.query(PersonBotIdentity):
        identities.setdefault(row.person_id, {})[row.bot_app_id] = row.open_id
    default_app_id = next(
        (
            item["app_id"]
            for item in load_bot_accounts(include_secrets=False)
            if item.get("is_default")
        ),
        "",
    )
    result = []
    for p in persons:
        open_ids = dict(identities.get(p.id, {}))
        if default_app_id and p.open_id and default_app_id not in open_ids:
            open_ids[default_app_id] = p.open_id
        result.append({
            "id": p.id,
            "name": p.name,
            "role": p.role,
            "open_id": p.open_id,
            "open_ids": open_ids,
            "enabled": p.enabled,
            "mode1": p.mode1,
            "mode2": p.mode2,
            "mode3": p.mode3,
            "mode4": p.mode4,
        })
    return result


@router.post("/persons")
def create_person(data: PersonCreate, db: Session = Depends(get_db)):
    payload = data.model_dump()
    open_ids = _validate_open_ids(payload.pop("open_ids", None))
    p = PersonSetting(**payload)
    db.add(p)
    db.flush()
    default_app_id = next(
        (
            item["app_id"]
            for item in load_bot_accounts(include_secrets=False)
            if item.get("is_default")
        ),
        "",
    )
    if default_app_id and p.open_id and default_app_id not in open_ids:
        open_ids[default_app_id] = p.open_id
    _sync_person_identities(db, p.id, open_ids)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "msg": "创建成功"}


@router.put("/persons/{person_id}")
def update_person(person_id: int, data: PersonUpdate, db: Session = Depends(get_db)):
    p = db.query(PersonSetting).filter(PersonSetting.id == person_id).first()
    if not p:
        raise HTTPException(404, "人员不存在")
    payload = data.model_dump(exclude_unset=True)
    open_ids_supplied = "open_ids" in payload
    open_ids = _validate_open_ids(payload.pop("open_ids", None))
    for k, v in payload.items():
        setattr(p, k, v)
    if open_ids_supplied:
        _sync_person_identities(db, p.id, open_ids)
    if "open_id" in payload:
        default_app_id = next(
            (
                item["app_id"]
                for item in load_bot_accounts(include_secrets=False)
                if item.get("is_default")
            ),
            "",
        )
        if default_app_id:
            identity = (
                db.query(PersonBotIdentity)
                .filter(
                    PersonBotIdentity.person_id == p.id,
                    PersonBotIdentity.bot_app_id == default_app_id,
                )
                .first()
            )
            if p.open_id:
                if identity:
                    identity.open_id = p.open_id
                else:
                    db.add(PersonBotIdentity(
                        person_id=p.id,
                        bot_app_id=default_app_id,
                        open_id=p.open_id,
                    ))
            elif identity:
                db.delete(identity)
    db.commit()
    return {"msg": "更新成功"}


@router.delete("/persons/{person_id}")
def delete_person(person_id: int, db: Session = Depends(get_db)):
    p = db.query(PersonSetting).filter(PersonSetting.id == person_id).first()
    if not p:
        raise HTTPException(404, "人员不存在")
    db.query(PersonBotIdentity).filter(
        PersonBotIdentity.person_id == person_id
    ).delete(synchronize_session=False)
    db.delete(p)
    db.commit()
    return {"msg": "删除成功"}


@router.post("/trigger")
def trigger_reminder(mode: str, dry_run: bool = False):
    result = run_reminder(mode, dry_run=dry_run)
    return result


@router.post("/scan-persons")
def scan_persons():
    """从最新分析结果自动扫描并补充人员到数据库"""
    result = scan_persons_from_analysis()
    return result


@router.post("/import-from-settings")
def import_persons_from_settings(db: Session = Depends(get_db)):
    """从 settings.json 的 users 列表批量导入人员到数据库"""
    path = _find_settings_json()
    if not path:
        raise HTTPException(400, "未找到 settings.json")

    try:
        with path.open("r", encoding="utf-8") as f:
            settings = json.load(f)
    except Exception as e:
        raise HTTPException(500, f"读取 settings.json 失败: {e}")

    users = settings.get("users", [])
    if not users:
        raise HTTPException(400, "settings.json 中无 users 列表")

    existing = {(p.name, p.role) for p in db.query(PersonSetting).all()}
    default_app_id = next(
        (
            item["app_id"]
            for item in load_bot_accounts(include_secrets=False)
            if item.get("is_default")
        ),
        "",
    )
    added = 0
    skipped = 0
    for u in users:
        name = u.get("name", "").strip()
        open_id = u.get("open_id", "")
        if not name:
            continue

        # 根据名称前缀判断角色
        if name.startswith("开发-") or name.startswith("开发助理-"):
            role = "负责人（开发）"
        else:
            role = "跟进负责人"

        if (name, role) in existing:
            skipped += 1
            continue

        person = PersonSetting(
            name=name, role=role, open_id=open_id,
            enabled=True, mode1=True, mode2=True, mode3=True, mode4=True,
        )
        db.add(person)
        db.flush()
        if default_app_id and open_id:
            db.add(PersonBotIdentity(
                person_id=person.id,
                bot_app_id=default_app_id,
                open_id=open_id,
            ))
        existing.add((name, role))
        added += 1

    db.commit()
    total = db.query(PersonSetting).count()
    return {"added": added, "skipped": skipped, "total": total, "msg": f"新增 {added} 人，跳过 {skipped} 人，共 {total} 人"}
