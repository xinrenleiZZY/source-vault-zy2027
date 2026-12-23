"""JXSpace 独立功能模块最小可运行模板。"""
from __future__ import annotations

import os
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import create_engine, text

MODULE_ID = "example-alert"
MODULE_NAME = "示例任务模块"
DEPARTMENT = "产品部"
VERSION = "1.0.0"
API_VERSION = "v1"

app = FastAPI(
    title=MODULE_NAME,
    version=VERSION,
    description="复制后用于接入 JXSpace 功能目录、统一代理和原生页面。",
)


def database_status() -> str:
    """有 DATABASE_URL 时执行轻量查询，否则明确返回 disabled。"""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        return "disabled"

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "up"
    except Exception:
        return "down"
    finally:
        engine.dispose()


def require_service_token(
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """仅在配置 MODULE_SERVICE_TOKEN 时校验 jxspace-api 服务令牌。"""
    expected = os.getenv("MODULE_SERVICE_TOKEN", "").strip()
    if expected and authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="模块服务认证失败")


@app.get("/health")
def health() -> dict:
    database = database_status()
    return {
        "status": "ok" if database in {"up", "disabled"} else "degraded",
        "module": MODULE_ID,
        "version": VERSION,
        "database": database,
        "scheduler": {
            "enabled": False,
            "alive": False,
        },
    }


@app.get("/meta")
def meta() -> dict:
    return {
        "id": MODULE_ID,
        "name": MODULE_NAME,
        "department": DEPARTMENT,
        "version": VERSION,
        "api_version": API_VERSION,
        "health": "/health",
        "menu": [
            {
                "path": "/example-alert",
                "label": "示例模块",
                "icon": "🧪",
            }
        ],
        "capabilities": ["example.read"],
    }


@app.get(
    "/api/example-alert/hello",
    dependencies=[Depends(require_service_token)],
)
def hello() -> dict:
    return {
        "message": "模板 API 已通过 jxspace-api 正常访问",
        "module": MODULE_ID,
    }
