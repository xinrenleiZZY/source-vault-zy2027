"""Redis-backed health probes for registered portal applications."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import secrets
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from app.database import AsyncSessionLocal, set_tenant_context
from app.iam.models import IAMTenant
from app.models.app import App


logger = logging.getLogger("portal-api.app-health")
_local_statuses: dict[str, dict] = {}


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def _redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://redis:6379/0")


async def _redis_client():
    try:
        from redis.asyncio import from_url

        return from_url(_redis_url(), decode_responses=True)
    except Exception:
        return None


def _status_key(tenant_id: int, app_id: int) -> str:
    return f"portal:app-health:{int(tenant_id)}:{int(app_id)}"


async def get_app_health_statuses(
    tenant_id: int, app_ids: list[int]
) -> dict[int, dict]:
    if not app_ids:
        return {}
    keys = [_status_key(tenant_id, app_id) for app_id in app_ids]
    values: list[str | None] = [None] * len(keys)
    redis = await _redis_client()
    if redis is not None:
        try:
            async with redis:
                values = list(await redis.mget(keys))
        except Exception:
            values = [None] * len(keys)
    result: dict[int, dict] = {}
    for app_id, key, raw in zip(app_ids, keys, values, strict=True):
        if raw is None:
            raw = json.dumps(_local_statuses.get(key, {})) if key in _local_statuses else None
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            result[int(app_id)] = payload
    return result


async def _store_status(tenant_id: int, app_id: int, status: dict) -> None:
    key = _status_key(tenant_id, app_id)
    _local_statuses[key] = status
    ttl = max(
        120,
        _env_int("APP_HEALTH_INTERVAL_SECONDS", 60, 15) * 5,
    )
    redis = await _redis_client()
    if redis is None:
        return
    try:
        async with redis:
            await redis.set(key, json.dumps(status, ensure_ascii=False), ex=ttl)
    except Exception:
        pass


def _internal_target(url: str) -> bool:
    host = ""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        if host == "localhost":
            return True
        address = ipaddress.ip_address(host)
        return address.is_private or address.is_loopback
    except ValueError:
        return bool(host) and host.endswith((".local", ".internal", ".lan"))


async def check_app_health(
    db,
    app: App,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    target = (app.health_check_url or app.url or "").strip()
    base = {
        "status": "unknown",
        "latency_ms": None,
        "http_status": None,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "failure_count": 0,
    }
    if not app.health_check_enabled:
        base.update(status="disabled", error="健康检查未启用")
        await _store_status(int(app.tenant_id), int(app.id), base)
        return base
    if not target or not _internal_target(target):
        base["error"] = "未配置可探测的内网健康地址"
        await _store_status(int(app.tenant_id), int(app.id), base)
        return base

    previous = (
        await get_app_health_statuses(int(app.tenant_id), [int(app.id)])
    ).get(int(app.id), {})
    timeout_seconds = _env_int("APP_HEALTH_TIMEOUT_SECONDS", 4, 1)
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=min(2, timeout_seconds)),
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": "Portal-App-Health/1.0"},
        ) as client:
            response = await client.get(target)
        latency_ms = int((time.monotonic() - started) * 1000)
        healthy = 200 <= response.status_code < 400
        slow_ms = _env_int("APP_HEALTH_SLOW_MS", 2000, 200)
        base.update(
            status=(
                "healthy"
                if healthy and latency_ms <= slow_ms
                else "degraded"
                if healthy
                else "degraded"
            ),
            latency_ms=latency_ms,
            http_status=response.status_code,
            error=None if healthy else f"HTTP {response.status_code}",
        )
        if not healthy:
            failures = int(previous.get("failure_count") or 0) + 1
            base["failure_count"] = failures
            if failures >= 3:
                base["status"] = "down"
        return base
    except Exception as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        failures = int(previous.get("failure_count") or 0) + 1
        base.update(
            status="down" if failures >= 3 else "degraded",
            latency_ms=latency_ms,
            error=(str(exc) or type(exc).__name__)[:300],
            failure_count=failures,
        )
        return base
    finally:
        await _store_status(int(app.tenant_id), int(app.id), base)


async def check_all_apps_once() -> int:
    checked = 0
    semaphore = asyncio.Semaphore(8)

    async def probe(db, app: App) -> None:
        nonlocal checked
        async with semaphore:
            await check_app_health(db, app)
            checked += 1

    async with AsyncSessionLocal() as db:
        tenants = (
            await db.execute(
                select(IAMTenant.id).where(IAMTenant.deleted_at.is_(None))
            )
        ).scalars().all()
        for tenant_id in tenants:
            await set_tenant_context(db, int(tenant_id))
            apps = (
                await db.execute(
                    select(App).where(
                        App.tenant_id == int(tenant_id),
                        App.enabled.is_(True),
                    )
                )
            ).scalars().all()
            await asyncio.gather(*(probe(db, app) for app in apps))
    return checked


async def _acquire_lock() -> tuple[object | None, str]:
    token = secrets.token_urlsafe(16)
    redis = await _redis_client()
    if redis is None:
        return None, token
    try:
        acquired = await redis.set(
            "portal:app-health:lock",
            token,
            nx=True,
            ex=max(
                30,
                _env_int("APP_HEALTH_INTERVAL_SECONDS", 60, 15) * 2,
            ),
        )
        if acquired:
            return redis, token
        await redis.aclose()
        return None, token
    except Exception:
        return None, token


async def app_health_monitor() -> None:
    if not _env_bool("APP_HEALTH_CHECK_ENABLED", True):
        logger.info("Application health monitor disabled")
        return
    interval = _env_int("APP_HEALTH_INTERVAL_SECONDS", 60, 15)
    await asyncio.sleep(min(8, interval))
    while True:
        redis, token = await _acquire_lock()
        if redis is not None or not os.getenv("REDIS_URL"):
            try:
                count = await check_all_apps_once()
                if count:
                    logger.info("Checked %d application health endpoints", count)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Application health monitor failed: %s", exc)
            finally:
                if redis is not None:
                    try:
                        script = (
                            "if redis.call('get', KEYS[1]) == ARGV[1] "
                            "then return redis.call('del', KEYS[1]) else return 0 end"
                        )
                        await redis.eval(script, 1, "portal:app-health:lock", token)
                        await redis.aclose()
                    except Exception:
                        pass
        await asyncio.sleep(interval)
