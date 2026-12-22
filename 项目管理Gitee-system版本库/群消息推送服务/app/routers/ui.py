"""控制台页面专用查询接口（`/api/ui`）。

与 `/api/v1` 使用同一套可选令牌校验：配置了 `API_TOKEN` 时，控制台顶部
Token 输入框的值会随请求一起发送（页面已实现），因此不会破坏前端使用（SR-3）。
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app import catalog
from app.security import require_token
from app.services import get_record, list_records, summary
from app.schemas import (
    PersonnelCreate,
    PersonnelUpdate,
    RobotCreate,
    RobotUpdate,
    ServiceUpdate,
)

router = APIRouter(
    prefix="/api/ui",
    tags=["console"],
    dependencies=[Depends(require_token)],
)


def envelope(data: Optional[Any] = None, message: str = "ok", code: int = 0) -> Dict[str, Any]:
    return {"code": code, "message": message, "data": data if data is not None else {}}


@router.get("/summary")
async def ui_summary(service_key: str = Query(default="")) -> Dict[str, Any]:
    return envelope(summary(service_key=service_key))


@router.get("/config")
async def ui_config() -> Dict[str, Any]:
    return envelope(catalog.describe_runtime())


@router.get("/records")
async def ui_records(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    status: str = Query(default=""),
    keyword: str = Query(default=""),
    service_key: str = Query(default=""),
) -> Dict[str, Any]:
    return envelope(
        list_records(
            limit=limit,
            offset=offset,
            status=status,
            keyword=keyword,
            service_key=service_key,
        )
    )


@router.get("/records/{batch_no}")
async def ui_record_detail(batch_no: str) -> Dict[str, Any]:
    record = get_record(batch_no)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    return envelope(record)


@router.get("/services")
async def ui_services() -> Dict[str, Any]:
    return envelope({"items": catalog.list_services()})


@router.put("/services/{service_key}")
async def ui_service_update(
    service_key: str, payload: ServiceUpdate
) -> Dict[str, Any]:
    try:
        return envelope(catalog.update_service(service_key, payload.changes()))
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/robots")
async def ui_robots() -> Dict[str, Any]:
    return envelope({"items": catalog.list_robots()})


@router.post("/robots")
async def ui_robot_create(payload: RobotCreate) -> Dict[str, Any]:
    try:
        return envelope(catalog.create_robot(payload.model_dump()))
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/robots/{robot_id}")
async def ui_robot_update(
    robot_id: int, payload: RobotUpdate
) -> Dict[str, Any]:
    try:
        return envelope(catalog.update_robot(robot_id, payload.changes()))
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/robots/{robot_id}")
async def ui_robot_delete(robot_id: int) -> Dict[str, Any]:
    try:
        catalog.delete_robot(robot_id)
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return envelope({"deleted": robot_id})


@router.get("/robots/{robot_id}/personnel")
async def ui_personnel_list(robot_id: int) -> Dict[str, Any]:
    try:
        return envelope({"items": catalog.list_personnel(robot_id)})
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/robots/{robot_id}/personnel")
async def ui_personnel_create(
    robot_id: int, payload: PersonnelCreate
) -> Dict[str, Any]:
    try:
        return envelope(catalog.create_personnel(robot_id, payload.model_dump()))
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/robots/{robot_id}/personnel/import")
async def ui_personnel_import(
    robot_id: int, payload: Dict[str, str]
) -> Dict[str, Any]:
    try:
        return envelope(catalog.import_personnel(robot_id, payload))
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/personnel/{person_id}")
async def ui_personnel_update(
    person_id: int, payload: PersonnelUpdate
) -> Dict[str, Any]:
    try:
        return envelope(catalog.update_personnel(person_id, payload.changes()))
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/personnel/{person_id}")
async def ui_personnel_delete(person_id: int) -> Dict[str, Any]:
    try:
        catalog.delete_personnel(person_id)
    except catalog.CatalogError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return envelope({"deleted": person_id})
