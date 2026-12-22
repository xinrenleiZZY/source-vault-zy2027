"""采购进度模块对外接口。

前端仍使用 /api/purchase/*，本适配层负责把请求转发给独立服务。
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from .client import purchase_client
from .schemas import PersonCreate, PersonUpdate

router = APIRouter(prefix="/api/purchase", tags=["采购部-采购进度（独立服务）"])


@router.get("/health")
def module_health():
    return purchase_client.health()


@router.get("/meta")
def module_meta():
    return purchase_client.meta()


@router.get("/scheduler/status")
def scheduler_status():
    return purchase_client.scheduler_status()


@router.post("/scheduler/start")
def scheduler_start():
    return purchase_client.start_scheduler()


@router.post("/scheduler/stop")
def scheduler_stop():
    return purchase_client.stop_scheduler()


@router.post("/scheduler/tasks/{slot}/start")
def scheduler_task_start(slot: str):
    return purchase_client.start_task(slot)


@router.post("/scheduler/tasks/{slot}/stop")
def scheduler_task_stop(slot: str):
    return purchase_client.stop_task(slot)


@router.post("/trigger")
def trigger_reminder(slot: str, dry_run: bool = False):
    return purchase_client.trigger(slot, dry_run=dry_run)


@router.get("/logs")
def list_logs(limit: int = Query(20, ge=1, le=100)):
    return purchase_client.list_logs(limit=limit)


@router.get("/logs/{log_id}")
def log_detail(log_id: int):
    return purchase_client.log_detail(log_id)


@router.get("/persons")
def list_persons():
    return purchase_client.list_persons()


@router.post("/persons")
def create_person(data: PersonCreate):
    return purchase_client.create_person(data.model_dump())


@router.put("/persons/{person_id}")
def update_person(person_id: int, data: PersonUpdate):
    return purchase_client.update_person(
        person_id,
        data.model_dump(exclude_unset=True),
    )


@router.delete("/persons/{person_id}")
def delete_person(person_id: int):
    return purchase_client.delete_person(person_id)
