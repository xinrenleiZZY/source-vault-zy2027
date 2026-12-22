"""请求上下文中间件：run_id、访问日志、限流、体积上限、安全响应头。"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.exceptions import ErrorCode, RateLimitedError
from app.handlers.deps import envelope
from app.logging_setup import get_logger, set_run_id

logger = get_logger("logistics.access")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    # 单文件前端只用内联脚本与内联样式，故放开 inline；其余一律同源
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    ),
}

WINDOW_SECONDS = 60


class RequestContextMiddleware(BaseHTTPMiddleware):
    """给每个请求分配 run_id，记录访问日志，并施加限流与体积上限。"""

    def __init__(self, app: Any, *, container: Any) -> None:
        super().__init__(app)
        self._container = container
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        settings = self._container.settings
        run_id = set_run_id(request.headers.get("X-Request-Id"))
        started = time.perf_counter()

        limit_response = self._check_limit(request, settings.rate_limit_per_minute)
        if limit_response is not None:
            return self._finish(limit_response, run_id, request, started)

        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > settings.max_request_bytes:
            self._container.metrics["rejected_too_large"] += 1
            too_large: Response = self._error_response(413, "请求体过大，请拆分为多批推送")
            return self._finish(too_large, run_id, request, started)

        response = await call_next(request)
        return self._finish(response, run_id, request, started)

    def _check_limit(self, request: Request, per_minute: int) -> Response | None:
        if per_minute <= 0:
            return None
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = self._hits[client]
        while bucket and now - bucket[0] > WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= per_minute:
            self._container.metrics["rate_limited"] += 1
            error = RateLimitedError("请求过于频繁，请稍后重试")
            logger.warning("触发限流：client=%s limit=%d/min", client, per_minute)
            return JSONResponse(
                status_code=error.http_status,
                content=envelope(
                    None,
                    code=1,
                    message=error.message,
                    error_code=error.code,
                    meta={"retry_after_seconds": WINDOW_SECONDS},
                ),
                headers={"Retry-After": str(WINDOW_SECONDS)},
            )
        bucket.append(now)
        return None

    @staticmethod
    def _error_response(status: int, message: str) -> JSONResponse:
        return JSONResponse(
            status_code=status,
            content=envelope(None, code=1, message=message, error_code=ErrorCode.INVALID_INPUT),
        )

    def _finish(self, response: Response, run_id: str, request: Request, started: float) -> Response:
        duration_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Run-Id"] = run_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        self._container.metrics["requests"] += 1
        if response.status_code >= 500:
            self._container.metrics["errors_5xx"] += 1
        elif response.status_code >= 400:
            self._container.metrics["errors_4xx"] += 1
        logger.info(
            "%s %s -> %d %.1fms client=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request.client.host if request.client else "-",
        )
        return response


__all__ = ["SECURITY_HEADERS", "RequestContextMiddleware"]
