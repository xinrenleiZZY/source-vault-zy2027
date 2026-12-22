"""采购群监控服务配置。"""
from __future__ import annotations

import os
from pathlib import Path

import jxspace_storage

APP_NAME = "JXSpace 采购群监控模块"
APP_VERSION = "1.0.0"
MODULE_ID = "purchase-monitor"
API_VERSION = "v1"
ENV_APP_ID = os.getenv("FEISHU_APP_ID", "").strip()
ENV_APP_SECRET = os.getenv("FEISHU_APP_SECRET", "")

SERVICE_TOKEN = os.getenv("MONITOR_SERVICE_TOKEN", "")
DOWNLOAD_TIMEOUT = float(os.getenv("MONITOR_DOWNLOAD_TIMEOUT", "120"))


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
MONITOR_LOCAL_DATA_DIR = Path(
    os.getenv("MONITOR_DATA_DIR")
    or str(PROJECT_DIR)
)
MONITOR_DATA_DIR = jxspace_storage.path(
    "monitor",
    ".",
    local_root=MONITOR_LOCAL_DATA_DIR,
)

SETTINGS_FILE = jxspace_storage.path(
    "framework",
    "settings.json",
    local_root=DATA_DIR,
)
MONITOR_LOG = jxspace_storage.path(
    "monitor",
    "monitor_logs.jsonl",
    local_root=MONITOR_LOCAL_DATA_DIR,
)
PRODUCTS_FILE = jxspace_storage.path(
    "monitor",
    "cg_wiki_sheet.json",
    local_root=MONITOR_LOCAL_DATA_DIR,
)
DETAIL_LOG_DIR = jxspace_storage.path(
    "monitor",
    "log",
    local_root=MONITOR_LOCAL_DATA_DIR,
)
HEARTBEAT_FILE = jxspace_storage.path(
    "monitor",
    ".monitor_heartbeat",
    local_root=MONITOR_LOCAL_DATA_DIR,
)
STOP_FILE = jxspace_storage.path(
    "monitor",
    ".monitor_stop",
    local_root=MONITOR_LOCAL_DATA_DIR,
)

DEFAULT_BOT_APP_ID = "cli_aa63224f03381d0f"
DEFAULT_BOT_USER_ID = "ou_2b85c964e6689224c2c4973d758a8ab7"
DEFAULT_BOT_OPTIONS = [
    {
        "app_id": "cli_aa63224f03381d0f",
        "name": "定时任务触发(新)",
        "open_id": "ou_2b85c964e6689224c2c4973d758a8ab7",
    },
    {
        "app_id": "cli_aab7b0e63078dbe8",
        "name": "定时任务触发",
        "open_id": "ou_e74a526ec3d8eca74236a24b1b5ef396",
    },
]
DEFAULT_WIKI_NODE_TOKEN = "BV54workDiC1ivkoUCXcTj1Jnkd"
DEFAULT_HEADERS = ["*SKU", "品名", "产品类型", "单位加工费"]
DEFAULT_ALLOWED_CHAT_IDS = [
    "oc_c2c75e1c5cdfe176de72fcfb5a9f52b8",
    "oc_575b6f7b2c88e363a7840e63e0a2d034",
]
DEFAULT_CHAT_NAMES = {
    "oc_c2c75e1c5cdfe176de72fcfb5a9f52b8": "测试",
    "oc_575b6f7b2c88e363a7840e63e0a2d034": "亚马逊财务费用",
}
