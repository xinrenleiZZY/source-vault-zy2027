"""产品部 - 提醒触发与人员管理 API"""
import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

import jxspace_storage
from app.models.reminder import PersonSetting
from app.reminder_db import get_db
from app.services.reminder import run_reminder, scan_persons_from_analysis

router = APIRouter(prefix="/api/product/reminders", tags=["产品部-提醒管理"])


def _find_settings_json():
    """查找 settings.json 文件"""
    project_dir = os.environ.get("JXSPACE_PROJECT_DIR", "")
    data_dir = os.path.join(project_dir, "jxspace-framework") if project_dir else "/app/data"
    database_settings = jxspace_storage.path(
        "framework",
        "settings.json",
        local_root=data_dir,
    )
    if database_settings.exists():
        return database_settings
    if jxspace_storage.database_enabled():
        return None
    candidates = [
        os.path.join(project_dir, "jxspace-api", "data", "settings.json") if project_dir else "",
        os.path.join(project_dir, "settings.json") if project_dir else "",
        "/app/project/jxspace-api/data/settings.json",
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "settings.json"),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return None


class PersonCreate(BaseModel):
    name: str
    role: str
    open_id: str = ""
    enabled: bool = True
    mode1: bool = True
    mode2: bool = True
    mode3: bool = True
    mode4: bool = True


class PersonUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    open_id: Optional[str] = None
    enabled: Optional[bool] = None
    mode1: Optional[bool] = None
    mode2: Optional[bool] = None
    mode3: Optional[bool] = None
    mode4: Optional[bool] = None


@router.get("/persons")
def list_persons(db: Session = Depends(get_db)):
    persons = db.query(PersonSetting).order_by(PersonSetting.role, PersonSetting.name).all()
    return [{"id": p.id, "name": p.name, "role": p.role, "open_id": p.open_id,
             "enabled": p.enabled, "mode1": p.mode1, "mode2": p.mode2,
             "mode3": p.mode3, "mode4": p.mode4}
            for p in persons]


@router.post("/persons")
def create_person(data: PersonCreate, db: Session = Depends(get_db)):
    p = PersonSetting(**data.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": p.id, "msg": "创建成功"}


@router.put("/persons/{person_id}")
def update_person(person_id: int, data: PersonUpdate, db: Session = Depends(get_db)):
    p = db.query(PersonSetting).filter(PersonSetting.id == person_id).first()
    if not p:
        raise HTTPException(404, "人员不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return {"msg": "更新成功"}


@router.delete("/persons/{person_id}")
def delete_person(person_id: int, db: Session = Depends(get_db)):
    p = db.query(PersonSetting).filter(PersonSetting.id == person_id).first()
    if not p:
        raise HTTPException(404, "人员不存在")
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

        db.add(PersonSetting(
            name=name, role=role, open_id=open_id,
            enabled=True, mode1=True, mode2=True, mode3=True, mode4=True,
        ))
        existing.add((name, role))
        added += 1

    db.commit()
    total = db.query(PersonSetting).count()
    return {"added": added, "skipped": skipped, "total": total, "msg": f"新增 {added} 人，跳过 {skipped} 人，共 {total} 人"}
