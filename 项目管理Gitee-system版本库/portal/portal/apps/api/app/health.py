"""Readiness checks shared by /api/health and /healthz."""
from __future__ import annotations

import asyncio
from typing import Any

from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.database import engine
from app.iam.crypto import jwks
from app.iam.settings import get_settings


async def _check_database() -> dict[str, Any]:
    try:
        async with asyncio.timeout(3):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "error": type(exc).__name__}


async def _check_redis() -> dict[str, Any]:
    client = None
    try:
        from redis.asyncio import from_url

        client = from_url(get_settings().redis_url, decode_responses=True)
        async with asyncio.timeout(3):
            pong = await client.ping()
        if not pong:
            raise RuntimeError("redis ping returned false")
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "error": type(exc).__name__}
    finally:
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass


def _check_jwks() -> dict[str, Any]:
    try:
        keys = jwks().get("keys", [])
        if not keys:
            raise RuntimeError("jwks contains no keys")
        return {"status": "ok", "keys": len(keys)}
    except Exception as exc:
        return {"status": "error", "error": type(exc).__name__}


async def readiness_response() -> JSONResponse:
    checks = {
        "database": await _check_database(),
        "redis": await _check_redis(),
        "jwks": _check_jwks(),
    }
    ready = all(item.get("status") == "ok" for item in checks.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ok" if ready else "degraded",
            "service": "portal-api",
            "checks": checks,
        },
    )
