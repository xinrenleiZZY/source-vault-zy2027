"""同步提交后的变更记录与增量基础数据刷新。"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Iterable

from sqlalchemy import delete, func, select, update

from app.database import async_session_factory
from app.models.product import Product
from app.models.sync_runtime import DataChangeEvent, DataRefreshState
from app.services.sync_locks import sync_resource_guard

logger = logging.getLogger(__name__)

REFRESH_DEBOUNCE_SECONDS = 60
PRODUCT_ROW_SOURCES = {
    "product", "product_tags", "box_quantity", "inventory",
    "purchase_orders", "purchase_sources", "profit_report",
}
REFRESH_BLOCKING_SOURCES = {
    "product", "product_tags", "box_quantity", "inventory",
    "purchase_orders", "purchase_sources", "profit_report",
}
FULL_FOUNDATION_SOURCES = {
    "sales", "daily_sales", "sales_statistics", "monthly_lingxing",
    "purchase_order_items",
}
NO_FOUNDATION_SOURCES = {"fx_rate", "logistics_arrival", "ad_campaign", "acos"}


async def _active_asins() -> list[str]:
    async with async_session_factory() as session:
        rows = await session.execute(
            select(Product.asin).where(Product.status == True)  # noqa: E712
        )
        return [str(v) for v in rows.scalars().all() if v]


async def _lesson_changed_asins(sync_key: str, since: datetime,
                               until: datetime) -> list[str]:
    if sync_key in NO_FOUNDATION_SOURCES:
        return []
    if sync_key in FULL_FOUNDATION_SOURCES:
        return await _active_asins()
    if sync_key not in PRODUCT_ROW_SOURCES:
        return []
    async with async_session_factory() as session:
        rows = await session.execute(
            select(Product.asin).where(
                Product.updated_at >= since,
                Product.updated_at <= until,
            )
        )
        return sorted({str(v) for v in rows.scalars().all() if v})


async def record_change_event(sync_key: str, started_at: datetime,
                              completed_at: datetime) -> int:
    """记录一次成功提交影响了哪些 ASIN；按任务批次合并，不按字段逐行记录。"""
    try:
        asins = await _lesson_changed_asins(sync_key, started_at, completed_at)
        if not asins:
            return 0
        payload = json.dumps(asins, ensure_ascii=False)
        async with async_session_factory() as session:
            session.add(DataChangeEvent(
                sync_key=sync_key,
                changed_asins_json=payload,
                changed_count=len(asins),
                occurred_at=completed_at,
            ))
            await session.commit()
        logger.info("同步变更事件已记录: %s, %d 个 ASIN", sync_key, len(asins))
        return len(asins)
    except Exception as e:  # noqa: BLE001
        logger.warning("记录同步变更事件失败（不影响同步结果）: %s", e)
        return 0


async def _state_row():
    async with async_session_factory() as session:
        row = await session.get(DataRefreshState, 1)
        if row is None:
            row = DataRefreshState(id=1, revision=0, last_event_id=0)
            session.add(row)
            await session.commit()
        return row


async def run_refresh_tick(*, debounce_seconds: int | None = None) -> dict | None:
    """每 30 秒调用；只有静置超过防抖窗口的事件才会被合并刷新。"""
    if debounce_seconds is None:
        from app.config import settings

        debounce_seconds = int(settings.SYNC_REFRESH_DEBOUNCE_SECONDS)
    await _state_row()
    cutoff = datetime.now() - timedelta(seconds=max(0, debounce_seconds))
    async with async_session_factory() as session:
        latest_pending = (await session.execute(
            select(func.max(DataChangeEvent.occurred_at))
            .where(DataChangeEvent.processed_at.is_(None))
        )).scalar()
        if latest_pending is None or latest_pending > cutoff:
            return None
        rows = (await session.execute(
            select(DataChangeEvent)
            .where(DataChangeEvent.processed_at.is_(None))
            .order_by(DataChangeEvent.id)
        )).scalars().all()
        if not rows:
            return None
        event_ids = [r.id for r in rows]
        asins: set[str] = set()
        for row in rows:
            try:
                values = json.loads(row.changed_asins_json or "[]")
            except (TypeError, ValueError):
                values = []
            asins.update(str(v) for v in values if v)

    if not asins:
        async with async_session_factory() as session:
            await session.execute(
                update(DataChangeEvent)
                .where(DataChangeEvent.id.in_(event_ids))
                .values(processed_at=datetime.now())
            )
            await session.commit()
        return {"revision": None, "changed_asins": 0, "events": len(event_ids)}

    async with sync_resource_guard(("products.derived",), wait_seconds=0) as acquired:
        if not acquired:
            return None

        async with async_session_factory() as session:
            state = await session.get(DataRefreshState, 1)
            if state is not None:
                state.running_until = datetime.now() + timedelta(minutes=10)
                state.last_status = "running"
                state.last_error = None
                session.add(state)
                await session.commit()

        from app.services.foundation import refresh_foundation

        affected = sorted(asins)
        try:
            async with async_session_factory() as session:
                stats = await refresh_foundation(session, asins=affected)
            completed_at = datetime.now()
            async with async_session_factory() as session:
                state = await session.get(DataRefreshState, 1)
                if state is None:
                    state = DataRefreshState(id=1, revision=0, last_event_id=0)
                    session.add(state)
                state.revision = int(state.revision or 0) + 1
                state.last_event_id = max(event_ids)
                state.last_refresh_at = completed_at
                state.last_status = "success"
                state.last_error = None
                state.running_until = None
                await session.execute(
                    update(DataChangeEvent)
                    .where(DataChangeEvent.id.in_(event_ids))
                    .values(processed_at=completed_at, refresh_revision=state.revision)
                )
                await session.execute(
                    delete(DataChangeEvent)
                    .where(DataChangeEvent.processed_at < completed_at - timedelta(days=7))
                )
                await session.commit()
                revision = state.revision
            logger.info(
                "增量数据刷新完成: revision=%s, events=%s, changed=%s, refreshed=%s",
                revision, len(event_ids), len(affected), (stats or {}).get("total"),
            )
            return {
                "revision": revision,
                "changed_asins": len(affected),
                "events": len(event_ids),
                "stats": stats,
            }
        except Exception as e:  # noqa: BLE001
            logger.exception("增量数据刷新失败: %s", e)
            async with async_session_factory() as session:
                state = await session.get(DataRefreshState, 1)
                if state is not None:
                    state.last_status = "failed"
                    state.last_error = str(e)[:2000]
                    state.running_until = None
                    session.add(state)
                    await session.commit()
            raise


async def run_periodic_foundation_refresh() -> dict:
    """独立周期强制全量刷新，并发布新的数据版本。

    与静置防抖无关；每次成功最多消费触发瞬间已经存在的待处理事件。
    刷新期间新产生的事件留到下一批。
    """
    async with sync_resource_guard(("products.derived",), wait_seconds=0) as acquired:
        if not acquired:
            return {
                "skipped": True,
                "reason": "products.derived 正被其他刷新占用",
            }

        async with async_session_factory() as session:
            event_ids = list((await session.execute(
                select(DataChangeEvent.id)
                .where(DataChangeEvent.processed_at.is_(None))
                .order_by(DataChangeEvent.id)
            )).scalars().all())

        from app.services.foundation import refresh_foundation

        async with async_session_factory() as session:
            stats = await refresh_foundation(session)

        completed_at = datetime.now()
        async with async_session_factory() as session:
            state = await session.get(DataRefreshState, 1)
            if state is None:
                state = DataRefreshState(id=1, revision=0, last_event_id=0)
                session.add(state)
            state.revision = int(state.revision or 0) + 1
            if event_ids:
                state.last_event_id = max(event_ids)
            state.last_refresh_at = completed_at
            state.last_status = "success"
            state.last_error = None
            state.running_until = None
            if event_ids:
                await session.execute(
                    update(DataChangeEvent)
                    .where(DataChangeEvent.id.in_(event_ids))
                    .values(
                        processed_at=completed_at,
                        refresh_revision=state.revision,
                    )
                )
            await session.commit()
            revision = state.revision
        logger.info(
            "周期基础刷新完成: revision=%s events=%s stats=%s",
            revision,
            len(event_ids),
            stats,
        )
        return {
            "skipped": False,
            "revision": revision,
            "events": len(event_ids),
            "stats": stats,
        }
