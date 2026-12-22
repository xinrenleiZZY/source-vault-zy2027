"""数据同步日志 API 路由。

同步项清单来自 app/tasks/sync_sequence.py（单一事实来源）：
页面「立即同步」与每日定时任务调用同一函数；
「一键全量同步」让全部任务同时进入调度，按依赖和写入资源并行执行。
"""

import asyncio
from typing import List

from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.sync_log import SyncLog
from app.models.sync_runtime import (
    DataChangeEvent, DataRefreshState, SyncAutomationState, SyncSchedule,
)
from app.schemas.reference import SyncLogResponse
from app.tasks import sync_sequence

router = APIRouter()

# 一键全量同步的父记录类型（sync_logs.sync_type）
FULL_SYNC_TYPE = "daily_full"


@router.get("", response_model=List[SyncLogResponse])
async def list_sync_logs(
    sync_type: str | None = Query(None, description="同步类型 sales/inventory/product"),
    status: str | None = Query(None, description="状态 running/success/failed"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """获取同步日志列表（按开始时间倒序）"""
    query = select(SyncLog)
    if sync_type:
        query = query.where(SyncLog.sync_type == sync_type)
    if status:
        query = query.where(SyncLog.status == status)
    query = query.order_by(SyncLog.started_at.desc()).offset(skip).limit(limit)
    result = await session.execute(query)
    return result.scalars().all()


@router.get("/types")
async def list_sync_types(session: AsyncSession = Depends(get_session)):
    """同步项清单（页面按钮渲染用）：顺序 / 键 / 文案 / 定时时刻 / 口径说明"""
    from app.services.station_registry import (
        describe_station_routes,
        station_configuration_errors,
    )

    steps = sync_sequence.describe_steps()
    schedule_rows = (await session.execute(
        select(SyncSchedule).order_by(SyncSchedule.sync_key)
    )).scalars().all()
    from app.services.sync_scheduler import sync_automation_status
    from app.services.station_risk import list_station_risk_controls
    from app.config import settings

    return {
        "types": steps,
        "full_sync_keys": [s["key"] for s in steps if s["in_daily_full"]],
        "full_sync_type": FULL_SYNC_TYPE,
        "parallel": True,
        "station_routes": describe_station_routes(),
        "station_config_errors": station_configuration_errors(),
        "automation": await sync_automation_status(),
        "risk_cooldown_seconds": settings.LX_STATION_RISK_COOLDOWN_SECONDS,
        "risk_controls": await list_station_risk_controls(),
        "schedules": [
            {
                "sync_key": row.sync_key,
                "interval_minutes": row.interval_minutes,
                "enabled": row.enabled,
                "timeout_seconds": row.timeout_seconds,
                "next_run_at": row.next_run_at,
                "last_started_at": row.last_started_at,
                "last_success_at": row.last_success_at,
                "last_status": row.last_status,
                "last_error": row.last_error,
                "consecutive_failures": row.consecutive_failures,
            }
            for row in schedule_rows
        ],
    }


@router.get("/automation")
async def get_sync_automation():
    from app.services.sync_scheduler import sync_automation_status

    return await sync_automation_status()


@router.put("/automation")
async def update_sync_automation(
    payload: dict = Body(...),
    session: AsyncSession = Depends(get_session),
):
    """设置总开关和每日运行窗口。"""
    from app.services.sync_scheduler import ensure_sync_automation, sync_automation_status

    current = await ensure_sync_automation()
    enabled = payload.get("enabled", current.enabled)
    timed = payload.get("timed_window_enabled", current.timed_window_enabled)
    if not isinstance(enabled, bool) or not isinstance(timed, bool):
        raise HTTPException(status_code=400, detail="enabled/timed_window_enabled 必须是布尔值")
    start = str(payload.get("window_start", current.window_start)).strip()
    end = str(payload.get("window_end", current.window_end)).strip()
    for value in (start, end):
        try:
            hour, minute = (int(x) for x in value.split(":"))
            assert 0 <= hour <= 23 and 0 <= minute <= 59
        except (ValueError, AssertionError):
            raise HTTPException(status_code=400, detail=f"非法时间: {value}，应为 HH:MM")

    row = await session.get(SyncAutomationState, 1)
    if row is None:
        row = SyncAutomationState(id=1)
        session.add(row)
    row.enabled = enabled
    row.timed_window_enabled = timed
    row.window_start = start
    row.window_end = end
    await session.commit()
    return await sync_automation_status()


@router.post("/automation/start")
async def start_sync_automation(
    payload: dict = Body(default={}),
    session: AsyncSession = Depends(get_session),
):
    """一键启动全局同步循环；受每日运行窗口约束。"""
    from app.services.sync_scheduler import (
        ensure_sync_automation, sync_automation_status,
    )

    current = await ensure_sync_automation()
    row = await session.get(SyncAutomationState, 1)
    if row is None:
        row = SyncAutomationState(id=1)
        session.add(row)
    row.enabled = True
    if "timed_window_enabled" in payload:
        if not isinstance(payload["timed_window_enabled"], bool):
            raise HTTPException(status_code=400, detail="timed_window_enabled 必须是布尔值")
        row.timed_window_enabled = payload["timed_window_enabled"]
    row.window_start = str(payload.get("window_start", current.window_start)).strip()
    row.window_end = str(payload.get("window_end", current.window_end)).strip()
    for value in (row.window_start, row.window_end):
        try:
            hour, minute = (int(x) for x in value.split(":"))
            assert 0 <= hour <= 23 and 0 <= minute <= 59
        except (ValueError, AssertionError):
            raise HTTPException(status_code=400, detail=f"非法时间: {value}，应为 HH:MM")
    await session.execute(
        update(SyncSchedule)
        .where(SyncSchedule.enabled.is_(True), SyncSchedule.next_run_at.is_(None))
        .values(next_run_at=datetime.now() + timedelta(seconds=5))
    )
    await session.commit()
    return await sync_automation_status()


@router.post("/automation/stop")
async def stop_sync_automation(session: AsyncSession = Depends(get_session)):
    """一键停止后续自动调度；已经进入执行的单次任务允许正常完成。"""
    from app.services.sync_scheduler import ensure_sync_automation, sync_automation_status

    await ensure_sync_automation()
    row = await session.get(SyncAutomationState, 1)
    if row is None:
        row = SyncAutomationState(id=1)
        session.add(row)
    row.enabled = False
    await session.commit()
    return await sync_automation_status()


@router.post("/concurrency-check")
async def run_concurrency_check():
    """并发验证所有已配置服务站档案能否同时完成一次轻量领星请求。"""
    from app.services.station_concurrency import check_station_concurrency

    return await check_station_concurrency()


@router.post("/risk-controls/{profile_key}/resume")
async def resume_station_risk_control(profile_key: str):
    """人工提前解除指定服务站档案的 429 冷却。"""
    from app.services.station_risk import clear_station_cooldown

    try:
        return await clear_station_cooldown(profile_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/schedules/{sync_key}")
async def update_sync_schedule(
    sync_key: str,
    payload: dict = Body(...),
    session: AsyncSession = Depends(get_session),
):
    """修改单个接口循环周期/开关；无需重启 scheduler。"""
    step = sync_sequence.step_by_key(sync_key)
    if step is None:
        raise HTTPException(status_code=404, detail=f"未知同步类型: {sync_key}")
    if sync_key in ("base_analysis", "acos"):
        raise HTTPException(status_code=400, detail=f"{sync_key} 不使用独立周期调度")

    interval = payload.get("interval_minutes")
    enabled = payload.get("enabled")
    timeout = payload.get("timeout_seconds")
    if interval is not None:
        try:
            interval = int(interval)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="interval_minutes 必须是整数")
        if interval < 1 or interval > 1440:
            raise HTTPException(status_code=400, detail="interval_minutes 必须在 1–1440 之间")
    if enabled is not None and not isinstance(enabled, bool):
        raise HTTPException(status_code=400, detail="enabled 必须是布尔值")
    if timeout is not None:
        try:
            timeout = int(timeout)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="timeout_seconds 必须是整数")
        if timeout < 30 or timeout > 7200:
            raise HTTPException(status_code=400, detail="timeout_seconds 必须在 30–7200 之间")

    row = await session.get(SyncSchedule, sync_key)
    if row is None:
        row = SyncSchedule(
            sync_key=sync_key,
            interval_minutes=step.interval_minutes or 10,
            enabled=bool(step.auto_enabled),
            timeout_seconds=timeout or 900,
        )
        session.add(row)
    if interval is not None:
        row.interval_minutes = interval
    if enabled is not None:
        row.enabled = bool(enabled)
        if row.enabled and row.next_run_at is None:
            row.next_run_at = datetime.now() + timedelta(seconds=5)
    if timeout is not None:
        row.timeout_seconds = timeout
    await session.commit()
    return {
        "sync_key": row.sync_key,
        "interval_minutes": row.interval_minutes,
        "enabled": row.enabled,
        "timeout_seconds": row.timeout_seconds,
        "next_run_at": row.next_run_at,
    }


@router.get("/refresh-status")
async def get_refresh_status(session: AsyncSession = Depends(get_session)):
    """查看变更合并、增量刷新版本和待处理事件。"""
    from sqlalchemy import func

    state = await session.get(DataRefreshState, 1)
    pending = (await session.execute(
        select(func.count()).select_from(DataChangeEvent)
        .where(DataChangeEvent.processed_at.is_(None))
    )).scalar() or 0
    return {
        "revision": state.revision if state else 0,
        "last_refresh_at": state.last_refresh_at if state else None,
        "last_status": state.last_status if state else None,
        "last_error": state.last_error if state else None,
        "last_event_id": state.last_event_id if state else 0,
        "pending_events": pending,
    }


@router.post("/run")
async def trigger_sync(sync_type: str = Query(..., description="同步类型，见 SYNC_RUNNERS")):
    """手动触发一次数据同步（后台执行，结果写入同步日志）"""
    if sync_sequence.full_sync_in_progress():
        raise HTTPException(
            status_code=409,
            detail="一键全量同步正在执行，不能同时启动单项同步",
        )
    step = sync_sequence.step_by_key(sync_type)
    if step is None:
        keys = [s.key for s in sync_sequence.daily_sync_steps()]
        raise HTTPException(status_code=400, detail=f"未知同步类型: {sync_type}，可选 {keys}")

    from app.services.sync_scheduler import run_step_once

    asyncio.create_task(run_step_once(step))
    return {
        "message": f"{step.label} 已触发（与每日定时同一函数/参数），结果将写入同步日志",
        "sync_type": sync_type,
    }


async def _running_sync_types(session: AsyncSession) -> list[str]:
    """当前仍在 running 的同步类型（含一键全量同步自身）"""
    rows = await session.execute(
        select(SyncLog.sync_type).where(SyncLog.status == "running", SyncLog.level == "task")
    )
    return sorted({r[0] for r in rows.all()})


@router.post("/run-all")
async def trigger_all_sync(force: bool = Query(False, description="定时同步正在跑时强制执行")):
    """一键全量同步：全部任务进入并发调度，并按依赖和资源锁安全执行。"""
    from app.database import async_session_factory

    try:
        sync_sequence.reserve_full_sync()
    except sync_sequence.FullSyncAlreadyRunning as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    try:
        async with async_session_factory() as session:
            running = await _running_sync_types(session)
    except Exception:
        sync_sequence.release_full_sync()
        raise
    if running and not force:
        sync_sequence.release_full_sync()
        raise HTTPException(
            status_code=409,
            detail=(f"当前有同步任务正在执行（{'、'.join(running)}），"
                    "并发执行会抢占领星接口配额；如需强制执行请加 force=true"),
        )

    steps = sync_sequence.full_sync_steps()
    try:
        asyncio.create_task(sync_sequence.run_all_daily_sync(steps, reserved=True))
    except Exception:
        sync_sequence.release_full_sync()
        raise
    return {
        "message": f"一键全量同步已提交：{len(steps)} 个步骤进入并发调度（不含计算与日报推送）",
        "sync_type": FULL_SYNC_TYPE,
        "total": len(steps),
        "steps": [s.key for s in steps],
    }
