"""
FastAPI 应用入口：
  - CORS 中间件
  - lifespan 事件：检查 Alembic/IAM schema（禁止生产 create_all）
  - 注册路由前缀 /api
启动：
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

# 模型 / 数据库
from app.database import AsyncSessionLocal, engine
from app.health import readiness_response
from app.iam.models import IAMAuditLog
from app.models import (  # noqa: F401  确保注册到 metadata
    App,
    EmployeeBinding,
    Favorite,
    FeishuBinding,
    Notification,
    PortalResourceShare,
    Role,
    User,
    UserPresence,
    VirtualMachine,
    VMConnectionSession,
    VisitorEvent,
)
# 路由
from app.routers.auth import router as auth_router
from app.routers.roles import router as roles_router
from app.routers.users import router as users_router
from app.routers.apps import router as apps_router
from app.routers.vms import router as vms_router
from app.routers.search import router as search_router
from app.routers.notifications import router as notifications_router
from app.routers.favorites import router as favorites_router
from app.routers.analytics import router as analytics_router
from app.routers.approval_center import router as approval_center_router
from app.routers.feishu import router as feishu_router
from app.routers.employee_binding import router as employee_binding_router
from app.routers.knowledge import router as knowledge_router
from app.routers.skill_center import router as skill_center_router
from app.routers.security_center import router as security_center_router
from app.routers.portal import router as portal_router
from app.routers.resource_shares import router as resource_shares_router
from app.iam.router import router as iam_router
from app.services.skill_alerts import skill_alert_monitor
from app.services.vm_maintenance import vm_session_maintenance
from app.services.app_health import app_health_monitor
from app.services.branding import get_brand_profile, get_brand_profile_async
from app.services.access import client_ip_from_headers


logger = logging.getLogger("portal-api")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


# ---------------------------------------------------------------------------
# 启动时只检查迁移状态；账号/角色由迁移和受控引导命令创建
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Portal API starting... 检查 Alembic/IAM schema")
    runtime_brand = await get_brand_profile_async()
    app.title = f"{runtime_brand.portal.api_title} (Portal API)"
    app.description = runtime_brand.portal.description
    async with engine.begin() as conn:
        iam_ready = (
            await conn.execute(text("SELECT to_regclass('public.iam_user') IS NOT NULL"))
        ).scalar_one()
    if not iam_ready:
        raise RuntimeError(
            "IAM schema 尚未初始化：请先执行 `alembic upgrade head`，"
            "禁止在生产使用 create_all()"
        )
    logger.info("IAM schema ready，服务启动")
    alert_task = asyncio.create_task(skill_alert_monitor())
    vm_maintenance_task = asyncio.create_task(vm_session_maintenance())
    app_health_task = asyncio.create_task(app_health_monitor())
    yield
    # shutdown
    alert_task.cancel()
    vm_maintenance_task.cancel()
    app_health_task.cancel()
    with suppress(asyncio.CancelledError):
        await alert_task
    with suppress(asyncio.CancelledError):
        await vm_maintenance_task
    with suppress(asyncio.CancelledError):
        await app_health_task
    logger.info("Portal API shutting down...")
    await engine.dispose()


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
brand = get_brand_profile()
app = FastAPI(
    title=f"{brand.portal.api_title} (Portal API)",
    version="1.0.0",
    description=brand.portal.description,
    lifespan=lifespan,
)


_PUBLIC_API_PATHS = {
    "/api/health",
    "/api/branding/logo",
    "/api/branding/profile",
    "/api/docs",
    "/api/redoc",
    "/api/openapi.json",
}
_AUDITED_API_PREFIXES = (
    "/api/v1/iam/",
    "/api/portal/",
    "/api/apps",
    "/api/resource-shares",
    "/api/vms",
    "/api/search",
    "/api/notifications",
    "/api/favorites",
    "/api/analytics",
    "/api/feishu",
    "/api/employee-binding",
    "/api/knowledge",
)


def _audit_module_for_path(path: str) -> str:
    if path.startswith("/api/v1/iam/"):
        return "iam"
    if path.startswith("/api/portal/"):
        return "portal"
    return "portal"


@app.middleware("http")
async def api_cache_policy_and_failure_audit(request: Request, call_next):
    """Prevent caching of user data and record rejected authenticated API calls."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/"):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if path not in _PUBLIC_API_PATHS:
            response.headers.setdefault("Cache-Control", "no-store, private")
            response.headers.setdefault("Pragma", "no-cache")
            response.headers.setdefault("Vary", "Authorization")

    status_code = response.status_code
    route = request.scope.get("route")
    route_name = getattr(route, "name", None)
    principal = getattr(request.state, "iam_principal", None)
    if (
        status_code < 400
        or request.method == "OPTIONS"
        or principal is None
        or not route_name
        or not path.startswith(_AUDITED_API_PREFIXES)
    ):
        return response

    # sys_audit_log only accepts success/failure; the action and HTTP status
    # retain the distinction between authorization denial and other failures.
    result = "failure"
    detail = f"HTTP {status_code}"
    try:
        async with AsyncSessionLocal() as audit_db:
            audit_db.add(
                IAMAuditLog(
                    tenant_id=int(principal.tenant_id),
                    user_id=int(principal.user_id),
                    username=principal.username,
                    module=_audit_module_for_path(path),
                    action=str(route_name),
                    resource_type="api_request",
                    resource_id=None,
                    method=request.method,
                    path=path[:1000],
                    ip=client_ip_from_headers(
                        request.headers.get("x-forwarded-for"),
                        request.headers.get("x-real-ip"),
                        request.client.host if request.client else None,
                    )[:64],
                    user_agent=(request.headers.get("user-agent") or "")[:500] or None,
                    request_id=request.headers.get("x-request-id"),
                    trace_id=request.headers.get("x-trace-id"),
                    result=result,
                    http_status=status_code,
                    error_msg=detail,
                    extra={"route": str(route_name)},
                )
            )
            await audit_db.commit()
    except Exception:
        logger.exception("failed to write rejected API audit record")
    return response


@app.middleware("http")
async def enforce_https_for_authentication(request: Request, call_next):
    required = os.getenv("PORTAL_REQUIRE_HTTPS", "false").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
    scheme = forwarded or request.url.scheme
    if (
        required
        and request.url.path.startswith("/api/auth/")
        and scheme != "https"
    ):
        return JSONResponse(
            status_code=400,
            content={"detail": "必须通过 HTTPS 访问认证接口"},
        )
    return await call_next(request)

cors_origins = [
    item.strip()
    for item in os.getenv(
        "CORS_ALLOW_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:6680,http://127.0.0.1:6680",
    ).split(",")
    if item.strip()
]

# ---- CORS（显式白名单；不允许 credentials + wildcard 组合）----
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

# ---- 路由统一挂在 /api 前缀 ----
app.include_router(auth_router,  prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(roles_router, prefix="/api")
app.include_router(apps_router,  prefix="/api")
app.include_router(resource_shares_router, prefix="/api")
app.include_router(vms_router,   prefix="/api")
app.include_router(search_router, prefix="/api")
app.include_router(notifications_router, prefix="/api")
app.include_router(favorites_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")
app.include_router(approval_center_router)
app.include_router(feishu_router, prefix="/api")
app.include_router(employee_binding_router, prefix="/api")
app.include_router(knowledge_router, prefix="/api")
app.include_router(skill_center_router)
app.include_router(security_center_router)
app.include_router(portal_router, prefix="/api")
app.include_router(iam_router)


@app.get("/api/openapi.json", include_in_schema=False)
async def api_openapi_document():
    """Expose the generated contract through the same-origin `/api` proxy."""
    return app.openapi()


@app.get("/api/docs", include_in_schema=False)
async def api_swagger_ui() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} · Swagger UI",
    )


@app.get("/api/redoc", include_in_schema=False)
async def api_redoc() -> HTMLResponse:
    return get_redoc_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} · ReDoc",
    )


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return await readiness_response()


# ---------------------------------------------------------------------------
# 根路径：重定向到 /docs（方便开发浏览）
# ---------------------------------------------------------------------------
from fastapi.responses import RedirectResponse  # noqa: E402

from pathlib import Path  # noqa: E402

# 挂载静态文件目录（头像等）
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/", include_in_schema=False)
async def root_redirect():
    return RedirectResponse(url="/docs")
