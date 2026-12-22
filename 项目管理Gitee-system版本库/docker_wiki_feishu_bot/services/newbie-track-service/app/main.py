# -*- coding: utf-8 -*-
"""JXSpace 第三方模块入口：/health /meta /api/newbie-track/*。"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .newbie_track.timeutil import now_local
from .runtime import get_engine, secret_source
from .scheduler import SLOTS, Scheduler

MODULE_ID = "newbie-track"
MODULE_NAME = "新人带教跟踪"
VERSION = "1.0.10"
SERVICE_TOKEN = (os.getenv("MODULE_SERVICE_TOKEN") or os.getenv("NEWBIE_TRACK_SERVICE_TOKEN") or "").strip()
SCHEDULER_ON = os.environ.get("NEWBIE_TRACK_SCHEDULER", "true").lower() in ("1", "true", "yes")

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


class ReplyIn(BaseModel):
    sender: str
    text: str
    msg_id: str | None = None


class ReplayIn(BaseModel):
    hours: float = 6.0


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
    status = "ok"
    info: dict = {
        "module": MODULE_ID,
        "version": VERSION,
        "scheduler_enabled": SCHEDULER_ON,
        "secret": secret_source(),
    }
    try:
        engine = get_engine()
        store = engine.store
        info["state"] = "postgres" if hasattr(store, "url") else "file"
        if hasattr(store, "ping") and not store.ping():
            status = "degraded"
            info["database"] = "down"
        else:
            info["database"] = "up"
    except Exception as exc:
        status = "degraded"
        info["error"] = f"{type(exc).__name__}: {exc}"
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
        "department": "开发部",
        "version": VERSION,
        "api_version": "v1",
        "health": "/health",
        "menu": [
            {
                "path": "/newbie-track",
                "label": MODULE_NAME,
                "icon": "🧑‍🏫",
            }
        ],
        "capabilities": ["newbie.read", "newbie.run"],
    }


def _fail(exc: Exception) -> JSONResponse:
    """把初始化异常变成可读 JSON，避免前端只看到 Internal Server Error。"""
    return JSONResponse(
        status_code=503,
        content={"detail": f"{type(exc).__name__}: {exc}"},
    )


@app.get("/api/newbie-track/status", dependencies=[Depends(require_token)])
def status(day: str | None = Query(default=None)):
    try:
        engine = get_engine()
    except Exception as exc:
        return _fail(exc)
    target = date.fromisoformat(day) if day else date.today()
    try:
        report = engine._report(target)
    except Exception as exc:
        return _fail(exc)
    reader = getattr(engine, "reply_reader", None)
    return {
        "date": target.isoformat(),
        "workday": engine.cal.is_workday(target),
        "total": len(report.statuses),
        "filled": report.filled,
        "missing": report.missing,
        "unassigned": report.unassigned,
        "undated": report.undated,
        "issues": report.issues,
        "summary": report.summary_line(),
        "asks": engine.store.asks,
        "replies": reader.snapshot() if reader is not None else None,
        "scheduler": scheduler.snapshot() if scheduler else None,
    }


@app.post("/api/newbie-track/run", dependencies=[Depends(require_token)])
def run(slot: str = Query(..., description="17:30/17:50/18:00/09:00/09:30/10:00")) -> dict:
    if slot not in SLOTS:
        raise HTTPException(status_code=400, detail=f"未知时间点：{slot}")
    try:
        engine = get_engine()
        sent = engine.run_slot(slot)
    except Exception as exc:
        return _fail(exc)
    return {
        "slot": slot,
        "sent": len(sent),
        "messages": [getattr(m, "text", "")[:120] for m in sent],
    }


@app.post("/api/newbie-track/reply", dependencies=[Depends(require_token)])
def reply(body: ReplyIn) -> dict:
    try:
        engine = get_engine()
        sent = engine.handle_reply(body.sender, body.text, body.msg_id)
    except Exception as exc:
        return _fail(exc)
    return {"ok": True, "sent": len(sent)}


@app.post("/api/newbie-track/replay", dependencies=[Depends(require_token)])
def replay(body: ReplayIn | None = None) -> dict:
    """补跑：把最近 N 小时内已标已读的群消息清掉再解析一遍。"""
    try:
        engine = get_engine()
        reader = getattr(engine, "reply_reader", None)
        if reader is None:
            return {"ok": False, "detail": "reply_reader 未初始化"}
        hours = (body.hours if body else 6.0) or 6.0
        cutoff = now_local().timestamp() - hours * 3600
        items = reader._fetch()
        ids = [i.get("message_id") for i in items
               if int(i.get("create_time") or 0) / 1000.0 >= cutoff]
        cleared = engine.store.unsee(ids)
        engine.store.save()
        confirmed = reader.poll()
        return {"ok": True, "scanned": len(ids), "cleared": cleared,
                "confirmed": confirmed, "error": reader.last_error}
    except Exception as exc:
        return _fail(exc)


@app.post("/api/newbie-track/reload", dependencies=[Depends(require_token)])
def reload_config() -> dict:
    from .runtime import reset_engine

    try:
        reset_engine()
        engine = get_engine()
    except Exception as exc:
        return _fail(exc)
    return {"ok": True, "newcomers": len(engine.cfg.active_newcomers)}


ui_dir = Path(__file__).resolve().parent.parent / "ui"
app.mount("/ui", StaticFiles(directory=ui_dir, html=True), name="ui")
