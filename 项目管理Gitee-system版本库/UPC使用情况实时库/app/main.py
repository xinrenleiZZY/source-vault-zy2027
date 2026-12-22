"""UPC 使用情况实时库 —— FastAPI 入口

服务能力：
- 每小时自动同步领星 UPC 使用情况（启动后调度循环）
- 收到业务 API 请求时立即同步一次最新 UPC 情况
- 开放 API：UPC 查询 / 预分配通行证 / 审核确认凭证
- 网页：UPC 使用情况 / 使用记录 / 审核记录 / 同步记录
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.routers import open_api, ui
from app.sync import scheduler_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("upc.main")

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init()
    await db.init_schema()
    stop = asyncio.Event()
    scheduler_task = asyncio.create_task(scheduler_loop(stop))
    logger.info("UPC 使用情况实时库已启动")
    try:
        yield
    finally:
        stop.set()
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
        await db.close()


DOCS_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>API 文档 · UPC 使用情况实时库</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
  <link rel="stylesheet" href="/static/swagger-theme.css">
</head>
<body>
  <header class="swagger-topbar">
    <div class="brand">
      <div class="logo">UPC</div>
      <div>
        <h1>UPC 使用情况实时库 · API</h1>
        <div class="sub">接口在线调试（Parameters 参数面板 / Try it out）</div>
      </div>
    </div>
    <a class="home" href="/">← 返回监控台</a>
  </header>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.onload = function () {
      window.ui = SwaggerUIBundle({
        url: "/openapi.json",
        dom_id: "#swagger-ui",
        deepLinking: true,
        docExpansion: "list",
        displayRequestDuration: true,
        persistAuthorization: true,
        filter: true,
        showExtensions: true,
        tryItOutEnabled: true,
        presets: [SwaggerUIBundle.presets.apis],
        layout: "BaseLayout"
      });
    };
  </script>
</body>
</html>
"""


app = FastAPI(
    title="UPC 使用情况实时库",
    description=(
        "每小时 + 请求触发同步领星 UPC 使用情况入库（PostgreSQL）；"
        "开放 API 支持查询未使用 UPC、预分配 UPC 通行证、审核确认并返回审核凭证。"
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

app.include_router(open_api.router)
app.include_router(ui.router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "code": 1,
            "message": "请求参数不合法",
            "data": None,
            "detail": exc.errors(),
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": 1,
            "message": str(exc.detail),
            "data": None,
        },
    )


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/docs", include_in_schema=False)
async def custom_docs():
    return HTMLResponse(DOCS_HTML)


@app.get("/healthz", include_in_schema=False)
async def healthz():
    await db.execute("SELECT 1")
    return {"status": "ok"}
