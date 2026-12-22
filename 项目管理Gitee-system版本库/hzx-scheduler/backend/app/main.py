"""FastAPI 应用入口。"""
import logging
import os
import time
import json
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import audit_log, auth, scheduler, settings_service
from .auth import get_current_user
from .boot_config import BootStore
from .config import settings
from .database import SessionLocal, init_db
from .openapi_metadata import install_openapi_metadata
from .routers import (
    backup,
    boot,
    bots,
    chats,
    dashboard,
    email,
    logs,
    settings as settings_router,
    tasks,
    users,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
BOOT_STORE = BootStore(settings.data_dir)


def _wait_for_db(retries: int = 30, delay: float = 2.0) -> None:
    from sqlalchemy import text

    from .database import engine

    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            logger.info("数据库连接成功")
            return
        except Exception as e:  # noqa: BLE001
            logger.warning("数据库未就绪（第 %s 次）: %s", attempt, e)
            time.sleep(delay)
    raise RuntimeError("无法连接数据库，请检查 DATABASE_URL 与 PostgreSQL 服务状态")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _wait_for_db()
    init_db()
    db = SessionLocal()
    try:
        settings_service.ensure_defaults(db)
    finally:
        db.close()
    scheduler.start()
    logger.info("%s %s 已启动", settings.app_name, settings.app_version)
    yield
    scheduler.shutdown()
    logger.info("服务已关闭")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="HZX 定时任务系统企业门户 JWT 鉴权 API",
    docs_url=None,
    redoc_url=None,
    openapi_tags=[
        {"name": "认证与登录", "description": "企业门户 SSO、当前用户与退出"},
        {"name": "仪表盘", "description": "任务统计与关注任务"},
        {"name": "任务管理", "description": "定时任务配置、执行与日志"},
        {"name": "飞书配置", "description": "应用机器人、群聊和用户目标"},
        {"name": "日志审计", "description": "系统日志、运行日志与操作审计"},
        {"name": "备份恢复", "description": "创建、导入、导出和恢复业务数据"},
        {"name": "系统设置", "description": "应用设置、启动动画和邮件反馈"},
        {"name": "系统运维", "description": "健康检查和应用信息"},
    ],
)
app.state.boot_store = BOOT_STORE
install_openapi_metadata(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")] or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(boot.router)
for router in (
    dashboard.router,
    tasks.router,
    bots.router,
    chats.router,
    users.router,
    logs.router,
    settings_router.router,
    backup.router,
    email.router,
):
    app.include_router(router, dependencies=[Depends(get_current_user)])


@app.get("/api/health")
def health():
    scheduler.ensure_started()
    scheduler_status = scheduler.status()
    payload = {
        "status": "ok" if scheduler_status["healthy"] else "degraded",
        "name": settings.app_name,
        "version": settings.app_version,
        "scheduler": scheduler_status,
    }
    return JSONResponse(status_code=200 if scheduler_status["healthy"] else 503, content=payload)


@app.get("/api/app-info")
def app_info(user: dict = Depends(get_current_user)):
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "developer": settings.developer,
        "phone": settings.phone,
        "timezone": settings.timezone,
        "scheduler_interval_seconds": settings.scheduler_interval_seconds,
        "machine_ip": audit_log.get_machine_ip(),
        "portal_url": settings.portal_public_base_url,
    }


def _safe_json(value) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text.replace("<", "\\u003c").replace("\u2028", "").replace("\u2029", "")


def _spa_index() -> HTMLResponse:
    index = os.path.join(STATIC_DIR, "index.html")
    if not os.path.isfile(index):
        return JSONResponse(status_code=404, content={"detail": "frontend not built"})
    with open(index, "r", encoding="utf-8") as handle:
        html = handle.read()
    snippet = f"<script>window.__HZX_BOOT_CFG__={_safe_json(BOOT_STORE.load())};</script>"
    html = html.replace("</head>", snippet + "</head>", 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/docs", include_in_schema=False, dependencies=[Depends(get_current_user)])
def api_docs():
    path = os.path.join(STATIC_DIR, "docs.html")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="API 文档尚未构建")
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@app.get("/docs.html", include_in_schema=False, dependencies=[Depends(get_current_user)])
def api_docs_file():
    return RedirectResponse("/docs", status_code=302)


@app.get("/swagger", include_in_schema=False, dependencies=[Depends(get_current_user)])
def swagger_docs():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{settings.app_name} · Swagger",
        oauth2_redirect_url=None,
        swagger_ui_parameters={"persistAuthorization": True, "displayRequestDuration": True},
    )


@app.middleware("http")
async def enforce_same_origin(request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        allowed = {
            settings.app_public_base_url.rstrip("/"),
            *[item.strip().rstrip("/") for item in settings.cors_origins.split(",") if item.strip()],
        }
        if origin and origin.rstrip("/") not in allowed:
            return JSONResponse(status_code=403, content={"detail": "请求来源不受信任"})
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


# ===== 托管前端静态资源（Vite 构建产物）=====
if os.path.isdir(STATIC_DIR):
    _assets = os.path.join(STATIC_DIR, "assets")
    if os.path.isdir(_assets):
        app.mount("/assets", StaticFiles(directory=_assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        index = os.path.join(STATIC_DIR, "index.html")
        candidate = os.path.join(STATIC_DIR, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        if os.path.isfile(index):
            return _spa_index()
        return JSONResponse(status_code=404, content={"detail": "frontend not built"})
