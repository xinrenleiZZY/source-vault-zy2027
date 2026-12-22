"""采购群监控独立服务入口。"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import read_monitor_settings, router
from .config import (
    API_VERSION,
    APP_NAME,
    APP_VERSION,
    HEARTBEAT_FILE,
    MODULE_ID,
    MONITOR_LOG,
    PRODUCTS_FILE,
    PROJECT_DIR,
    SETTINGS_FILE,
    STOP_FILE,
)

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/health")
def health():
    return {
        "status": "ok" if PROJECT_DIR.exists() else "degraded",
        "module": MODULE_ID,
        "version": APP_VERSION,
        "project_dir": str(PROJECT_DIR),
        "settings_exists": SETTINGS_FILE.exists(),
        "monitor_log_exists": MONITOR_LOG.exists(),
        "products_file_exists": PRODUCTS_FILE.exists(),
        "worker": {
            "heartbeat": HEARTBEAT_FILE.exists(),
            "stopped": STOP_FILE.exists(),
        },
    }


@app.get("/meta")
def meta():
    return {
        "id": MODULE_ID,
        "name": "采购群监控",
        "department": "采购部",
        "version": APP_VERSION,
        "api_version": API_VERSION,
        "health": "/health",
        "menu": [
            {"path": "/monitor", "label": "群监控面板", "icon": "📡"},
            {"path": "/procurement/products", "label": "产品列表", "icon": "📦"},
            {"path": "/procurement/config", "label": "采购部配置", "icon": "⚙️"},
        ],
        "capabilities": [
            "monitor.status",
            "monitor.logs",
            "monitor.products",
            "monitor.start_stop",
            "monitor.download",
            "monitor.resend",
        ],
    }


@app.get("/api/monitor/settings")
def monitor_settings():
    return read_monitor_settings()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
