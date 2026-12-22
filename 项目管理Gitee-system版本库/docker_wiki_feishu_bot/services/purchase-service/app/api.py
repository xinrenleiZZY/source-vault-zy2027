"""采购进度模块 API。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from . import services
from .config import SERVICE_TOKEN
from .scheduler import TASK_BY_SLOT, purchase_scheduler
from .schemas import PersonCreate, PersonUpdate


def require_token(authorization: str | None = Header(default=None)) -> None:
    if SERVICE_TOKEN and authorization != f"Bearer {SERVICE_TOKEN}":
        raise HTTPException(status_code=401, detail="模块认证失败")


router = APIRouter(
    prefix="/api/purchase",
    tags=["采购进度"],
    dependencies=[Depends(require_token)],
)


@router.get("/scheduler/status")
def scheduler_status():
    return purchase_scheduler.status()


@router.post("/scheduler/start")
def scheduler_start():
    purchase_scheduler.set_enabled(True)
    state = purchase_scheduler.status()
    return {
        "status": "ok",
        "enabled": state["enabled"],
        "msg": "采购提醒定时调度已启动（恢复各任务上次的启停配置）",
        "scheduler": state,
    }


@router.post("/scheduler/stop")
def scheduler_stop():
    purchase_scheduler.set_enabled(False)
    state = purchase_scheduler.status()
    return {
        "status": "ok",
        "enabled": state["enabled"],
        "msg": "采购提醒定时调度已全部停止，各任务配置已保留",
        "scheduler": state,
    }


@router.post("/scheduler/tasks/{slot}/start")
def scheduler_task_start(slot: str):
    if slot not in TASK_BY_SLOT:
        raise HTTPException(status_code=404, detail="定时任务不存在")
    scheduler = purchase_scheduler.set_task_enabled(slot, True)
    return {"status": "ok", "msg": "任务已启动", "scheduler": scheduler}


@router.post("/scheduler/tasks/{slot}/stop")
def scheduler_task_stop(slot: str):
    if slot not in TASK_BY_SLOT:
        raise HTTPException(status_code=404, detail="定时任务不存在")
    scheduler = purchase_scheduler.set_task_enabled(slot, False)
    return {"status": "ok", "msg": "任务已停止", "scheduler": scheduler}


@router.post("/trigger")
def trigger_reminder(slot: str, dry_run: bool = False):
    if slot not in {*TASK_BY_SLOT, "daily"}:
        raise HTTPException(
            status_code=400,
            detail="无效的提醒时段，可选：morning / due / evening / nightly；daily 仅保留历史兼容",
        )
    return services.run_purchase_reminder(slot, dry_run=dry_run)


@router.get("/logs")
def list_logs(limit: int = Query(20, ge=1, le=100)):
    return {"logs": services.list_logs(limit=limit)}


@router.get("/logs/{log_id}")
def log_detail(log_id: int):
    result = services.get_log(log_id)
    if not result:
        raise HTTPException(status_code=404, detail="日志不存在")
    return result


@router.get("/persons")
def list_persons():
    return services.list_persons()


@router.post("/persons")
def create_person(data: PersonCreate):
    return services.create_person(data.model_dump())


@router.put("/persons/{person_id}")
def update_person(person_id: int, data: PersonUpdate):
    result = services.update_person(
        person_id,
        data.model_dump(exclude_unset=True),
    )
    if not result:
        raise HTTPException(status_code=404, detail="人员不存在")
    return result


@router.delete("/persons/{person_id}")
def delete_person(person_id: int):
    if not services.delete_person(person_id):
        raise HTTPException(status_code=404, detail="人员不存在")
    return {"msg": "删除成功"}
