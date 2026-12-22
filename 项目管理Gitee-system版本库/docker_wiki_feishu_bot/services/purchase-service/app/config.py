"""采购进度独立服务配置。"""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "JXSpace 采购进度模块"
APP_VERSION = "1.1.0"
MODULE_ID = "purchase-progress"
API_VERSION = "v1"

SERVICE_TOKEN = os.getenv("PURCHASE_SERVICE_TOKEN", "")
RUN_TIMEOUT = float(os.getenv("PURCHASE_RUN_TIMEOUT", "300"))
_DEFAULT_SCHEDULER = (
    "1"
    if os.getenv("PURCHASE_BACKEND", "legacy").strip().lower() == "service"
    else "0"
)
_EXPLICIT_SCHEDULER = os.getenv("PURCHASE_SERVICE_SCHEDULER_ENABLED", "").strip()
SCHEDULER_ENABLED = (_EXPLICIT_SCHEDULER or _DEFAULT_SCHEDULER).lower() in {
    "1",
    "true",
    "yes",
    "on",
}


def _default_project_dir() -> Path:
    """本地开发时从仓库向上查找；容器内由环境变量覆盖。"""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "产品采购进度提醒项目"
        if candidate.exists():
            return candidate
    return Path("/app/legacy")


PROJECT_DIR = Path(os.getenv("PURCHASE_PROJECT_DIR") or _default_project_dir())
CONFIG_PATH = Path(
    os.getenv("PURCHASE_CONFIG_PATH", str(PROJECT_DIR / "config.json"))
)
