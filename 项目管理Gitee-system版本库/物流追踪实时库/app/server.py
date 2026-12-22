"""FastAPI 应用装配与进程入口。"""

from __future__ import annotations

import asyncio
import datetime as dt
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.bootstrap import (
    Container,
    acquire_instance_lock,
    build_container,
    prepare_database,
)
from app.config import Settings, load_settings
from app.exceptions import ErrorCode, LogisticsError, SchemaMismatchError
from app.handlers import api, ops, ui
from app.handlers.deps import envelope
from app.logging_setup import LoggingConfig, configure_logging, get_logger, set_run_id
from app.middleware import RequestContextMiddleware
from app.utils.atomic import atomic_write_text

logger = get_logger("logistics.server")

STATIC_DIR = Path(__file__).resolve().parent / "static"

FALLBACK_HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>物流追踪实时库</title><body><h1>物流追踪实时库</h1>
<p>首页静态文件缺失，接口调试请访问 <a href="/docs">/docs</a>。</p></body></html>"""


async def _cost_sync_loop(container: Container, stop_event: asyncio.Event) -> None:
    """启动后立即同步一次，此后按配置间隔同步；失败后保持进程并等待下一轮。"""
    settings = container.settings
    interval_seconds = settings.feishu_sync_interval_minutes * 60
    if not settings.feishu_sync_start_on_launch:
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            return
        except TimeoutError:
            pass

    while not stop_event.is_set():
        try:
            await asyncio.to_thread(container.costs.sync, trigger_type="scheduled")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("定时同步飞书成本表失败，将在下一周期重试")
        next_sync = dt.datetime.now().astimezone() + dt.timedelta(seconds=interval_seconds)
        try:
            container.repository.set_meta(
                "cost_next_sync_at", next_sync.isoformat(timespec="seconds")
            )
        except Exception:
            logger.error("写入成本表下次同步时间失败", exc_info=True)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(LogisticsError)
    async def _domain_error(_: Request, exc: LogisticsError) -> JSONResponse:
        if exc.code == ErrorCode.ALL_RECORDS_REJECTED:
            container_metrics = getattr(app.state, "container", None)
            if container_metrics is not None:
                container_metrics.metrics["push_rejected_batches"] += 1
        if exc.http_status >= 500:
            logger.error("请求失败：%s", exc.message, exc_info=True)
        else:
            logger.warning("请求被拒：%s（%s）", exc.message, exc.code)
        return JSONResponse(
            status_code=exc.http_status,
            content=envelope(
                exc.details or None, code=1, message=exc.message, error_code=exc.code
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # 只回报字段位置与原因，绝不回显请求体（CR-6.5 / SR-6 / fastapi-stack §2.7）
        fields = [
            {
                "field": ".".join(str(part) for part in item.get("loc", ()) if part != "body"),
                "reason": item.get("msg", "校验失败"),
            }
            for item in exc.errors()
        ]
        logger.warning("请求体校验失败，涉及字段：%s", [item["field"] for item in fields])
        return JSONResponse(
            status_code=422,
            content=envelope(
                {"invalid_fields": fields},
                code=1,
                message="请求参数不合法",
                error_code=ErrorCode.INVALID_INPUT,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = ErrorCode.UNAUTHORIZED if exc.status_code == 401 else ErrorCode.INVALID_INPUT
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(None, code=1, message=str(exc.detail), error_code=code),
        )

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("未捕获异常：%s", exc, exc_info=True)
        return JSONResponse(
            status_code=500,
            content=envelope(None, code=1, message="服务内部错误", error_code=ErrorCode.INTERNAL_ERROR),
        )


def create_app(  # noqa: PLR0915
    settings: Settings | None = None, *, container: Container | None = None
) -> FastAPI:
    """构造应用。测试可注入 `container`（指向临时库）。"""
    resolved_settings = settings or load_settings()
    prepared = container or build_container(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        set_run_id()
        lock = acquire_instance_lock(resolved_settings)
        cost_task: asyncio.Task[None] | None = None
        cost_stop = asyncio.Event()
        try:
            version = prepare_database(resolved_settings)
            app.state.schema_version = version
            # 记录当前进程 PID（便于运维核对；它不是锁，锁是 data/logistics.lock）
            atomic_write_text(
                resolved_settings.db_path.parent / "server.pid", f"{os.getpid()}\n"
            )
            logger.info(
                "物流追踪实时库已就绪：db=%s schema_version=%d 到货偏移=%d 天 鉴权=%s",
                resolved_settings.database_public_name,
                version,
                resolved_settings.arrival_offset_days,
                resolved_settings.auth_mode,
            )
            if resolved_settings.auth_open:
                logger.warning(
                    "鉴权已临时关闭（AUTH_MODE=open）：任何能访问 %s:%d 的机器都能读全量物流数据，"
                    "也能向 /api/v1/records/push 写入。用完请尽快改回 AUTH_MODE=token（上游 "
                    "config.json 的 api_token/push_token 已在项目文档中备好）。",
                    resolved_settings.app_host,
                    resolved_settings.app_port,
                )
            elif not resolved_settings.auth_enabled:
                logger.warning("API_TOKEN 未配置：接口处于完全开放状态，仅限本机开发使用")
            if resolved_settings.feishu_sync_enabled:
                if resolved_settings.feishu_sync_configured:
                    cost_task = asyncio.create_task(
                        _cost_sync_loop(prepared, cost_stop),
                        name="feishu-cost-sync",
                    )
                    logger.info(
                        "飞书成本表定时同步已启用：每 %d 分钟",
                        resolved_settings.feishu_sync_interval_minutes,
                    )
                else:
                    logger.warning("飞书成本表同步已启用但配置不完整，本次不启动定时任务")
            yield
        finally:
            cost_stop.set()
            if cost_task is not None:
                cost_task.cancel()
                with suppress(asyncio.CancelledError):
                    await cost_task
            lock.release()

    app = FastAPI(
        title="物流追踪实时库",
        description=(
            "物流追踪实时库：到货时间 = 预计到港时间 + 固定天数。"
            "支持按 ASIN 查询到货时间、全量货件到货记录同步，以及接收其他系统推送的物流表 JSON。"
        ),
        version=__version__,
        lifespan=lifespan,
        # 面向调用方的可视化文档固定在 /docs；Swagger 仅作为可选调试入口。
        docs_url="/swagger" if resolved_settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if resolved_settings.enable_docs else None,
    )
    app.state.container = prepared

    origins = resolved_settings.cors_origin_list
    if origins:
        # 明确白名单，且不与 allow_credentials 同时开启（SR-3）
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["X-API-Token", "X-Push-Token", "Content-Type", "X-Request-Id"],
        )
    app.add_middleware(RequestContextMiddleware, container=prepared)
    _register_exception_handlers(app)

    app.include_router(ops.router)
    app.include_router(api.router)
    app.include_router(ui.router)

    @app.get("/docs", include_in_schema=False)
    def api_docs() -> object:
        page = STATIC_DIR / "api-docs.html"
        if page.exists():
            return FileResponse(page)
        return JSONResponse(status_code=503, content={"message": "API 文档页面缺失"})

    @app.get("/", include_in_schema=False)
    def index() -> object:
        page = STATIC_DIR / "index.html"
        if page.exists():
            return FileResponse(page)
        return JSONResponse(content=FALLBACK_HTML)

    @app.get("/costs", include_in_schema=False)
    def cost_page() -> object:
        page = STATIC_DIR / "costs.html"
        if page.exists():
            return FileResponse(page)
        return JSONResponse(status_code=503, content={"message": "成本表页面缺失"})

    return app


def main(port: int | None = None) -> int:
    """进程入口：配置日志 → 取锁 → 迁移校验 → 起 uvicorn（worker 固定 1）。"""
    try:
        settings = load_settings()
    except Exception as exc:
        print(f"[启动失败] {exc}", flush=True)
        return 2

    configure_logging(
        LoggingConfig(
            level=settings.log_level,
            log_dir=settings.log_dir,
            max_bytes=settings.log_max_bytes,
            backup_count=settings.log_backup_count,
        )
    )
    set_run_id()
    logger.info("启动物流追踪实时库 v%s（env=%s）", __version__, settings.app_env)

    try:
        application = create_app(settings)
    except SchemaMismatchError as exc:
        logger.error("数据库结构校验失败：%s", exc)
        return 1

    uvicorn.run(
        application,
        host=settings.app_host,
        port=port or settings.app_port,
        reload=False,
        workers=1,
        log_config=None,
        access_log=False,
    )
    logger.info("服务已退出")
    return 0


if __name__ == "__main__":  # pragma: no cover - 手工入口
    raise SystemExit(main())
