"""服务入口。

用法：

```powershell
# 开发
python -m api.app                     # 默认 0.0.0.0:6200
# 生产（容器）
uvicorn api.app:app --host 0.0.0.0 --port 6200
```

启动时启动自带调度器（可用 `KFW_SCHEDULER_ENABLED=false` 关掉，改由外部定时调用）。
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import paths
from .api import get_scheduler, router
from .contracts import HTTP_STATUS, ApiResponse, ErrorCode
from .facade import router as facade_router

logger = logging.getLogger("kfw.app")

SERVICE_NAME = "开发部问题记录 API"
SERVICE_VERSION = "1.0.0"
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 6200


class Utf8JSONResponse(JSONResponse):
    """带 `charset=utf-8` 的 JSON 响应。

    FastAPI 默认只发 `application/json`；PowerShell 5.1 / 老版 HTTP 客户端会因此
    按 Latin-1 解码，中文全变乱码（浏览器与 axios 不受影响，但调试时很难受）。
    """

    media_type = "application/json; charset=utf-8"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """服务生命周期：启动调度器、退出时停掉。

    Args:
        app: FastAPI 应用（框架传入）。

    Yields:
        None。
    """
    get_scheduler().start()
    logger.info(
        "%s %s 已启动：前缀=%s work_dir=%s",
        SERVICE_NAME,
        SERVICE_VERSION,
        paths.api_prefix(),
        paths.work_dir(),
    )
    yield
    get_scheduler().shutdown()
    logger.info("%s 已停止", SERVICE_NAME)


def _envelope(payload: ApiResponse, status_code: int) -> JSONResponse:
    """把统一外壳包成 JSON 响应。

    Args:
        payload: 响应体。
        status_code: HTTP 状态码。

    Returns:
        JSON 响应。
    """
    return Utf8JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))


async def _http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """把 Starlette 的 HTTPException 也包成统一外壳。

    Args:
        request: 当前请求。
        exc: 抛出的异常。

    Returns:
        统一格式的错误响应。
    """
    code = ErrorCode.BAD_REQUEST
    status_code = 500
    if isinstance(exc, StarletteHTTPException):
        code = {401: ErrorCode.UNAUTHORIZED, 404: ErrorCode.NOT_FOUND}.get(
            exc.status_code, ErrorCode.BAD_REQUEST
        )
        status_code = exc.status_code
    detail = str(getattr(exc, "detail", exc))
    logger.warning("请求 %s %s 失败：%s", request.method, request.url.path, detail)
    return _envelope(ApiResponse.fail(code, detail), status_code)


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """参数校验失败 → 统一外壳 + 400。

    Args:
        request: 当前请求。
        exc: 校验异常。

    Returns:
        统一格式的错误响应。
    """
    problems: list[Any] = []
    if isinstance(exc, RequestValidationError):
        problems = [
            {"loc": ".".join(str(part) for part in item.get("loc", [])), "msg": item.get("msg")}
            for item in exc.errors()
        ]
    logger.warning("请求 %s %s 参数非法：%s", request.method, request.url.path, problems)
    return _envelope(
        ApiResponse.fail(ErrorCode.BAD_REQUEST, "请求参数不合法", data={"errors": problems}),
        400,
    )


async def _unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底异常处理（记录堆栈，但只回一句人话）。

    Args:
        request: 当前请求。
        exc: 抛出的异常。

    Returns:
        统一格式的错误响应。
    """
    logger.error("请求 %s %s 未处理异常：%s", request.method, request.url.path, exc, exc_info=True)
    return _envelope(
        ApiResponse.fail(ErrorCode.INTERNAL, f"服务内部错误：{exc}"),
        HTTP_STATUS[ErrorCode.INTERNAL],
    )


def create_app() -> FastAPI:
    """构造 FastAPI 应用。

    在这里（而不是模块顶层）配日志：只引 import 本模块不至于把宿主的 root logger 改掉。

    Returns:
        已挂好路由与异常处理的应用。
    """
    logging.basicConfig(
        level=os.environ.get("KFW_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    prefix = paths.api_prefix()
    app = FastAPI(
        title=SERVICE_NAME,
        version=SERVICE_VERSION,
        description="把《开发部日常问题记录表》的 4 个子命令封装成 HTTP 接口。",
        lifespan=lifespan,
        docs_url=f"{prefix}/docs",
        redoc_url=None,
        openapi_url=f"{prefix}/openapi.json",
        default_response_class=Utf8JSONResponse,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(Exception, _unhandled_handler)
    app.include_router(facade_router)
    app.include_router(router, prefix=prefix, tags=["kfw"])
    return app


app = create_app()


def main() -> None:
    """命令行启动（`python -m api.app`）。"""
    import uvicorn

    uvicorn.run(
        app,
        host=os.environ.get("KFW_HOST", DEFAULT_HOST),
        port=int(os.environ.get("KFW_PORT", str(DEFAULT_PORT))),
        log_level=os.environ.get("KFW_LOG_LEVEL", "info"),
    )


if __name__ == "__main__":
    main()
