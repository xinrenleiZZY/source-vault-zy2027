# -*- coding: utf-8 -*-
"""JXSpace 第三方模块入口：/health /meta /api/it-task-remind/*。"""
from __future__ import annotations

import os

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from .runtime import get_reminder, probe, secret_source, storage_backend, storage_ready
from .scheduler import Scheduler

MODULE_ID = "it-task-remind"
MODULE_NAME = "IT任务提醒"
VERSION = "1.0.1"
SERVICE_TOKEN = (os.getenv("MODULE_SERVICE_TOKEN")
                 or os.getenv("IT_REMIND_SERVICE_TOKEN") or "").strip()
SCHEDULER_ON = os.environ.get("IT_REMIND_SCHEDULER", "true").lower() in ("1", "true", "yes")

app = FastAPI(title=MODULE_NAME, version=VERSION)
scheduler: Scheduler | None = None


@app.exception_handler(Exception)
async def _unhandled(request, exc: Exception) -> JSONResponse:
    """兜底：任何未捕获异常都返回 JSON，避免前端拿到纯文本 Internal Server Error。"""
    return JSONResponse(
        status_code=500,
        content={"detail": f"模块内部错误 {type(exc).__name__}: {exc}"},
    )


def require_token(authorization: str | None = Header(default=None)) -> None:
    if SERVICE_TOKEN and authorization != f"Bearer {SERVICE_TOKEN}":
        raise HTTPException(status_code=401, detail="模块认证失败")


@app.on_event("startup")
def _on_startup() -> None:
    global scheduler
    if SCHEDULER_ON:
        scheduler = Scheduler()
        scheduler.start()


@app.on_event("shutdown")
def _on_shutdown() -> None:
    if scheduler is not None:
        scheduler.stop()


@app.get("/health")
def health() -> dict:
    """真实检查关键依赖：配置 / 密钥 / 飞书令牌与群读取 / 运行态目录。

    飞书探针结果缓存 IT_REMIND_PROBE_TTL 秒（默认 300），避免平台 15 秒轮询打爆配额。
    """
    status = "ok"
    info: dict = {
        "module": MODULE_ID,
        "version": VERSION,
        "secret": secret_source(),
    }
    scheduler_info: dict = {"enabled": SCHEDULER_ON, "alive": False}
    if scheduler is not None:
        snap = scheduler.snapshot()
        scheduler_info.update({
            "enabled": SCHEDULER_ON,
            "alive": snap.get("alive"),
            "slot": snap.get("slot"),
            "last_tick": snap.get("last_tick"),
            "last_error": snap.get("last_error"),
        })
    info["scheduler"] = scheduler_info
    reminder = None
    try:
        reminder = get_reminder()
        info["config"] = {
            "table": reminder.cfg["source"].get("table_name"),
            "chat": reminder.cfg["notify"].get("chat_name"),
        }
    except Exception as exc:
        status = "degraded"
        info["error"] = f"{type(exc).__name__}: {exc}"

    feishu_probe = probe(reminder)
    info["feishu"] = feishu_probe
    if not feishu_probe.get("ok"):
        status = "degraded"

    info["storage"] = "ready" if storage_ready() else "unavailable"
    info["database"] = "up" if info["storage"] == "ready" else "down"
    info["database_backend"] = storage_backend()
    if info["storage"] != "ready":
        status = "degraded"

    if scheduler is not None and scheduler.last_error:
        status = "degraded"
        info["scheduler_error"] = scheduler.last_error
    info["status"] = status
    return info


@app.get("/meta")
def meta() -> dict:
    return {
        "id": MODULE_ID,
        "name": MODULE_NAME,
        "department": "IT部",
        "version": VERSION,
        "api_version": "v1",
        "health": "/health",
        "menu": [{"path": "/it-task-remind", "label": MODULE_NAME, "icon": "📌"}],
        "capabilities": ["it_remind.preview", "it_remind.run"],
    }


def _fail(exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": f"{type(exc).__name__}: {exc}"})


@app.get("/api/it-task-remind/preview", dependencies=[Depends(require_token)])
def preview(day: str | None = Query(default=None)) -> dict:
    """只读预览：今天会提醒谁、发什么原文，不发消息。"""
    try:
        return get_reminder().preview(day)
    except Exception as exc:
        return _fail(exc)


@app.post("/api/it-task-remind/run", dependencies=[Depends(require_token)])
def run(force: bool = Query(default=False)) -> dict:
    try:
        return get_reminder().run(force=force)
    except Exception as exc:
        return _fail(exc)


@app.get("/api/it-task-remind/state", dependencies=[Depends(require_token)])
def state() -> dict:
    try:
        data = get_reminder().state()
    except Exception as exc:
        return _fail(exc)
    data["scheduler"] = scheduler.snapshot() if scheduler else None
    return data
