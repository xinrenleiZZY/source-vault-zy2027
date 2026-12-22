"""独立周期同步调度器。

每个接口有独立的 next_run_at。调度器每 30 秒领取已到期项目并并发执行，
同一接口不会重叠，写入相同业务资源的接口通过 PostgreSQL advisory lock 串行。
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timedelta

from sqlalchemy import select, update

from app.database import async_session_factory
from app.models.sync_log import SyncLog
from app.models.sync_runtime import DataRefreshState, SyncAutomationState, SyncSchedule
from app.tasks import sync_sequence
from app.services.sync_locks import sync_resource_guard, with_products_resource
from app.services.sync_refresh import record_change_event

logger = logging.getLogger(__name__)

_active: set[str] = set()
_tasks: set[asyncio.Task] = set()
_active_lock = asyncio.Lock()

TIMEOUT_SECONDS = {
    "ad_campaign": 1800,
    "purchase_sources": 900,
}
RESOURCE_KEYS = {
    "product": ("products.base", "product.snapshot"),
    "product_tags": ("product.snapshot", "products.tags"),
    "inventory": ("inventory.snapshots", "products.inventory"),
    "purchase_orders": (
        "inventory.snapshots", "products.purchase_orders_pending",
        "products.purchase_on_order",
    ),
    "box_quantity": ("products.base",),
    "purchase_sources": ("inventory.snapshots", "products.purchase_on_order"),
    "ad_campaign": ("products.acos",),
    "acos": ("products.acos",),
}


async def ensure_sync_schedules() -> None:
    now = datetime.now()
    async with async_session_factory() as session:
        existing = {
            row.sync_key: row
            for row in (await session.execute(select(SyncSchedule))).scalars().all()
        }
        changed = False
        for index, step in enumerate(sync_sequence.daily_sync_steps()):
            row = existing.get(step.key)
            if row is None:
                row = SyncSchedule(
                    sync_key=step.key,
                    interval_minutes=step.interval_minutes or 60,
                    enabled=bool(step.auto_enabled and step.interval_minutes),
                    timeout_seconds=TIMEOUT_SECONDS.get(step.key, 900),
                    next_run_at=(now + timedelta(seconds=index * 3))
                    if step.auto_enabled else None,
                )
                session.add(row)
                changed = True
                continue
            # 只补状态，不覆盖用户已经修改的周期和开关。
            if row.next_run_at is None and row.enabled and step.interval_minutes:
                row.next_run_at = now + timedelta(seconds=index * 3)
                changed = True
        if changed:
            await session.commit()


async def ensure_sync_automation() -> SyncAutomationState:
    async with async_session_factory() as session:
        row = await session.get(SyncAutomationState, 1)
        if row is None:
            row = SyncAutomationState(
                id=1, enabled=False, timed_window_enabled=True,
                window_start="08:00", window_end="21:00",
            )
            session.add(row)
            await session.commit()
        return row


def _parse_hhmm(value: str) -> time:
    try:
        hour, minute = (int(x) for x in value.strip().split(":"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
        return time(hour, minute)
    except (AttributeError, TypeError, ValueError):
        raise ValueError("时间必须使用 HH:MM 格式")


def _inside_window(now: datetime, start: time, end: time) -> bool:
    current = now.time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end


async def sync_automation_status() -> dict:
    row = await ensure_sync_automation()
    start = _parse_hhmm(row.window_start)
    end = _parse_hhmm(row.window_end)
    now = datetime.now()
    inside = _inside_window(now, start, end)
    effective = bool(row.enabled and (inside or not row.timed_window_enabled))
    if not row.enabled:
        reason = "总开关已停止"
    elif row.timed_window_enabled and not inside:
        reason = f"当前不在运行窗口 {row.window_start}-{row.window_end}"
    else:
        reason = "自动循环运行中"
    return {
        "enabled": bool(row.enabled),
        "timed_window_enabled": bool(row.timed_window_enabled),
        "window_start": row.window_start,
        "window_end": row.window_end,
        "effective_active": effective,
        "inside_window": inside,
        "reason": reason,
        "server_time": now.isoformat(timespec="seconds"),
    }


async def reset_schedule_leases() -> int:
    """单 scheduler 部署启动时清理进程异常退出留下的运行租约。"""
    async with async_session_factory() as session:
        result = await session.execute(
            update(SyncSchedule)
            .where(SyncSchedule.running_until.is_not(None))
            .values(running_until=None, last_status="interrupted")
        )
        await session.commit()
        return int(result.rowcount or 0)


def _resource_keys(step: sync_sequence.SyncStep) -> tuple[str, ...]:
    return with_products_resource(RESOURCE_KEYS.get(step.key, tuple(step.resources)))


async def _claim(schedule: SyncSchedule, now: datetime) -> bool:
    async with async_session_factory() as session:
        timeout = max(30, int(schedule.timeout_seconds or 900))
        result = await session.execute(
            update(SyncSchedule)
            .where(
                SyncSchedule.sync_key == schedule.sync_key,
                SyncSchedule.enabled.is_(True),
                SyncSchedule.next_run_at.is_not(None),
                SyncSchedule.next_run_at <= now,
                (SyncSchedule.running_until.is_(None))
                | (SyncSchedule.running_until < now),
            )
            .values(
                last_started_at=now,
                last_status="running",
                last_error=None,
                running_until=now + timedelta(seconds=timeout),
                next_run_at=now + timedelta(minutes=max(1, schedule.interval_minutes or 10)),
            )
        )
        await session.commit()
        return bool(result.rowcount)


async def _defer(sync_key: str, seconds: int = 30, *, status: str = "waiting",
                 error: str | None = None) -> None:
    async with async_session_factory() as session:
        await session.execute(
            update(SyncSchedule)
            .where(SyncSchedule.sync_key == sync_key)
            .values(
                running_until=None,
                next_run_at=datetime.now() + timedelta(seconds=max(1, seconds)),
                last_status=status,
                last_error=error,
            )
        )
        await session.commit()


async def _prerequisites_ready(step: sync_sequence.SyncStep) -> tuple[bool, str | None]:
    from app.services.sync_refresh import REFRESH_BLOCKING_SOURCES

    if step.key in REFRESH_BLOCKING_SOURCES:
        async with async_session_factory() as session:
            refresh = await session.get(DataRefreshState, 1)
            if (refresh is not None and refresh.running_until is not None
                    and refresh.running_until > datetime.now()):
                return False, "等待增量数据刷新完成"
    if not step.depends_on:
        return True, None
    async with async_session_factory() as session:
        rows = (await session.execute(
            select(SyncSchedule.sync_key, SyncSchedule.last_success_at)
            .where(SyncSchedule.sync_key.in_(step.depends_on))
        )).all()
        states = {key: last for key, last in rows}
    missing = [key for key in step.depends_on if not states.get(key)]
    return (not missing), ("等待前置任务首次成功: " + ", ".join(missing) if missing else None)


async def _cooldown_for_step(step: sync_sequence.SyncStep) -> dict | None:
    from app.services.station_risk import active_cooldown_for_routes

    return await active_cooldown_for_routes(step.station_routes)


async def _pause_schedule_for_cooldown(
    sync_key: str,
    cooling: dict,
) -> None:
    """保留账号级冷却截止时间，避免随后按普通失败退避提前重试。"""
    async with async_session_factory() as session:
        row = await session.get(SyncSchedule, sync_key)
        if row is not None:
            row.running_until = None
            row.next_run_at = cooling["cooldown_until"] + timedelta(seconds=5)
            row.last_status = "cooling"
            row.last_error = cooling.get("message") or "领星账号 429 风控冷却中"
            session.add(row)
            await session.commit()


async def _latest_step_status(sync_key: str, since: datetime) -> tuple[str | None, str | None]:
    async with async_session_factory() as session:
        row = (await session.execute(
            select(SyncLog)
            .where(SyncLog.sync_type == sync_key, SyncLog.level == "task",
                   SyncLog.started_at >= since)
            .order_by(SyncLog.id.desc())
            .limit(1)
        )).scalar_one_or_none()
    return ((row.status, row.error_message) if row else (None, "任务未写同步日志"))


async def run_step_once(step: sync_sequence.SyncStep, *, timeout_seconds: int | None = None) -> dict:
    """手动触发单个接口，复用独立调度的资源锁与变更事件。"""
    started = datetime.now()
    timeout = max(30, int(timeout_seconds or TIMEOUT_SECONDS.get(step.key, 900)))
    cooling = await _cooldown_for_step(step)
    if cooling:
        await _pause_schedule_for_cooldown(step.key, cooling)
        return {
            "ok": False,
            "status": "cooling",
            "error": cooling.get("message") or "领星账号 429 风控冷却中",
            "cooldown_until": cooling.get("cooldown_until"),
        }
    async with sync_resource_guard(_resource_keys(step), wait_seconds=60) as acquired:
        if not acquired:
            return {"ok": False, "status": "blocked", "error": "共享资源被其他同步任务占用"}
        try:
            await asyncio.wait_for(step.runner(), timeout=timeout)
        except asyncio.TimeoutError:
            return {"ok": False, "status": "failed", "error": f"执行超过 {timeout} 秒"}
        cooling = await _cooldown_for_step(step)
        if cooling:
            await _pause_schedule_for_cooldown(step.key, cooling)
            return {
                "ok": False,
                "status": "cooling",
                "error": cooling.get("message") or "领星账号 429 风控冷却中",
                "cooldown_until": cooling.get("cooldown_until"),
            }
        status, error = await _latest_step_status(step.key, started - timedelta(seconds=2))
        finished = datetime.now()
        if status in ("success", "skipped", "partial"):
            await record_change_event(step.key, started, finished)
        async with async_session_factory() as session:
            row = await session.get(SyncSchedule, step.key)
            if row is not None:
                row.last_status = status or "failed"
                row.last_error = error
                if status in ("success", "skipped"):
                    row.last_success_at = finished
                    row.consecutive_failures = 0
                session.add(row)
                await session.commit()
        return {"ok": status in ("success", "skipped"), "status": status or "failed", "error": error}


async def _run_schedule(step: sync_sequence.SyncStep, schedule: SyncSchedule) -> None:
    key = step.key
    started = datetime.now()
    try:
        cooling = await _cooldown_for_step(step)
        if cooling:
            await _pause_schedule_for_cooldown(key, cooling)
            return
        ready, why = await _prerequisites_ready(step)
        if not ready:
            await _defer(key, 30, status="waiting", error=why)
            return
        async with sync_resource_guard(_resource_keys(step), wait_seconds=15) as acquired:
            if not acquired:
                await _defer(key, 15, status="waiting", error="共享资源正被其他同步任务占用")
                return
            timeout = max(30, int(schedule.timeout_seconds or 900))
            try:
                await asyncio.wait_for(step.runner(), timeout=timeout)
            except asyncio.TimeoutError:
                await _defer(key, 60, status="failed", error=f"执行超过 {timeout} 秒")
                return
            cooling = await _cooldown_for_step(step)
            if cooling:
                await _pause_schedule_for_cooldown(key, cooling)
                logger.warning(
                    "独立同步暂停: %s 所属账号 %s 进入 429 冷却",
                    key, cooling["profile_key"],
                )
                return
            status, error = await _latest_step_status(key, started - timedelta(seconds=2))
            finished = datetime.now()
            if status in ("success", "skipped", "partial"):
                await record_change_event(key, started, finished)
            failures = int(schedule.consecutive_failures or 0)
            ok = status in ("success", "skipped")
            next_at = started + timedelta(minutes=max(1, schedule.interval_minutes or 10))
            if next_at <= finished:
                next_at = finished + timedelta(seconds=15)
            if not ok:
                failures += 1
                retry = min(max(1, schedule.interval_minutes or 10) * 60,
                            60 * (2 ** min(failures - 1, 4)))
                next_at = finished + timedelta(seconds=retry)
            else:
                failures = 0
            async with async_session_factory() as session:
                row = await session.get(SyncSchedule, key)
                if row is not None:
                    row.running_until = None
                    row.next_run_at = next_at
                    row.last_status = status or "failed"
                    row.last_error = error
                    row.consecutive_failures = failures
                    if ok:
                        row.last_success_at = finished
                    session.add(row)
                    await session.commit()
            logger.info("独立同步完成: %s status=%s next=%s", key, status, next_at)
    except Exception as e:  # noqa: BLE001
        cooling = await _cooldown_for_step(step)
        if cooling:
            await _pause_schedule_for_cooldown(key, cooling)
            logger.warning(
                "独立同步异常后保持风控冷却: %s profile=%s",
                key, cooling["profile_key"],
            )
            return
        logger.exception("独立同步异常: %s", key)
        await _defer(key, 60, status="failed", error=f"{type(e).__name__}: {e}"[:2000])
    finally:
        async with _active_lock:
            _active.discard(key)


async def run_sync_dispatch_tick() -> int:
    """调度器每 30 秒调用一次；领取到期任务后立即返回。"""
    if sync_sequence.full_sync_in_progress():
        return 0
    await ensure_sync_schedules()
    state = await sync_automation_status()
    if not state["effective_active"]:
        return 0
    now = datetime.now()
    async with async_session_factory() as session:
        schedules = (await session.execute(
            select(SyncSchedule)
            .where(
                SyncSchedule.enabled.is_(True),
                SyncSchedule.next_run_at.is_not(None),
                SyncSchedule.next_run_at <= now,
                (SyncSchedule.running_until.is_(None))
                | (SyncSchedule.running_until < now),
            )
            .order_by(SyncSchedule.next_run_at)
        )).scalars().all()

    launched = 0
    steps = {s.key: s for s in sync_sequence.daily_sync_steps()}
    for schedule in schedules:
        step = steps.get(schedule.sync_key)
        if step is None:
            continue
        async with _active_lock:
            if step.key in _active:
                continue
            _active.add(step.key)
        if not await _claim(schedule, now):
            async with _active_lock:
                _active.discard(step.key)
            continue
        task = asyncio.create_task(_run_schedule(step, schedule))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
        launched += 1
    return launched
