"""FastAPI 路由：API 封装对外的全部接口（6 个端点）。

分层约定：路由**只做参数校验 + 调服务 + 包响应**，业务逻辑在 `service` / `runner`。
所有端点返回统一外壳 `ApiResponse`，调用方一套解析逻辑即可。
"""

from __future__ import annotations

import logging
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from . import paths
from .config_store import ConfigConflictError, get_config, update_config
from .contracts import ApiResponse, ConfigUpdate, ErrorCode, LogTail, RunRequest, SchedulePatch
from .scheduler import TaskScheduler
from .service import TaskService
from .taskmeta import TASK_META, meta_of

logger = logging.getLogger("kfw.api")

DEFAULT_LINES = 200


@lru_cache(maxsize=1)
def get_service() -> TaskService:
    """HTTP 依赖：进程内共享的任务服务（同时提供并发锁）。

    Note:
        用 `lru_cache` 而不是模块级变量：既能让 FastAPI 注入，
        也方便测试 `cache_clear()` 重置。

    Returns:
        任务服务单例。
    """
    return TaskService()


@lru_cache(maxsize=1)
def get_scheduler() -> TaskScheduler:
    """HTTP 依赖：进程内共享的调度器。

    Returns:
        调度器单例。
    """
    return TaskScheduler(get_service())


def require_token(request: Request) -> None:
    """可选令牌校验：**默认关闭**，只有配了 `KFW_API_TOKEN` 才生效。

    Args:
        request: 当前请求。

    Raises:
        HTTPException: 令牌缺失或不匹配。
    """
    expected = paths.api_token()
    if not expected:
        return
    if request.headers.get("X-KFW-Token") != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌缺失或错误")


def _not_found(what: str) -> ApiResponse:
    """统一的 404 响应体。

    Args:
        what: 缺失对象描述。

    Returns:
        失败响应。
    """
    return ApiResponse.fail(ErrorCode.NOT_FOUND, f"找不到：{what}")


def _bad_request(message: str) -> ApiResponse:
    """统一的 400 响应体。

    Args:
        message: 人话原因。

    Returns:
        失败响应。
    """
    return ApiResponse.fail(ErrorCode.BAD_REQUEST, message)


router = APIRouter()


# ────────────────────────── 元信息 ──────────────────────────
@router.get("/health", summary="存活探针（免令牌，供容器 healthcheck）")
def health() -> ApiResponse:
    """服务存活探针。

    Returns:
        固定 ok。
    """
    return ApiResponse.success(data={"status": "ok", "ready": paths.CORE_ENTRY.is_file()})


@router.get("/meta", summary="任务清单 + 参数语义（前端据此动态渲染按钮）")
def meta() -> ApiResponse:
    """返回 4 个任务的元信息与当前安全开关。

    Returns:
        任务清单 + `dry_run`（是否只读演练）。
    """
    return ApiResponse.success(
        data={
            "tasks": [item.model_dump(mode="json") for item in TASK_META],
            "dry_run": paths.core_dry_run(),
            "scheduler_enabled": paths.scheduler_enabled(),
        }
    )


# ────────────────────────── 配置中心 ──────────────────────────
@router.get("/config", summary="读取完整 `.env` 配置")
def config(_: None = Depends(require_token)) -> ApiResponse:
    """返回 `.env` 原文、变量清单和修订号。"""
    try:
        return ApiResponse.success(data=get_config())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/config", summary="保存完整 `.env` 配置并立即用于下一次任务")
def save_config(
    payload: ConfigUpdate,
    _: None = Depends(require_token),
) -> ApiResponse:
    """校验、备份并保存 `.env` 原文。"""
    try:
        result = update_config(payload.content, payload.revision)
    except ConfigConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except OSError as exc:
        logger.error("保存配置失败：%s", exc, exc_info=True)
        return ApiResponse.fail(ErrorCode.INTERNAL, f"保存配置失败：{exc}")
    return ApiResponse.success(
        message="配置已保存；下一次任务运行将使用新值",
        data=result,
    )


# ────────────────────────── 触发 ──────────────────────────
@router.post("/tasks/{task}/run", summary="执行一次任务（同步；async=true 则异步）")
def run_task(
    task: str,
    payload: RunRequest | None = None,
    async_mode: bool = Query(default=False, alias="async"),
    service: TaskService = Depends(get_service),
    _: None = Depends(require_token),
) -> ApiResponse:
    """触发一个 core 子命令。

    Args:
        task: 子命令名（remind/check/missing/weekly）。
        payload: 请求体（字段全可选）。
        async_mode: True 时立刻返回 run_id，结果去 `/tasks/{task}/log` 看。
        service: 任务服务。

    Returns:
        统一响应。
    """
    request = payload or RunRequest()
    if async_mode:
        return service.submit(task, request)
    return service.run(task, request)


@router.get("/tasks/{task}/log", summary="该任务最新一次运行的日志尾巴")
def task_log(
    task: str,
    lines: int = Query(default=DEFAULT_LINES, ge=1, le=2000),
    _: None = Depends(require_token),
) -> ApiResponse:
    """取任务最新日志尾部。

    Args:
        task: 子命令名。
        lines: 行数。

    Returns:
        日志尾巴。
    """
    if meta_of(task) is None:
        return _bad_request(f"未知任务：{task}")
    return ApiResponse.success(data=tail_log(task, lines).model_dump(mode="json"))


# ────────────────────────── 调度 ──────────────────────────
@router.get("/schedules", summary="4 条调度（启用状态 / cron / 下次触发）")
def list_schedules(
    scheduler: TaskScheduler = Depends(get_scheduler),
    _: None = Depends(require_token),
) -> ApiResponse:
    """列出调度。

    Args:
        scheduler: 调度器。

    Returns:
        调度列表。
    """
    return ApiResponse.success(
        data={
            "enabled": paths.scheduler_enabled(),
            "items": [item.model_dump(mode="json") for item in scheduler.list_schedules()],
        }
    )


@router.put("/schedules/{task}", summary="改 cron 或启停（enabled=false 即暂停）")
def update_schedule(
    task: str,
    patch: SchedulePatch,
    scheduler: TaskScheduler = Depends(get_scheduler),
    _: None = Depends(require_token),
) -> ApiResponse:
    """更新调度配置。

    Args:
        task: 子命令名。
        patch: 变更内容。
        scheduler: 调度器。

    Returns:
        更新后的调度项。
    """
    try:
        item = scheduler.update(task, patch)
    except (KeyError, ValueError) as exc:
        return _bad_request(str(exc))
    return ApiResponse.success(message=f"{task} 调度已更新", data=item.model_dump(mode="json"))


# ────────────────────────── 日志读取 ──────────────────────────
def tail_log(task: str, lines: int = DEFAULT_LINES) -> LogTail:
    """读某个任务**最新**的日志文件尾巴。

    Args:
        task: 任务名。
        lines: 行数。

    Returns:
        日志尾巴结构；没有日志时 `path` 为空。
    """
    directory = paths.log_dir()
    if not directory.is_dir():
        return LogTail()
    candidates = [p for p in directory.glob(f"{task}_*.log") if p.is_file()]
    if not candidates:
        return LogTail()
    return tail_file(max(candidates, key=lambda item: item.name), lines)


def tail_file(path: Path, lines: int = DEFAULT_LINES) -> LogTail:
    """读文件末尾若干行。

    Args:
        path: 文件路径。
        lines: 行数。

    Returns:
        日志尾巴结构。
    """
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
        mtime = path.stat().st_mtime
    except OSError as exc:
        logger.error("读取日志失败：%s（%s）", path, exc, exc_info=True)
        return LogTail(path=str(path))
    return LogTail(
        path=str(path),
        mtime=datetime.fromtimestamp(mtime).isoformat(timespec="seconds"),
        lines=content.splitlines()[-max(1, lines) :],
    )


__all__ = ["get_scheduler", "get_service", "router", "tail_file", "tail_log"]
