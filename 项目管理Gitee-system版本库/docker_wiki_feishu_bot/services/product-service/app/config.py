"""产品部独立服务配置。"""
from __future__ import annotations

import os
from pathlib import Path

import jxspace_storage

APP_NAME = "JXSpace 产品部设计跟进模块"
APP_VERSION = "1.0.0"
MODULE_ID = "product-reminder"
API_VERSION = "v1"

SERVICE_TOKEN = os.getenv("PRODUCT_SERVICE_TOKEN", "")
_DEFAULT_SCHEDULER = (
    "1"
    if os.getenv("PRODUCT_BACKEND", "legacy").strip().lower() == "service"
    else "0"
)
_EXPLICIT_SCHEDULER = os.getenv("PRODUCT_SERVICE_SCHEDULER_ENABLED", "").strip()
SCHEDULER_ENABLED = (_EXPLICIT_SCHEDULER or _DEFAULT_SCHEDULER).lower() in {
    "1",
    "true",
    "yes",
    "on",
}


def _find_repo_root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "jxspace-framework").exists():
            return parent
    return None


_REPO_ROOT = _find_repo_root()
PROJECT_DIR = Path(
    os.getenv("JXSPACE_PROJECT_DIR")
    or (str(_REPO_ROOT) if _REPO_ROOT else "/app/project")
)
DATA_DIR = Path(
    os.getenv("JXSPACE_DATA_DIR")
    or (str(_REPO_ROOT / "jxspace-framework") if _REPO_ROOT else "/app/data")
)
PRODUCT_DATA_DIR = Path(
    os.getenv("PRODUCT_DATA_DIR")
    or str(Path(__file__).resolve().parents[1] / "data")
)
PRODUCT_STORAGE_DIR = jxspace_storage.path(
    "product",
    ".",
    local_root=PRODUCT_DATA_DIR,
)
SETTINGS_FILE = jxspace_storage.path(
    "framework",
    "settings.json",
    local_root=DATA_DIR,
)
