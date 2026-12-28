"""JXSpace 插件入口：`/health`、`/meta`、`/api/product-category-sync-zzytest-platform/*`、`/ui/`。"""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from backend.plugin_env import ROOT, read_env, work_root
from backend.review_reminder import run_review_reminder

from .runner import Runner
from .scheduler import build_scheduler
from .timetable import CRON_JOBS, TIMEZONE

MODULE_ID = "product-category-sync-zzytest-platform"
MODULE_NAME = "新品产品分类（zzytest平台）"
DEPARTMENT = "开发部"
VERSION = "1.0.0"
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
    runner = Runner()
    reminder = Runner(run_review_reminder)
    scheduler = build_scheduler({"run_once": runner.tick, "remind": reminder.tick})
    scheduler.start()
    app.state.runner = runner
    app.state.reminder = reminder
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(title=MODULE_NAME, version=VERSION, lifespan=lifespan)
if _UI_DIR.is_dir():
    app.mount("/ui", StaticFiles(directory=str(_UI_DIR), html=True), name="ui")


def require_service_token(authorization: Annotated[str | None, Header()] = None) -> None:
    """仅当平台注入了 `MODULE_SERVICE_TOKEN` 时校验 Bearer 令牌。"""
    expected = os.getenv("MODULE_SERVICE_TOKEN", "").strip()
    if expected and authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="模块服务认证失败")


def _config_status() -> dict[str, bool]:
    """关键环境变量是否已配（只返回布尔）。"""
    values = read_env(ROOT / ".env")
    return {key: bool(str(values.get(key, "")).strip()) for key in _REQUIRED_ENV}


def _read_json(path: Path) -> dict[str, Any]:
    """读一个 JSON 对象；不存在或坏了返回空字典。"""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _latest_detail() -> dict[str, Any]:
    """最近一轮明细（`<work>/runs/*.json` 里文件名最大的那份）。"""
    files = sorted((work_root() / "runs").glob("*.json"))
    return _read_json(files[-1]) if files else {}


def _next_run(scheduler: Any) -> str:
    """下一个触发时间（ISO 字符串）；没有任务返回空串。"""
    job = scheduler.get_job(CRON_JOBS[0]["id"]) if scheduler is not None else None
    nxt = getattr(job, "next_run_time", None) if job is not None else None
    return nxt.isoformat() if nxt else ""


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
        "menu": [{"path": "/product-category-sync-zzytest-platform", "label": MODULE_NAME, "icon": "🏷️"}],
        "capabilities": ["product-category-sync-zzytest-platform.run"],
    }


@app.post("/api/product-category-sync-zzytest-platform/run")
def run_now(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """手动触发一轮分类（后台线程，立刻返回）。"""
    runner: Runner = request.app.state.runner
    return runner.trigger()


@app.post("/api/product-category-sync-zzytest-platform/remind")
def remind_now(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """手动触发一次审核提醒（后台线程，立刻返回）。"""
    reminder: Runner = request.app.state.reminder
    return reminder.trigger()


@app.get("/api/product-category-sync-zzytest-platform/status")
def status(request: Request, _: Annotated[None, Depends(require_service_token)]) -> dict[str, Any]:
    """调度状态 + 最近一轮结果（页面用）。"""
    runner: Runner = request.app.state.runner
    reminder: Runner = request.app.state.reminder
    return {
        "runner": runner.snapshot(),
        "reminder": reminder.snapshot(),
        "next_run": _next_run(getattr(request.app.state, "scheduler", None)),
        "last_run": _read_json(work_root() / "schedule_last_run.json"),
        "last_reminder": _read_json(work_root() / "review_last_run.json"),
        "detail": _latest_detail(),
        "config": _config_status(),
    }


@app.get("/api/product-category-sync-zzytest-platform/config-check")
def config_check(_: Annotated[None, Depends(require_service_token)]) -> dict[str, bool]:
    """关键环境变量是否就绪（只有布尔，没有值）。"""
    return _config_status()
