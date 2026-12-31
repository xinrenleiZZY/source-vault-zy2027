"""JXSpace 插件入口：`/health`、`/meta`、`/api/product-category-sync/*`、`/ui/`。"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from backend.name_check_run import check_names, daily_summary
from backend.plugin_env import ROOT, read_env, save_settings
from backend.review_reminder import run_review_reminder
from backend.schedule_run import run_once

from .config_fields import ALL_KEYS
from .runner import Runner
from .scheduler import build_scheduler
from .tasks import TASK_IDS, TASKS
from .timetable import CRON_JOBS, TIMEZONE
from .views import (
    dry_run_state,
    latest_detail,
    log_text,
    read_work_json,
    scheduler_rows,
    settings_view,
    storage_status,
)

MODULE_ID = "product-category-sync"
MODULE_NAME = "新品产品分类"
DEPARTMENT = "开发部"
VERSION = "1.2.0"
API_VERSION = "v1"

# 只报「配没配」的布尔，不返回任何值（密钥不进页面与日志）。
_REQUIRED_ENV = (
    "FEISHU_APP_ID",
    "FEISHU_APP_SECRET",
    "CATEGORY_TABLE_URL",
    "DIFY_BASE_URL",
    "DIFY_API_KEY",
    "DEEPSEEK_API_KEY",
)
_UI_DIR = Path(__file__).resolve().parent / "ui"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动即起调度器：不立刻跑一轮，等下一个触发点。"""
    runner = Runner(lambda dry_run=None: run_once(dry_run=dry_run))
    reminder = Runner(run_review_reminder)
    checker = Runner(check_names)
    summary = Runner(daily_summary)
    scheduler = build_scheduler(
        {
            "run_once": runner.tick,
            "remind": reminder.tick,
            "check_names": checker.tick,
            "name_summary": summary.tick,
        }
    )
    scheduler.start()
    app.state.runner = runner
    app.state.reminder = reminder
    app.state.checker = checker
    app.state.summary = summary
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(title=MODULE_NAME, version=VERSION, lifespan=lifespan)
if _UI_DIR.is_dir():
    app.mount("/ui", StaticFiles(directory=str(_UI_DIR), html=True), name="ui")
    # 平台只代理 `/api/<plugin-id>/*`：iframe entry 走这个挂载点。
    app.mount(
        "/api/product-category-sync/ui",
        StaticFiles(directory=str(_UI_DIR), html=True),
        name="ui-api",
    )


def require_service_token(authorization: Annotated[str | None, Header()] = None) -> None:
    """仅当平台注入了 `MODULE_SERVICE_TOKEN` 时校验 Bearer 令牌。"""
    expected = os.getenv("MODULE_SERVICE_TOKEN", "").strip()
    if expected and authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="模块服务认证失败")


def _config_status() -> dict[str, bool]:
    """关键环境变量是否已配（只返回布尔）。"""
    values = read_env(ROOT / ".env")
    return {key: bool(str(values.get(key, "")).strip()) for key in _REQUIRED_ENV}


def _next_run(scheduler: Any) -> str:
    """下一个触发时间（ISO 字符串）；没有任务返回空串。"""
    job = scheduler.get_job(CRON_JOBS[0]["id"]) if scheduler is not None else None
    nxt = getattr(job, "next_run_time", None) if job is not None else None
    return nxt.isoformat() if nxt else ""


def _runner_of(request: Request, task_id: str) -> Runner:
    """任务 id → Runner（未知任务抛 404）。"""
    mapping = {
        "run_once": getattr(request.app.state, "runner", None),
        "remind": getattr(request.app.state, "reminder", None),
        "check_names": getattr(request.app.state, "checker", None),
        "name_summary": getattr(request.app.state, "summary", None),
    }
    runner = mapping.get(task_id)
    if runner is None:
        raise HTTPException(status_code=404, detail=f"未知任务：{task_id}")
    return runner


@app.get("/health")
def health(request: Request) -> dict[str, Any]:
    """真实健康：调度器是否在跑（配置缺失只列状态，不回值）。"""
    scheduler = getattr(request.app.state, "scheduler", None)
    alive = bool(scheduler is not None and scheduler.running)
    missing = [key for key, ok in _config_status().items() if not ok]
    return {
        "status": "ok" if alive else "degraded",
        "module": MODULE_ID,
        "version": VERSION,
        "database": "disabled",
        "storage": storage_status(),
        "scheduler": {
            "enabled": alive,
            "alive": alive,
            "timezone": TIMEZONE,
            "jobs": [dict(job) for job in CRON_JOBS],
        },
        "config": {"missing": missing},
    }


@app.get("/meta")
def meta() -> dict[str, Any]:
    """平台目录与代理用的元数据。"""
    return {
        "id": MODULE_ID,
        "name": MODULE_NAME,
        "department": DEPARTMENT,
        "version": VERSION,
        "api_version": API_VERSION,
        "health": "/health",
        "menu": [{"path": "/product-category-sync", "label": MODULE_NAME, "icon": "🏷️"}],
        "capabilities": ["product-category-sync.run"],
    }


@app.post("/api/product-category-sync/run")
def run_now(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """手动触发一轮分类（后台线程，立刻返回）。"""
    runner: Runner = request.app.state.runner
    return runner.trigger()


@app.post("/api/product-category-sync/remind")
def remind_now(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """手动触发一次审核提醒（后台线程，立刻返回）。"""
    reminder: Runner = request.app.state.reminder
    return reminder.trigger()


@app.post("/api/product-category-sync/check-names")
def check_names_now(
    request: Request, _: Annotated[None, Depends(require_service_token)]
) -> dict[str, Any]:
    """手动触发一轮品名检查（后台线程，立刻返回）。"""
    checker: Runner = request.app.state.checker
    return checker.trigger()


@app.post("/api/product-category-sync/check-names-summary")
def name_summary_now(
    request: Request, _: Annotated[None, Depends(require_service_token)]
) -> dict[str, Any]:
    """手动触发一次当天品名汇总私聊（后台线程，立刻返回）。"""
    summary: Runner = request.app.state.summary
    return summary.trigger()


@app.get("/api/product-category-sync/status")
def status(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """调度状态 + 最近一轮结果（页面用）。"""
    runner: Runner = request.app.state.runner
    reminder: Runner = request.app.state.reminder
    checker: Runner = request.app.state.checker
    summary: Runner = request.app.state.summary
    return {
        "runner": runner.snapshot(),
        "reminder": reminder.snapshot(),
        "check_names": checker.snapshot(),
        "name_summary": summary.snapshot(),
        "next_run": _next_run(getattr(request.app.state, "scheduler", None)),
        "last_run": read_work_json("schedule_last_run.json"),
        "last_reminder": read_work_json("review_last_run.json"),
        "last_name_check": read_work_json("name_check/last_run.json"),
        "last_name_summary": read_work_json("name_check/summary_last_run.json"),
        "detail": latest_detail(),
        "config": _config_status(),
    }


@app.get("/api/product-category-sync/config-check")
def config_check(_: Annotated[None, Depends(require_service_token)]) -> dict[str, bool]:
    """关键环境变量是否就绪（只有布尔，没有值）。"""
    return _config_status()


@app.get("/api/product-category-sync/meta")
def api_meta(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """任务清单 + 调度开关 + 安全模式（页面渲染用）。"""
    scheduler = getattr(request.app.state, "scheduler", None)
    alive = bool(scheduler is not None and scheduler.running)
    return {
        "tasks": [dict(item) for item in TASKS],
        "timezone": TIMEZONE,
        "weekdays": "周一至周六",
        "dry_run": dry_run_state(),
        "scheduler": {"enabled": alive, "alive": alive},
    }


@app.post("/api/product-category-sync/tasks/{task_id}/run")
async def run_task(
    task_id: str, request: Request, _: Annotated[None, Depends(require_service_token)]
) -> dict[str, Any]:
    """执行一个任务（body `{dry_run: bool}` 可省；异步跑，立刻返回）。"""
    if task_id not in TASK_IDS:
        raise HTTPException(status_code=404, detail=f"未知任务：{task_id}")
    runner = _runner_of(request, task_id)
    dry_run: bool | None = None
    try:
        payload = await request.json()
    except ValueError:
        payload = {}
    if isinstance(payload, dict) and payload.get("dry_run") is not None:
        dry_run = bool(payload["dry_run"])
    return runner.trigger(dry_run=dry_run)


@app.get("/api/product-category-sync/schedules")
def schedules(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """两条调度的 cron 与下次触发时间（只读）。"""
    scheduler = getattr(request.app.state, "scheduler", None)
    alive = bool(scheduler is not None and scheduler.running)
    return {
        "enabled": alive,
        "timezone": TIMEZONE,
        "rows": scheduler_rows(scheduler),
    }


@app.get("/api/product-category-sync/tasks/{task_id}/log")
def task_log(
    task_id: str, _: Annotated[None, Depends(require_service_token)], lines: int = 200
) -> dict[str, Any]:
    """任务最近一次输出（日志尾巴 / 提醒消息预览）。"""
    if task_id not in TASK_IDS:
        raise HTTPException(status_code=404, detail=f"未知任务：{task_id}")
    return log_text(task_id, lines)


@app.get("/api/product-category-sync/settings")
def get_settings(_: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """配置中心：字段列表 + 是否已配置（密钥类不回值）。"""
    return settings_view()


@app.post("/api/product-category-sync/settings")
async def post_settings(
    request: Request, _: Annotated[None, Depends(require_service_token)]
) -> dict[str, Any]:
    """保存配置中心填写的值（空值不覆盖；写 `<work>/settings.json`，下一轮生效）。"""
    try:
        payload = await request.json()
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
    updates = {
        str(key).upper(): str(value)
        for key, value in payload.items()
        if str(key).upper() in ALL_KEYS and str(value).strip()
    }
    if not updates:
        raise HTTPException(status_code=400, detail="没有可保存的配置项")
    save_settings(updates)
    return settings_view()
