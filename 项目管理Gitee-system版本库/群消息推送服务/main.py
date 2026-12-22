"""群消息推送服务 · 入口

- 统一管理店铺绩效、亚马逊 Coupon 等群消息推送服务
- 接收各服务业务数据并渲染成飞书群消息发送
- 返回"已发送"的响应，并落库供前端查询
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response

from app import __version__, catalog, db
from app.config import settings
from app.observability import RunIdMiddleware, setup_logging
from app.routers import api as api_router
from app.routers import ui as ui_router

STATIC_DIR = Path(__file__).resolve().parent / "app" / "static"

FALLBACK_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>群消息推送服务</title></head>
<body style="font-family:system-ui;padding:40px">
<h2>群消息推送服务</h2>
<p>前端页面缺失，请检查 <code>app/static/index.html</code>。</p>
<p>接口文档：<a href="/docs">/docs</a></p>
</body></html>
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging(settings)
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.log_dir).mkdir(parents=True, exist_ok=True)
    db.init_schema()
    catalog.ensure_catalog()
    logger = logging.getLogger("app")
    logger.info("%s 已启动，端口 %s", settings.app_name, settings.app_port)
    logger.info(
        "发送通道：%s（应用=%s 机器人=%s）",
        settings.channel,
        "就绪" if settings.app_ready else "未配置",
        "就绪" if settings.webhook_ready else "未配置",
    )
    yield
    logger.info("%s 已停止", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "统一管理多个群消息推送服务，支持机器人、群、人员与服务运行配置。"
    ),
    lifespan=lifespan,
)

# run_id：先用最外层中间件设置，保证日志/落库/响应头一致（CR-7.3）
app.add_middleware(RunIdMiddleware, header_name=settings.run_id_header)

# CORS：默认不开放跨域；需要时用 CORS_ALLOW_ORIGINS 配置白名单。
# 禁止 allow_origins=["*"] 与 allow_credentials=True 同时出现（SR-3）。
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router.router)
app.include_router(ui_router.router)


@app.get("/", include_in_schema=False)
async def index() -> Any:
    page = STATIC_DIR / "index.html"
    if page.exists():
        return FileResponse(page)
    return HTMLResponse(FALLBACK_HTML)


@app.get("/api-docs.html", include_in_schema=False)
async def api_docs() -> Any:
    page = STATIC_DIR / "api-docs.html"
    if page.exists():
        return FileResponse(page)
    return HTMLResponse(
        "<h2>开发文档页面缺失</h2><p>请检查 app/static/api-docs.html。</p>",
        status_code=404,
    )


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Any:
    icon = STATIC_DIR / "favicon.svg"
    if icon.exists():
        return FileResponse(icon)
    return Response(status_code=204)


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict[str, Any]:
    data = db.fetchone("SELECT COUNT(*) AS c FROM send_batches")
    services = db.fetchone("SELECT COUNT(*) AS c FROM push_services WHERE enabled = 1")
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "app": settings.app_name,
            "version": __version__,
            "port": settings.app_port,
            "channel": settings.channel,
            "app_ready": settings.app_ready,
            "webhook_ready": settings.webhook_ready,
            "batches": int(data["c"]) if data else 0,
            "services": int(services["c"]) if services else 0,
        },
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=False,
        workers=1,  # 进程内锁（threading.RLock）要求单进程，见 docs/runbook.md
    )
