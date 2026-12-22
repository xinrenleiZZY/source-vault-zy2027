"""产品部设计跟进独立服务入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .config import API_VERSION, APP_NAME, APP_VERSION, MODULE_ID, SERVICE_TOKEN, SETTINGS_FILE
from .db import engine, init_db
from .routers.product_abnormal import router as abnormal_router
from .routers.product_design_checks import router as design_check_router
from .routers.product_group_chats import router as group_chat_router
from .routers.product_reminders import router as reminder_router
from .routers.product_schedules import REMINDER_SCHEDULER
from .routers.product_schedules import router as schedule_router
from .routers.product_settings import router as settings_router
from .routers.product_stats import router as stats_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    REMINDER_SCHEDULER.start()
    yield
    REMINDER_SCHEDULER.shutdown()


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_token(authorization: str | None = Header(default=None)) -> None:
    if SERVICE_TOKEN and authorization != f"Bearer {SERVICE_TOKEN}":
        raise HTTPException(status_code=401, detail="模块认证失败")


auth = [Depends(require_token)]
app.include_router(reminder_router, dependencies=auth)
app.include_router(schedule_router, dependencies=auth)
app.include_router(stats_router, dependencies=auth)
app.include_router(group_chat_router, dependencies=auth)
app.include_router(abnormal_router, dependencies=auth)
app.include_router(design_check_router, dependencies=auth)
app.include_router(settings_router, dependencies=auth)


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
        "settings_exists": SETTINGS_FILE.exists(),
        "scheduler_enabled": bool(getattr(REMINDER_SCHEDULER, "_job_map", {})),
        "scheduled_jobs": {
            job.id: job.next_run_time.isoformat() if job.next_run_time else None
            for job in REMINDER_SCHEDULER.scheduler.get_jobs()
        },
    }


@app.get("/meta")
def meta():
    return {
        "id": MODULE_ID,
        "name": "产品部设计跟进提醒",
        "department": "产品部",
        "version": APP_VERSION,
        "api_version": API_VERSION,
        "health": "/health",
        "menu": [
            {"path": "/product", "label": "提醒概览", "icon": "📢"},
            {"path": "/product/logs", "label": "任务日志", "icon": "📜"},
            {"path": "/product/schedules", "label": "定时设置", "icon": "⏰"},
            {"path": "/product/persons", "label": "人员管理", "icon": "👥"},
            {"path": "/product/group-chats", "label": "群聊管理", "icon": "💬"},
            {"path": "/product/design-checks", "label": "设计确认统计", "icon": "✅"},
            {"path": "/product/abnormal", "label": "异常任务清单", "icon": "📋"},
            {"path": "/product/data", "label": "数据中心", "icon": "📈"},
            {"path": "/product/config", "label": "配置中心", "icon": "⚙️"},
        ],
        "capabilities": [
            "persons.manage",
            "schedules.manage",
            "reminders.trigger",
            "logs.read",
            "abnormal.report",
            "design_checks.respond",
            "design_checks.stats",
            "settings.manage",
        ],
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
