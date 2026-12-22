"""模块级元数据和健康检查。

项目原有的业务 API 在 /api/kfw 下；这两个根路径供 JXSpace 模块注册表使用。
"""
from __future__ import annotations

from fastapi import APIRouter

from . import paths

MODULE_ID = "kfw"
MODULE_VERSION = "1.0.0"

router = APIRouter()


@router.get("/health", summary="模块健康检查")
def health() -> dict:
    return {
        "status": "ok",
        "module": MODULE_ID,
        "version": MODULE_VERSION,
        "ready": paths.CORE_ENTRY.is_file(),
    }


@router.get("/meta", summary="模块元数据")
def meta() -> dict:
    return {
        "id": MODULE_ID,
        "name": "开发部日常问题记录",
        "department": "开发部",
        "version": MODULE_VERSION,
        "api_version": "v1",
        "health": "/health",
        "menu": [
            {"path": "/development", "label": "任务面板", "icon": "🧾"},
            {"path": "/development/config", "label": "配置中心", "icon": "⚙️"},
            {"path": "/development/schedules", "label": "调度设置", "icon": "⏰"},
            {"path": "/development/logs", "label": "运行日志", "icon": "📜"},
        ],
        "capabilities": ["tasks.run", "schedules.manage", "logs.read", "config.manage"],
    }
