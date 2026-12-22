"""领星服务站账号级 429 风控冷却。

风控粒度是服务站档案（动态 P1-Pn），不是单个同步接口。任一接口命中 HTTP 429 后：
  1. 同账号后续请求立即在进程内停止；
  2. 冷却状态写入数据库，跨进程、跨重启保留；
  3. 仅当同一路由档案池内所有端点都冷却时，才推迟自动同步任务；
  4. 默认静默 2 小时；Retry-After 更长时服从上游要求；
  5. 到期后任务按各接口原周期自然恢复，无需人工启动。
"""

from __future__ import annotations

import asyncio
import logging
import math
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Iterable

import asyncpg
from sqlalchemy import select

from app.config import settings
from app.database import async_session_factory
from app.models.sync_runtime import StationRiskCooldown, SyncSchedule
from app.services.station_registry import (
    ROUTE_AD_CAMPAIGN,
    ROUTE_BOX_QUANTITY,
    ROUTE_DAILY_SALES,
    ROUTE_INVENTORY,
    ROUTE_PENDING_STOCK,
    ROUTE_PRODUCT,
    ROUTE_PRODUCT_TAGS,
    ROUTE_PROFIT_REPORT,
    ROUTE_PURCHASE_BOARD,
    ROUTE_PURCHASE_ORDER_ITEMS,
    ROUTE_PURCHASE_ORDERS,
    ROUTE_PURCHASE_PLAN,
    ROUTE_SALES,
    ROUTE_SALES_STATISTICS,
    STATION_ROUTES,
    configured_profile_keys,
    get_station_profile,
    route_profile_keys,
)

logger = logging.getLogger(__name__)

PROFILE_KEYS = configured_profile_keys()

# 一个路由可能由多个组合同步任务使用，例如 P5 的采购单看板属于
# purchase_sources，P4 的库存明细兜底属于 purchase_orders。
ROUTE_SYNC_KEYS: dict[str, tuple[str, ...]] = {
    ROUTE_PRODUCT: ("product",),
    ROUTE_PRODUCT_TAGS: ("product_tags",),
    ROUTE_SALES: ("sales",),
    ROUTE_INVENTORY: ("inventory",),
    ROUTE_PURCHASE_ORDERS: ("purchase_orders",),
    ROUTE_PENDING_STOCK: ("purchase_orders",),
    ROUTE_BOX_QUANTITY: ("box_quantity",),
    ROUTE_SALES_STATISTICS: ("sales_statistics",),
    ROUTE_PROFIT_REPORT: ("profit_report",),
    ROUTE_DAILY_SALES: ("daily_sales",),
    ROUTE_PURCHASE_PLAN: ("purchase_sources",),
    ROUTE_PURCHASE_BOARD: ("purchase_sources",),
    ROUTE_PURCHASE_ORDER_ITEMS: ("purchase_order_items",),
    ROUTE_AD_CAMPAIGN: ("ad_campaign",),
}


def parse_retry_after_seconds(value: str | None, *,
                              now: datetime | None = None) -> int | None:
    """解析 Retry-After 的秒数或 HTTP-date；非法值返回 None。"""
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        seconds = int(float(raw))
        return max(0, seconds)
    except ValueError:
        pass

    try:
        target = parsedate_to_datetime(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if target is None:
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return max(0, math.ceil((target - current).total_seconds()))


def effective_cooldown_seconds(retry_after_seconds: int | None = None) -> int:
    """默认静默 2 小时；若上游 Retry-After 更长，则采用更长的时间。"""
    default = max(60, int(settings.LX_STATION_RISK_COOLDOWN_SECONDS))
    return max(default, int(retry_after_seconds or 0))


def sync_keys_for_profile(profile_key: str) -> tuple[str, ...]:
    """返回当前路由配置下，受该服务站账号影响的所有同步任务键。"""
    profile = str(profile_key or "").strip().upper()
    keys: list[str] = []
    for route in STATION_ROUTES:
        if profile not in route_profile_keys(route.key):
            continue
        keys.extend(ROUTE_SYNC_KEYS.get(route.key, ()))
    return tuple(dict.fromkeys(keys))


def _exclusive_sync_keys_for_profile(profile_key: str) -> tuple[str, ...]:
    """只暂停没有等价端点可接管的路由；池内单端点冷却不应阻塞整个路由。"""
    profile = str(profile_key or "").strip().upper()
    keys: list[str] = []
    for route in STATION_ROUTES:
        if route_profile_keys(route.key) == (profile,):
            keys.extend(ROUTE_SYNC_KEYS.get(route.key, ()))
    return tuple(dict.fromkeys(keys))


def profile_keys_for_routes(routes: Iterable[str]) -> tuple[str, ...]:
    keys: list[str] = []
    for route in routes:
        try:
            keys.extend(route_profile_keys(route))
        except (KeyError, ValueError):
            continue
    return tuple(dict.fromkeys(keys))


def _cooldown_message(profile_key: str, until: datetime, seconds: int,
                      retry_after_seconds: int | None) -> str:
    suffix = (
        f"；Retry-After={retry_after_seconds}s"
        if retry_after_seconds is not None else ""
    )
    return (
        f"领星账号 {profile_key} 命中 HTTP 429 风控，已静默 {seconds}s，"
        f"预计 {until:%Y-%m-%d %H:%M:%S} 自动恢复{suffix}"
    )


def _row_payload(profile_key: str, *, route: str | None,
                 endpoint: str | None, retry_after_seconds: int | None,
                 http_status: int, message: str | None) -> dict:
    now = datetime.now()
    seconds = effective_cooldown_seconds(retry_after_seconds)
    until = now + timedelta(seconds=seconds)
    return {
        "profile_key": str(profile_key).upper(),
        "status": "cooling",
        "triggered_at": now,
        "cooldown_until": until,
        "retry_after_seconds": retry_after_seconds,
        "http_status": http_status,
        "route": route,
        "endpoint": (endpoint or "")[:4000] or None,
        "message": (message or _cooldown_message(
            str(profile_key).upper(), until, seconds, retry_after_seconds
        ))[:4000],
        "seconds": seconds,
    }


async def activate_station_cooldown(
    profile_key: str,
    *,
    route: str | None,
    endpoint: str | None,
    retry_after_seconds: int | None,
    http_status: int = 429,
    message: str | None = None,
) -> dict:
    """持久化账号冷却，并推迟该账号关联的全部自动同步任务。"""
    payload = _row_payload(
        profile_key,
        route=route,
        endpoint=endpoint,
        retry_after_seconds=retry_after_seconds,
        http_status=http_status,
        message=message,
    )
    profile = payload["profile_key"]
    now = payload["triggered_at"]
    until = payload["cooldown_until"]
    async with async_session_factory() as session:
        row = await session.get(StationRiskCooldown, profile)
        if row is None:
            row = StationRiskCooldown(
                profile_key=profile,
                trigger_count=1,
            )
            session.add(row)
        else:
            was_active = bool(
                row.cooldown_until is not None and row.cooldown_until > now
            )
            row.trigger_count = int(row.trigger_count or 0) + 1 if was_active else 1
        row.status = payload["status"]
        row.triggered_at = now
        row.cooldown_until = until
        row.retry_after_seconds = payload["retry_after_seconds"]
        row.http_status = http_status
        row.route = route
        row.endpoint = payload["endpoint"]
        row.message = payload["message"]

        keys = _exclusive_sync_keys_for_profile(profile)
        affected_keys = sync_keys_for_profile(profile)
        schedules = (await session.execute(
            select(SyncSchedule).where(SyncSchedule.sync_key.in_(keys))
        )).scalars().all()
        for index, schedule in enumerate(sorted(schedules, key=lambda item: item.sync_key)):
            schedule.running_until = None
            schedule.next_run_at = until + timedelta(seconds=5 + index * 3)
            schedule.last_status = "cooling"
            schedule.last_error = payload["message"]
        await session.commit()

    logger.warning(
        "领星账号风控冷却已启用: profile=%s route=%s until=%s retry_after=%s",
        profile, route, until, retry_after_seconds,
    )
    return {
        **{key: value for key, value in payload.items() if key != "seconds"},
        "affected_sync_keys": list(affected_keys),
    }


async def _persist_rate_limit_direct(
    profile_key: str,
    *,
    route: str | None,
    endpoint: str | None,
    retry_after_seconds: int | None,
    http_status: int,
    message: str | None,
) -> None:
    """供同步 HTTP 线程使用：独立 asyncpg 连接，避免跨事件循环复用连接池。"""
    payload = _row_payload(
        profile_key,
        route=route,
        endpoint=endpoint,
        retry_after_seconds=retry_after_seconds,
        http_status=http_status,
        message=message,
    )
    profile = payload["profile_key"]
    until = payload["cooldown_until"]
    keys = list(_exclusive_sync_keys_for_profile(profile))
    dsn = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(dsn)
    try:
        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO station_risk_cooldowns
                    (profile_key, status, triggered_at, cooldown_until,
                     retry_after_seconds, http_status, route, endpoint, message,
                     trigger_count, updated_at)
                VALUES ($1, 'cooling', $2, $3, $4, $5, $6, $7, $8, 1, $2)
                ON CONFLICT (profile_key) DO UPDATE SET
                    status = 'cooling',
                    triggered_at = EXCLUDED.triggered_at,
                    cooldown_until = EXCLUDED.cooldown_until,
                    retry_after_seconds = EXCLUDED.retry_after_seconds,
                    http_status = EXCLUDED.http_status,
                    route = EXCLUDED.route,
                    endpoint = EXCLUDED.endpoint,
                    message = EXCLUDED.message,
                    trigger_count = CASE
                        WHEN station_risk_cooldowns.cooldown_until > EXCLUDED.triggered_at
                        THEN station_risk_cooldowns.trigger_count + 1
                        ELSE 1
                    END,
                    updated_at = EXCLUDED.triggered_at
                """,
                profile, payload["triggered_at"], until,
                retry_after_seconds, http_status, route, payload["endpoint"],
                payload["message"],
            )
            if keys:
                await conn.execute(
                    """
                    UPDATE sync_schedules
                    SET running_until = NULL,
                        next_run_at = $2 + make_interval(secs => 5 + config.ordinality * 3),
                        last_status = 'cooling',
                        last_error = $3
                    FROM unnest($1::text[]) WITH ORDINALITY AS config(sync_key, ordinality)
                    WHERE sync_schedules.sync_key = config.sync_key
                    """,
                    keys, until, payload["message"],
                )
    finally:
        await conn.close()
    logger.warning(
        "领星账号风控冷却已启用: profile=%s route=%s until=%s retry_after=%s",
        profile, route, until, retry_after_seconds,
    )


def persist_rate_limit_sync(
    profile_key: str,
    *,
    route: str | None,
    endpoint: str | None,
    retry_after_seconds: int | None,
    http_status: int = 429,
    message: str | None = None,
) -> dict:
    """从同步 HTTP 线程立即落库；返回本地冷却信息。"""
    info = _row_payload(
        profile_key,
        route=route,
        endpoint=endpoint,
        retry_after_seconds=retry_after_seconds,
        http_status=http_status,
        message=message,
    )
    kwargs = {
        "profile_key": profile_key,
        "route": route,
        "endpoint": endpoint,
        "retry_after_seconds": retry_after_seconds,
        "http_status": http_status,
        "message": message,
    }
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        try:
            asyncio.run(_persist_rate_limit_direct(**kwargs))
        except Exception:
            logger.exception("429 风控状态落库失败，进程内冷却仍然生效: %s", profile_key)
    else:
        # 若调用方本身就在事件循环线程内，不能嵌套 asyncio.run；让主循环尽快处理。
        task = asyncio.create_task(activate_station_cooldown(**kwargs))

        def _log_failure(done) -> None:
            try:
                done.result()
            except Exception:
                logger.exception("429 风控状态落库失败，进程内冷却仍然生效: %s", profile_key)

        task.add_done_callback(_log_failure)
    return info


async def active_station_cooldowns(profile_keys: Iterable[str] | None = None) -> dict[str, dict]:
    now = datetime.now()
    keys = tuple(dict.fromkeys(
        str(key).upper() for key in (profile_keys or PROFILE_KEYS) if key
    ))
    async with async_session_factory() as session:
        rows = (await session.execute(
            select(StationRiskCooldown).where(
                StationRiskCooldown.profile_key.in_(keys),
                StationRiskCooldown.status == "cooling",
                StationRiskCooldown.cooldown_until > now,
            )
        )).scalars().all()
    return {row.profile_key: _serialize_row(row, now) for row in rows}


async def _read_active_cooldown_direct(profile_key: str) -> dict | None:
    """给同步 HTTP 线程读取其他进程写入的冷却状态。"""
    dsn = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(dsn)
    try:
        row = await conn.fetchrow(
            """
            SELECT profile_key, cooldown_until, message
            FROM station_risk_cooldowns
            WHERE profile_key = $1
              AND status = 'cooling'
              AND cooldown_until > now()
            """,
            str(profile_key).upper(),
        )
    finally:
        await conn.close()
    return dict(row) if row else None


def read_active_cooldown_sync(profile_key: str) -> dict | None:
    """同步网络线程使用独立 asyncpg 连接，避免共享事件循环连接池。"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        try:
            return asyncio.run(_read_active_cooldown_direct(profile_key))
        except Exception:
            logger.debug("读取跨进程 429 冷却状态失败: %s", profile_key, exc_info=True)
            return None
    # 当前线程本身在事件循环里时不能嵌套 asyncio.run；调用方还有进程内冷却兜底。
    return None


async def active_cooldown_for_routes(routes: Iterable[str]) -> dict | None:
    profiles = profile_keys_for_routes(routes)
    active = await active_station_cooldowns(profiles)
    if not profiles or not all(profile in active for profile in profiles):
        return None
    return active[profiles[0]]


def _serialize_row(row: StationRiskCooldown, now: datetime) -> dict:
    remaining = 0
    if row.cooldown_until and row.cooldown_until > now:
        remaining = max(0, math.ceil((row.cooldown_until - now).total_seconds()))
    return {
        "profile_key": row.profile_key,
        "status": "cooling" if remaining > 0 else "ready",
        "triggered_at": row.triggered_at,
        "cooldown_until": row.cooldown_until,
        "seconds_remaining": remaining,
        "retry_after_seconds": row.retry_after_seconds,
        "http_status": row.http_status,
        "route": row.route,
        "endpoint": row.endpoint,
        "message": row.message,
        "trigger_count": row.trigger_count,
        "affected_sync_keys": list(sync_keys_for_profile(row.profile_key)),
    }


async def list_station_risk_controls() -> list[dict]:
    now = datetime.now()
    async with async_session_factory() as session:
        rows = (await session.execute(select(StationRiskCooldown))).scalars().all()
    by_profile = {row.profile_key: row for row in rows}
    result: list[dict] = []
    for profile_key in PROFILE_KEYS:
        profile = get_station_profile(profile_key)
        row = by_profile.get(profile_key)
        if row is not None:
            item = _serialize_row(row, now)
        else:
            item = {
                "profile_key": profile_key,
                "status": "ready",
                "triggered_at": None,
                "cooldown_until": None,
                "seconds_remaining": 0,
                "retry_after_seconds": None,
                "http_status": None,
                "route": None,
                "endpoint": None,
                "message": None,
                "trigger_count": 0,
                "affected_sync_keys": list(sync_keys_for_profile(profile_key)),
            }
        item.update({
            "account": profile.account or None,
            "configured": profile.configured,
        })
        result.append(item)
    return result


async def clear_station_cooldown(profile_key: str) -> dict:
    """人工提前解除冷却，并让该账号任务在下一轮调度立即恢复。"""
    profile = str(profile_key).upper()
    if profile not in configured_profile_keys():
        raise ValueError(f"未知领星账号档案: {profile_key}")
    now = datetime.now()
    keys = sync_keys_for_profile(profile)
    async with async_session_factory() as session:
        row = await session.get(StationRiskCooldown, profile)
        if row is not None:
            row.status = "ready"
            row.cooldown_until = now
            row.message = f"{profile} 风控冷却已人工解除"
        schedules = (await session.execute(
            select(SyncSchedule).where(SyncSchedule.sync_key.in_(keys))
        )).scalars().all()
        for schedule in schedules:
            if schedule.last_status == "cooling":
                schedule.next_run_at = now + timedelta(seconds=5)
                schedule.last_status = "waiting"
                schedule.last_error = None
        await session.commit()
    return {"profile_key": profile, "status": "ready", "resumed_at": now}
