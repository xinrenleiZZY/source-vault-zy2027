"""日志与运行追踪（CR-7 / CR-9.1）。

- 每次请求生成 `run_id`，通过 ContextVar 贯穿日志；`run_id` 同时写入落库记录与响应头。
- 日志使用 RotatingFileHandler 轮转，禁止无限增长（CR-7.5）。
- 日志格式里的 `run_id` 由 RunIdFilter 注入，业务代码不需要显式传参。
"""

from __future__ import annotations

import logging
import sys
import uuid
from contextvars import ContextVar, Token
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.config import Settings

RUN_ID_DEFAULT = "-"
run_id_var: ContextVar[str] = ContextVar("run_id", default=RUN_ID_DEFAULT)

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] run_id=%(run_id)s %(message)s"


def new_run_id() -> str:
    """生成 run_id：时间戳 + 随机片段，既能被人读，也能唯一标识一次运行。"""
    return datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:8]


def current_run_id() -> str:
    return run_id_var.get()


def set_run_id(run_id: str) -> Token[str]:
    """设置当前 run_id，返回用于重置的 token（配合 try/finally）。"""
    return run_id_var.set(run_id or RUN_ID_DEFAULT)


def reset_run_id(token: Token[str]) -> None:
    run_id_var.reset(token)


class RunIdFilter(logging.Filter):
    """把当前 run_id 注入每条日志记录。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "run_id"):
            record.run_id = current_run_id()
        return True


def _header_value(scope: dict, name: str) -> str:
    target = name.lower().encode("latin-1")
    for key, value in scope.get("headers") or []:
        if key == target:
            return value.decode("latin-1").strip()
    return ""


class RunIdMiddleware:
    """纯 ASGI 中间件：为每个请求设置 run_id，并回写到响应头。

    用纯 ASGI（而非 BaseHTTPMiddleware）以保证 ContextVar 在同一个任务内传播，
    这样端点/服务/客户端里取到的都是同一个 run_id。
    """

    def __init__(self, app: Any, header_name: str = "X-Run-Id"):
        self.app = app
        self.header_name = header_name

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        run_id = _header_value(scope, self.header_name) or new_run_id()
        token = set_run_id(run_id)
        header_pair = (self.header_name.lower().encode("latin-1"), run_id.encode("latin-1"))

        async def send_with_run_id(message: dict) -> None:
            if message.get("type") == "http.response.start":
                headers = message.setdefault("headers", [])
                headers.append(header_pair)
            await send(message)

        try:
            await self.app(scope, receive, send_with_run_id)
        finally:
            reset_run_id(token)


def setup_logging(settings: Settings) -> None:
    """配置根日志：stderr + 轮转文件，均为结构化行格式。"""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    try:
        log_path = Path(settings.log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                log_path,
                maxBytes=max(settings.log_max_bytes, 64 * 1024),
                backupCount=max(settings.log_backup_count, 1),
                encoding="utf-8",
            )
        )
    except OSError as exc:
        # 不静默：文件日志不可用时降级为 stderr，并明确记录原因（CR-5.3）
        logging.getLogger("app").warning(
            "日志文件不可写，降级为仅 stderr：%s", exc, exc_info=True
        )

    run_id_filter = RunIdFilter()
    for handler in handlers:
        handler.addFilter(run_id_filter)

    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
        handlers=handlers,
        force=True,
    )
