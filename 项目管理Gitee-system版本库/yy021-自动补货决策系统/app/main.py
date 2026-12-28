"""FastAPI 应用入口"""

import hmac
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.database import init_db, close_db, engine, async_session_factory
from app.security import sso_configured
from app.tasks.scheduler import setup_scheduler, set_scheduler

logger = logging.getLogger(__name__)


def _setup_logging() -> None:
    """统一日志格式（Phase 1 / G-11 基础）：时间 + 级别 + 模块 + 消息，输出到 stdout。

    仅在 root 还没有 StreamHandler 时添加，避免与 uvicorn 自带配置重复打印。
    """
    level = getattr(logging, (settings.LOG_LEVEL or "INFO").upper(), logging.INFO)
    root = logging.getLogger()
    if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
        ))
        root.addHandler(handler)
    root.setLevel(level)


_setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    if settings.APP_ENV == "production":
        missing = []
        if not (settings.PORTAL_JWKS_URL or "").strip():
            missing.append("PORTAL_JWKS_URL")
        if not (settings.PORTAL_JWT_ISSUER or "").strip():
            missing.append("PORTAL_JWT_ISSUER")
        if not (settings.PORTAL_JWT_AUDIENCE or "").strip():
            missing.append("PORTAL_JWT_AUDIENCE")
        if not (settings.JWT_SECRET or "").strip():
            missing.append("JWT_SECRET")
        if settings.AUTH_LEGACY_HS256_ENABLED:
            missing.append("AUTH_LEGACY_HS256_ENABLED=false")
        if missing:
            raise RuntimeError("生产环境 JWT 配置不完整: " + ", ".join(missing))
    # 启动时
    await init_db()
    from app.services.audit_service import start_audit_worker

    await start_audit_worker()
    try:
        from app.services.sync_scheduler import ensure_sync_automation, ensure_sync_schedules

        await ensure_sync_automation()
        await ensure_sync_schedules()
    except Exception as e:
        logger.error(f"启动时同步周期计划初始化失败: {e}")
    try:
        from app.services.config_service import sync_settings_overrides

        async with async_session_factory() as session:
            applied = await sync_settings_overrides(session)
        logger.info(f"启动时自定义参数同步到 settings 完成: {applied}")
    except Exception as e:
        logger.error(f"启动时自定义参数同步失败: {e}")
    try:
        from app.services.station_registry import station_configuration_errors

        station_errors = station_configuration_errors()
        if station_errors:
            logger.warning("领星服务站路由配置不完整: %s", "；".join(station_errors))
        else:
            logger.info("领星服务站路由配置校验通过")
    except Exception as e:
        logger.error(f"领星服务站路由配置校验失败: {e}")
    try:
        from app.services.operator_sync import sync_operators_from_products

        async with async_session_factory() as session:
            stats = await sync_operators_from_products(session)
        logger.info(f"启动时运营人员同步完成: {stats}")
    except Exception as e:
        logger.error(f"启动时运营人员同步失败: {e}")
    try:
        from app.services.festival_year_roll import ensure_festival_year_current

        async with async_session_factory() as session:
            stats = await ensure_festival_year_current(session)
        logger.info(f"启动时节日日历年校验完成: {stats}")
    except Exception as e:
        logger.error(f"启动时节日日历年校验失败: {e}")
    try:
        # Phase 0 / G-14：把"进程被杀导致没有终态"的历史记录标记为 interrupted
        from app.tasks.scheduler import mark_stale_running_interrupted

        n = await mark_stale_running_interrupted(6)
        logger.info(f"启动巡检：标记 {n} 条超时 running 同步记录为 interrupted")
    except Exception as e:
        logger.error(f"启动巡检（超时 running 记录）失败: {e}")
    # Phase 3 / B-03：调度器归属可切换——外置模式下 API 不再启动 APScheduler
    scheduler = None
    if settings.RUN_SCHEDULER_IN_API:
        scheduler = setup_scheduler()
        set_scheduler(scheduler)
        scheduler.start()
        logger.info("进程内调度器已启动（RUN_SCHEDULER_IN_API=true）")
    else:
        logger.info("进程内调度器未启动（RUN_SCHEDULER_IN_API=false），定时任务由独立 scheduler 服务负责")
    # Phase 3 / B-04：后台任务持久化巡检 + 恢复未到期的定时任务
    try:
        from app.services import job_store

        # 单 worker 部署：进程一重启，内存里的执行协程即消失 → 遗留 running 行立即判为中断。
        # B-03：任务大厅单ASIN任务由调度服务执行，这里不碰（否则会误标别人的在跑任务）。
        n = await job_store.mark_orphan_running_interrupted(
            exclude_kinds=("task-hall-single", "plan-analysis")
        )
        logger.info(f"启动巡检：标记 {n} 条遗留 running 后台任务为 interrupted")
        n2 = await job_store.mark_stale_running_interrupted(6)
        logger.info(f"启动巡检：标记 {n2} 条超时后台任务为 interrupted")
    except Exception as e:
        logger.error(f"启动巡检（后台任务）失败: {e}")
    try:
        from app.api.v1.product_costs import resume_cost_import_jobs

        n_queue = await resume_cost_import_jobs()
        logger.info(f"启动恢复：{n_queue} 条成本表导入任务重新进入队列")
    except Exception as e:
        logger.error(f"启动恢复成本表导入任务失败: {e}")
    try:
        # 导出中心：进程重启后生成协程已消失，遗留未完成工单标记为中断
        from app.services import export_center as _export_center

        n3 = await _export_center.mark_interrupted()
        logger.info(f"启动巡检：标记 {n3} 条未完成导出工单为中断")
    except Exception as e:
        logger.error(f"启动巡检（导出工单）失败: {e}")
    try:
        from app.services.permission_service import ensure_permission_templates

        async with async_session_factory() as session:
            await ensure_permission_templates(session)
        logger.info("权限方案初始化完成")
    except Exception as e:
        logger.error(f"权限方案初始化失败: {e}")
    try:
        from datetime import datetime

        from apscheduler.triggers.date import DateTrigger

        from app.api.v1.calculation import _run_single_notify_task, _single_tasks
        from app.services.job_store import pending_scheduled_singles

        for p in (await pending_scheduled_singles()) if scheduler is not None else []:
            if not p.get("asin") or not p.get("run_at"):
                continue
            run_dt = datetime.fromisoformat(str(p["run_at"]))
            if run_dt <= datetime.now():
                continue
            task = {
                "id": p["task_id"], "asin": p["asin"], "operator": p.get("operator"),
                "created_by": p.get("created_by"),
                "run_at": p["run_at"], "status": "pending",
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "started_at": None, "finished_at": None, "stats": None, "error": None,
            }
            _single_tasks[p["task_id"]] = task
            scheduler.add_job(
                _run_single_notify_task, trigger=DateTrigger(run_date=run_dt), args=[task],
                id=f"task_hall_single_{p['task_id']}", name=f"单ASIN私发 {p['asin']}",
                replace_existing=True,
            )
            logger.info(f"启动恢复定时任务：{p['asin']} @ {run_dt:%Y-%m-%d %H:%M}")
    except Exception as e:
        logger.error(f"启动恢复定时任务失败: {e}")
    yield
    # 关闭时
    from app.services.audit_service import stop_audit_worker

    await stop_audit_worker()
    if scheduler is not None:
        scheduler.shutdown()
    await close_db()


app = FastAPI(
    title=settings.APP_NAME,
    description="AI驱动的跨境电商自动补货决策平台",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# CORS 配置：默认 * 不带凭证；生产环境建议通过 CORS_ORIGINS 配置白名单
_cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()] or ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 写操作鉴权（Phase 0 / G-04）：API_AUTH_TOKEN 为空时不生效 ──
_AUTH_EXEMPT_PATHS = {"/api/v1/app-info"}
@app.middleware("http")
async def _api_token_guard(request: Request, call_next):
    token = (settings.API_AUTH_TOKEN or "").strip()
    path = request.url.path
    if token and path.startswith("/api/v1") and path not in _AUTH_EXEMPT_PATHS:
        supplied = (request.headers.get("x-api-token") or "").strip()
        if supplied != token:
            return JSONResponse(
                status_code=401,
                content={"detail": "未授权：缺少或错误的 X-API-Token（Phase 0 G-04 写操作鉴权）"},
            )
    return await call_next(request)


@app.middleware("http")
async def _portal_jwt_guard(request: Request, call_next):
    """所有业务 API 都要求有效的门户用户 JWT。"""
    path = request.url.path
    if (
        request.method == "OPTIONS"
        or not path.startswith("/api/v1")
        or path in _AUTH_EXEMPT_PATHS
        or not sso_configured()
    ):
        return await call_next(request)

    from app.services import audit_service

    request.state.request_id = audit_service.new_request_id()
    started_at = time.perf_counter()

    def record_denial(status_code: int, detail: str | None = None) -> None:
        duration_ms = int((time.perf_counter() - started_at) * 1000)
        audit_service.record_visitor_event(
            request, status_code=status_code, duration_ms=duration_ms,
        )
        if getattr(request.state, "user", None):
            operation = audit_service.describe_operation(request, status_code)
            if operation is not None:
                audit_service.record_operation_event(
                    request, operation, status_code=status_code, error=detail,
                )

    from app.security import (
        access_token_from_request,
        get_current_user,
        resolve_portal_user,
    )
    from app.services.permission_service import (
        is_sensitive_api_request,
        permission_granted,
        required_api_permissions,
        resolve_portal_account,
    )

    try:
        user = get_current_user(request)
        user, app_access = await resolve_portal_user(
            user,
            access_token_from_request(request),
            force=is_sensitive_api_request(path, request.method),
        )
    except HTTPException as exc:
        audit_service.record_visitor_event(
            request, status_code=exc.status_code,
            duration_ms=int((time.perf_counter() - started_at) * 1000),
            actor={"user_id": None, "username": None, "display_name": None,
                   "actor_type": "anonymous", "channel": "web", "session_ref": None},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
    request.state.user = user
    if not app_access:
        record_denial(403, "当前账号无权访问本系统")
        return JSONResponse(
            status_code=403,
            content={
                "detail": "当前账号无权访问本系统，请联系管理员授权",
            },
        )
    method = request.method.upper()
    if user.get("token_type") == "service" and method in {"POST", "PUT", "PATCH", "DELETE"}:
        scopes = set(user.get("scopes") or [])
        if not (path.startswith("/api/v1/notifications") and "notifications:write" in scopes):
            record_denial(403, "内部服务令牌无权执行写操作")
            return JSONResponse(
                status_code=403,
                content={"detail": "内部服务令牌无权执行写操作"},
            )
    has_bearer = (request.headers.get("Authorization") or "").startswith("Bearer ")
    if (
        settings.CSRF_PROTECTION_ENABLED
        and method in {"POST", "PUT", "PATCH", "DELETE"}
        and not has_bearer
    ):
        csrf_cookie = str(request.cookies.get(settings.AUTH_CSRF_COOKIE_NAME) or "")
        csrf_header = str(request.headers.get(settings.AUTH_CSRF_HEADER_NAME) or "")
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
            record_denial(403, "CSRF 校验失败")
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF 校验失败，请刷新页面后重试"},
            )
        origin = (request.headers.get("Origin") or "").strip()
        allowed_origins = {
            value.strip().rstrip("/")
            for value in settings.AUTH_ALLOWED_ORIGINS.split(",")
            if value.strip()
        }
        if origin and origin.rstrip("/") not in allowed_origins:
            record_denial(403, f"请求来源不在允许列表: {origin}")
            return JSONResponse(
                status_code=403,
                content={"detail": "请求来源不在允许列表"},
            )
    async with async_session_factory() as session:
        account_access = await resolve_portal_account(session, user)
    request.state.account_access = account_access
    required = required_api_permissions(path, request.method)
    if not permission_granted(set(account_access["permissions"]), required):
        record_denial(403, "当前账号没有执行该功能的权限")
        return JSONResponse(
            status_code=403,
            content={"detail": "当前账号没有执行该功能的权限，请联系管理员授权"},
        )
    response = await call_next(request)
    duration_ms = int((time.perf_counter() - started_at) * 1000)
    response.headers["X-Request-Id"] = request.state.request_id
    audit_service.record_visitor_event(
        request, status_code=response.status_code, duration_ms=duration_ms,
    )
    job_id = getattr(request.state, "audit_job_id", None) or audit_service.extract_job_id(response)
    operation = audit_service.describe_operation(request, response.status_code, job_id=job_id)
    if operation is not None:
        audit_service.record_operation_event(
            request, operation, status_code=response.status_code,
            error=(f"HTTP {response.status_code}" if response.status_code >= 400 else None),
        )
    return response


@app.get("/")
async def root():
    """服务信息"""
    return {
        "name": app.title,
        "version": app.version,
        "env": settings.APP_ENV,
        "docs": "/docs",
        "health": "/health",
        "app_info": "/api/v1/app-info",
    }


async def _health_result():
    """健康检查结果（含数据库连通性，DB 不可用时返回 503）"""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        db_status = "error"

    if db_status != "ok":
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "env": settings.APP_ENV, "database": db_status},
        )
    return {"status": "ok", "env": settings.APP_ENV, "database": db_status}


@app.get("/health")
async def health_check():
    """健康检查"""
    return await _health_result()


@app.get("/api/health")
async def api_health_check():
    """健康检查别名（供前端经 /api 代理访问）"""
    return await _health_result()


# 注册路由
from app.api.auth import router as auth_router  # noqa: E402
from app.api.v1 import (  # noqa: E402
    products,
    sales,
    calculation,
    analysis,
    config,
    festival_calendar,
    category_leadtimes,
    sync_logs,
    sync_overview,
    operators,
    ai,
    product_costs,
    data_source,
    app_info,
    semantic_classifications,
    ops,
    purchase_orders,
    export_center,
    category_semantics,
    logistics_arrival,
    permissions,
    notifications,
    plans,
    audit,
)

app.include_router(auth_router)
app.include_router(products.router, prefix="/api/v1/products", tags=["产品管理"])
app.include_router(sales.router, prefix="/api/v1/sales", tags=["销量数据"])
app.include_router(calculation.router, prefix="/api/v1/calculation", tags=["计算任务"])
app.include_router(analysis.router, prefix="/api/v1/analysis", tags=["分析报告"])
app.include_router(config.router, prefix="/api/v1/config", tags=["自定义参数"])
app.include_router(festival_calendar.router, prefix="/api/v1/festival-calendar", tags=["节日日历"])
app.include_router(category_leadtimes.router, prefix="/api/v1/category-leadtimes", tags=["分类工期"])
app.include_router(sync_logs.router, prefix="/api/v1/sync-logs", tags=["同步日志"])
app.include_router(sync_overview.router, prefix="/api/v1/sync-overview", tags=["今日同步数据"])
app.include_router(operators.router, prefix="/api/v1/operators", tags=["运营人员管理"])
app.include_router(ai.router, prefix="/api/v1/ai", tags=["AI评估"])
app.include_router(product_costs.router, prefix="/api/v1/products", tags=["产品成本表"])
app.include_router(data_source.router, prefix="/api/v1/data-source", tags=["数据来源核验"])
app.include_router(app_info.router, prefix="/api/v1/app-info", tags=["应用信息"])
app.include_router(semantic_classifications.router, prefix="/api/v1/semantic-classifications", tags=["缓存天数语义分类"])
app.include_router(category_semantics.router, prefix="/api/v1/category-semantics", tags=["二级分类语义分析"])
app.include_router(ops.router, prefix="/api/v1/ops", tags=["运维观测"])
app.include_router(purchase_orders.router, prefix="/api/v1/purchase-orders", tags=["采购单产品明细"])
app.include_router(export_center.router, prefix="/api/v1/export-center", tags=["导出中心"])
app.include_router(logistics_arrival.router, prefix="/api/v1/logistics-arrival", tags=["物流到货"])
app.include_router(permissions.router, prefix="/api/v1/permissions", tags=["权限管理"])
app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["站内通知"])
app.include_router(plans.router, prefix="/api/v1/plans", tags=["方案大厅"])
app.include_router(audit.router, prefix="/api/v1/audit", tags=["审计日志"])
