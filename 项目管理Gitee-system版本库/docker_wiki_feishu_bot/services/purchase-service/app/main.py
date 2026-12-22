"""采购进度独立服务入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .api import router
from .config import (
    API_VERSION,
    APP_NAME,
    APP_VERSION,
    CONFIG_PATH,
    MODULE_ID,
    PROJECT_DIR,
)
from .db import engine, init_db
from .scheduler import purchase_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    purchase_scheduler.start()
    yield
    purchase_scheduler.shutdown()


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/health")
def health():
    database_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        database_ok = False

    return {
        "status": "ok" if database_ok else "degraded",
        "module": MODULE_ID,
        "version": APP_VERSION,
        "database": "up" if database_ok else "down",
        "script_exists": (PROJECT_DIR / "cgjd_main.py").exists(),
        "config_exists": CONFIG_PATH.exists(),
        "scheduler": purchase_scheduler.health_summary(),
    }


@app.get("/meta")
def meta():
    return {
        "id": MODULE_ID,
        "name": "产品采购进度提醒",
        "department": "采购部",
        "version": APP_VERSION,
        "api_version": API_VERSION,
        "health": "/health",
        "menu": [
            {"path": "/purchase", "label": "产品采购进度", "icon": "📊"},
            {"path": "/purchase/tasks", "label": "任务中心", "icon": "⏱"},
            {"path": "/purchase/persons", "label": "采购人员管理", "icon": "👥"},
            {"path": "/purchase/logs", "label": "执行日志", "icon": "📜"},
        ],
        "capabilities": ["persons.manage", "jobs.remind", "jobs.manage", "runs.read"],
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
