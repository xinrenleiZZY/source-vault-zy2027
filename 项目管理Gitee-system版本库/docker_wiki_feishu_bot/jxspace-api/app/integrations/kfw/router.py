"""开发部日常问题记录模块对外接口。"""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, HTTPException, Query, status

from app.core.docker import docker_available, restart_container

from .client import kfw_client
from .schemas import ConfigUpdate, RunRequest, SchedulePatch

router = APIRouter(prefix="/api/kfw", tags=["开发部-日常问题记录"])
KFW_CONTAINER = "kfw-service"


@router.get("/health")
def module_health():
    return kfw_client.health()


@router.get("/module-meta")
def module_meta():
    return kfw_client.module_meta()


@router.get("/meta")
def task_meta():
    return kfw_client.task_meta()


@router.get("/config")
def config():
    return kfw_client.config()


@router.put("/config")
def update_config(payload: ConfigUpdate):
    return kfw_client.update_config(payload.content, payload.revision)


@router.post(
    "/restart",
    status_code=status.HTTP_202_ACCEPTED,
    summary="重启 kfw-service 容器",
)
def restart_kfw_service():
    """后台重启开发部服务，立即向前端返回受理结果。"""
    if not docker_available():
        raise HTTPException(status_code=503, detail="jxspace-api 未挂载 Docker socket，无法重启服务")

    def _worker() -> None:
        # 留出时间把 HTTP 202 响应完整返回给前端。
        time.sleep(0.5)
        restart_container(KFW_CONTAINER, timeout=60)

    threading.Thread(target=_worker, name="restart-kfw-service", daemon=True).start()
    return {
        "status": "accepted",
        "container": KFW_CONTAINER,
        "message": "重启指令已发送，kfw-service 将在数秒内恢复",
    }


@router.post("/tasks/{task}/run")
def run_task(
    task: str,
    payload: RunRequest | None = None,
    async_mode: bool = Query(default=False, alias="async"),
):
    data = payload or RunRequest()
    return kfw_client.run_task(
        task,
        date=data.date,
        refresh_roster=data.refresh_roster,
        dry_run=data.dry_run,
        async_mode=async_mode,
    )


@router.get("/tasks/{task}/log")
def task_log(task: str, lines: int = Query(default=200, ge=1, le=2000)):
    return kfw_client.task_log(task, lines=lines)


@router.get("/schedules")
def schedules():
    return kfw_client.schedules()


@router.put("/schedules/{task}")
def update_schedule(task: str, patch: SchedulePatch):
    return kfw_client.update_schedule(
        task,
        patch.model_dump(exclude_unset=True),
    )
