"""启动动画配置接口。"""
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request

from ..auth import get_current_user
from ..boot_config import BootStore, DEFAULTS

router = APIRouter(prefix="/api/boot-config", tags=["startup-animation"])


def _store(request: Request) -> BootStore:
    return request.app.state.boot_store


@router.get("")
def read_boot_config(request: Request, user: dict = Depends(get_current_user)):
    return {"ok": True, "config": _store(request).load(), "defaults": dict(DEFAULTS)}


@router.post("")
def update_boot_config(
    request: Request,
    payload: Any = Body(...),
    user: dict = Depends(get_current_user),
):
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
    return {"ok": True, "config": _store(request).save(payload), "defaults": dict(DEFAULTS)}
