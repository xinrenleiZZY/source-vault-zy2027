# -*- coding: utf-8 -*-
"""每日数据同步编排（单一事实来源）

把「每天定时要拉的数据」定义成一份**统一清单**，定时调度（app/tasks/scheduler.py）
与前端「立即同步 / 一键全量同步」（app/api/v1/sync_logs.py）都从本模块取，
保证手动按钮 = 每日定时：**同一个函数、同一份参数**；一键全量另按依赖并发。

两条硬约束（2026-10-15 加）：
  1) runner 必须是「可被 APScheduler 识别的协程函数」：普通 async def 或
     functools.partial 包装的 async def。**不能用 lambda**——APScheduler 用
     iscoroutinefunction_partial 判定，lambda 返回的协程会被丢进线程池后没人 await，
     任务显示成功但实际什么都没做（采购单产品明细近60天就是这么静默不执行的）。
  2) schedule 决定定时时刻：("main", offset) = 主数据批次（SYNC_TIME，默认 07:00）第 offset 分钟；
     ("fixed", hour, minute) = 固定时刻；None = 仅手动可用、不进定时与一键全量。
"""

from __future__ import annotations

import functools
import threading
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.services.sync_locks import with_products_resource


class FullSyncAlreadyRunning(RuntimeError):
    pass


_full_sync_state_lock = threading.Lock()
_full_sync_active = False


def full_sync_in_progress() -> bool:
    with _full_sync_state_lock:
        return _full_sync_active


def reserve_full_sync() -> None:
    """同步抢占运行权；API 在启动后台任务前调用，消除检查与建任务之间的竞态。"""
    global _full_sync_active
    with _full_sync_state_lock:
        if _full_sync_active:
            raise FullSyncAlreadyRunning("一键全量同步已在执行")
        _full_sync_active = True


def release_full_sync() -> None:
    global _full_sync_active
    with _full_sync_state_lock:
        _full_sync_active = False


@dataclass(frozen=True)
class SyncStep:
    key: str                          # 同步类型键（API / 前端 / sync_logs.sync_type）
    label: str                        # 页面按钮文案
    name: str                         # 定时任务名（调度器 job name）
    job_id: str                       # APScheduler job id（保持既有 id 不变）
    runner: Callable[[], Awaitable]   # 协程函数或其 partial
    schedule: tuple | None = None     # ("main", offset) / ("fixed", hour, minute) / None
    interval_minutes: int | None = None   # 独立循环周期；None 表示不自动循环
    auto_enabled: bool = False             # 是否由同步调度器自动运行
    include_in_full: bool = True           # 是否进入人工“一键全量”兜底
    note: str = ""                    # 抓取口径说明（前端展示/核查用）
    station_routes: tuple[str, ...] = ()  # 本步骤访问的领星服务站路由
    depends_on: tuple[str, ...] = ()      # 并发编排依赖（前置步骤成功后才启动）
    resources: tuple[str, ...] = ()       # 同一写入资源的步骤互斥


def daily_sync_steps() -> list[SyncStep]:
    """每日同步清单（列表顺序用于页面展示和定时配置）。

    延迟导入 scheduler / sync_tasks，避免与 app.tasks.scheduler 的模块级导入形成环。
    """
    from app.tasks import scheduler as sched
    from app.tasks import sync_tasks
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
    )

    return [
        # ── 主数据批次：SYNC_TIME（07:00）起每步错开 16 分钟，避开领星接口并发限流 ──
        SyncStep("product", "📦 产品同步", "同步产品数据", "sync_products",
                 sync_tasks.sync_products, ("main", 0),
                 interval_minutes=5, auto_enabled=True,
                 note="showOnline 全量 listing → 导入基础字段（不覆盖等级/工期/箱规等维护字段）；"
                 "抓取方式可配：listing_sync_mode（full / by_create_time）+ listing_create_start/end",
                 station_routes=(ROUTE_PRODUCT,),
                 resources=("products.base", "product.snapshot")),
        SyncStep("product_tags", "🏷️ 标签同步", "同步产品标签", "sync_product_tags",
                 sync_tasks.sync_product_tags, ("main", 12),
                 interval_minutes=10, auto_enabled=True,
                 note="getRelationTagList：按最新 MSKU+店铺全量请求产品标签 → 写回 products.tags，"
                 "并重新计算 festival/product_type；任一批次失败则不覆盖正式缓存",
                 station_routes=(ROUTE_PRODUCT_TAGS,),
                 depends_on=("product",),
                 resources=("products.tags", "product.snapshot")),
        SyncStep("sales", "📈 销量同步", "同步销量数据", "sync_sales",
                 sync_tasks.sync_sales_data, ("main", 16),
                 interval_minutes=5, auto_enabled=True,
                 note="当日全量产品销量快照 → sales_data 日明细；每轮更新当天最新值",
                 station_routes=(ROUTE_SALES,),
                 resources=("sales.snapshot",)),
        SyncStep("inventory", "📋 库存同步", "同步库存数据", "sync_inventory",
                 sync_tasks.sync_inventory, ("main", 32),
                 interval_minutes=5, auto_enabled=True,
                 note="FBA 库存全量：showOnline 优先 → MCP 兜底 → 再失败重试 showOnline 最多 3 次",
                 station_routes=(ROUTE_INVENTORY,),
                 depends_on=("product",),
                 resources=("products.inventory", "inventory.snapshots")),
        SyncStep("purchase_orders", "🚚 采购待到货", "同步待到货量", "sync_purchase_orders",
                 sync_tasks.sync_purchase_orders, ("main", 48),
                 interval_minutes=5, auto_enabled=True,
                 note="采购订单 orderListsV2 全量；原始待到货量写独立字段，不覆盖最终权威口径",
                 station_routes=(ROUTE_PURCHASE_ORDERS, ROUTE_PENDING_STOCK),
                 depends_on=("product",),
                 resources=(
                     "products.purchase_orders_pending",
                     "products.purchase_on_order",
                     "inventory.snapshots",
                 )),
        SyncStep("box_quantity", "📦 箱规同步", "同步箱规数据", "sync_box_quantity",
                 sync_tasks.sync_box_quantity, ("main", 64),
                 interval_minutes=10, auto_enabled=True,
                 note="领星 product/lists 箱规 → 多源合并 → 物流成本表按 MSKU/完整品名同步"
                      "采购成本、包装长宽高、单件毛重、单箱数量；缺失尺寸再由领星补齐",
                 station_routes=(ROUTE_BOX_QUANTITY,),
                 depends_on=("product",),
                 resources=("products.base", "products.box_quantity", "products.packaging_specs")),
        SyncStep("sales_statistics", "📊 销售统计", "同步销售统计", "sync_sales_statistics",
                 sched.sync_sales_statistics, ("main", 80),
                 interval_minutes=10, auto_enabled=True,
                 note="领星销售统计报表：今年 1/1 ~ 今天，group_type=asin，query_type=volume",
                 station_routes=(ROUTE_SALES_STATISTICS,),
                 resources=("sales_statistics",)),

        # ── 基础数据补充批次（08:22 起）──
        SyncStep("fx_rate", "💱 汇率", "实时汇率同步(每日)", "sync_fx_rate",
                 sched.sync_fx_rate, ("fixed", 8, 22),
                 interval_minutes=30, auto_enabled=True,
                 note="Google Finance USD/CNY → 写参数；设置页关闭实时开关后跳过并保留当前值"),
        SyncStep("monthly_lingxing", "📅 领星月度回填", "领星月度回填(每日)", "sync_monthly_lingxing",
                 sched.sync_monthly_lingxing, ("fixed", 8, 25),
                 interval_minutes=None, auto_enabled=False, include_in_full=False,
                 note="已停用：领星MCP旧直调工具下线；当前销量、利润和广告由网页服务站接口同步",
                 resources=("historical_monthly",)),
        SyncStep("profit_report", "💹 经营利润报表", "经营利润报表→profit_rate(每日,主)", "sync_profit_report",
                 sched.sync_profit_report, ("fixed", 8, 28),
                 interval_minutes=10, auto_enabled=True,
                 note="领星经营利润报表近 30 天（截止今天）汇总毛利率 → 回填 products.profit_rate（主来源）",
                 station_routes=(ROUTE_PROFIT_REPORT,),
                 depends_on=("product",),
                 resources=("products.profit",)),
        SyncStep("daily_sales", "📈 逐日销量", "逐日销量(每日)", "sync_daily_sales",
                 sched.sync_daily_sales, ("fixed", 8, 34),
                 interval_minutes=10, auto_enabled=True,
                 note="领星逐日销量：首次全量（去年 1/1~今天），之后每次近 7 天增量",
                 station_routes=(ROUTE_DAILY_SALES,),
                 depends_on=("product",),
                 resources=("daily_sales",)),
        SyncStep("purchase_sources", "🚚 采购计划/采购单", "采购计划+listNew+采购单看板(每日)",
                 "sync_purchase_sources", sched.sync_purchase_sources, ("fixed", 8, 40),
                 interval_minutes=10, auto_enabled=True,
                 note="三步全量：采购计划明细 + 采购单看板 + ASIN待到货量（最终权威口径）",
                 station_routes=(ROUTE_PURCHASE_PLAN, ROUTE_PURCHASE_BOARD),
                 depends_on=("product",),
                 resources=("products.purchase_on_order", "inventory.snapshots", "purchase_sources")),
        SyncStep("logistics_arrival", "🚚 物流到货", "物流实时到货时间(每日)", "sync_logistics_arrival",
                 sync_tasks.sync_logistics_arrival, ("fixed", 8, 42),
                 interval_minutes=5, auto_enabled=True,
                 note="GET 物流实时库 /api/v1/arrival/export：全量保存 (ASIN,shipment_id,time) 货件，"
                 "再派生每个 ASIN 的最早未来到货时间；原响应归档到 api_raw_responses"),
        SyncStep("purchase_order_items", "🧾 采购单产品明细", "采购单产品明细(每日近60天)",
                 "sync_purchase_order_items",
                 functools.partial(sync_tasks.sync_purchase_order_items, mode="recent60"),
                 ("fixed", 8, 43),
                 interval_minutes=10, auto_enabled=True,
                 note="采购单 orderListsV2 产品明细近 60 天（手动单ASIN重算走 recent30，是另一条入口）",
                 station_routes=(ROUTE_PURCHASE_ORDER_ITEMS,),
                 resources=("purchase_order_items",)),
        SyncStep("ad_campaign", "🎯 广告活动报表", "广告活动报表(每日,含ACOS串联回填)", "sync_ad_campaign",
                 sched.sync_ad_campaign_report, ("fixed", 8, 44),
                 interval_minutes=60, auto_enabled=True,
                 note="领星广告活动报表近 30 天（含今天）→ 成功后串联 ACOS 回填",
                 station_routes=(ROUTE_AD_CAMPAIGN,),
                 resources=("ad_campaign", "products.acos")),
        SyncStep("base_analysis", "🧪 基础数据分析", "基础数据分析(每30分钟)", "sync_base_analysis",
                 sched.sync_base_analysis, ("fixed", 8, 45),
                 interval_minutes=30, auto_enabled=True,
                 note="不抓外部数据：独立每30分钟强制全量刷新；有变更事件时仍由协调器增量刷新",
                 resources=("products.derived",)),
        SyncStep("acos", "🎯 ACOS回填(兜底)", "ACOS回填(每日09:00兜底,来源:广告活动报表)", "sync_acos",
                 sched.sync_acos, ("fixed", 9, 0),
                 interval_minutes=None, auto_enabled=False, include_in_full=False,
                 note="仅作为手动兜底；正常广告任务成功后已在同一任务内完成 ACOS 回填",
                 depends_on=("ad_campaign",),
                 resources=("products.acos",)),
    ]


def step_by_key(key: str) -> SyncStep | None:
    """按同步类型键取步骤（手动按钮 / API 用）"""
    for step in daily_sync_steps():
        if step.key == key:
            return step
    return None


def scheduled_steps() -> list[SyncStep]:
    """参与独立周期调度的步骤。"""
    return [s for s in daily_sync_steps() if s.auto_enabled and s.interval_minutes]


def full_sync_steps() -> list[SyncStep]:
    """「一键全量同步」执行的步骤；仍作为人工兜底保留。"""
    return [s for s in daily_sync_steps() if s.include_in_full]


def _schedule_text(step: SyncStep) -> str:
    if step.key == "monthly_lingxing":
        return "已停用（MCP下线）"
    if step.auto_enabled and step.interval_minutes:
        return f"每 {step.interval_minutes} 分钟"
    if step.key == "base_analysis":
        return "数据变更后增量刷新"
    return "仅手动"


def describe_steps() -> list[dict]:
    """给前端渲染按钮用：顺序、依赖、写入资源、站点路由和口径说明。"""
    from app.services.station_registry import describe_station_routes

    station_by_route = {row["route"]: row for row in describe_station_routes()}
    return [
        {
            "key": s.key,
            "label": s.label,
            "name": s.name,
            "schedule": _schedule_text(s),
            "interval_minutes": s.interval_minutes,
            "auto_enabled": s.auto_enabled,
            "in_daily_full": bool(s.include_in_full),
            "note": s.note,
            "depends_on": list(s.depends_on),
            "resources": list(s.resources),
            "stations": [
                station_by_route[route]
                for route in s.station_routes
                if route in station_by_route
            ],
        }
        for s in daily_sync_steps()
    ]


async def run_all_daily_sync(steps: list[SyncStep] | None = None, *, reserved: bool = False) -> dict:
    """原子抢占一键同步运行权，进程内防止并发启动两批全量任务。"""
    if not reserved:
        reserve_full_sync()
    try:
        return await _run_all_daily_sync_impl(steps)
    finally:
        release_full_sync()


async def _run_all_daily_sync_impl(steps: list[SyncStep] | None = None) -> dict:
    """「一键全量同步」：全部任务同时进入调度，按依赖和资源约束并行执行。

    - 无依赖的任务立即并发；
    - 有依赖的任务等待前置成功，例如商品→标签、广告→ACOS；
    - 写入同一业务字段的任务通过资源锁互斥，例如采购待到货两条写入口；
    - 单步失败只阻断依赖它的分支，不影响其他独立任务；
    - 父记录聚合并发进度，每步仍由任务自身写 sync_logs。
    """
    import asyncio
    import json as _json
    import time as _time
    from contextlib import AsyncExitStack
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from app.config import settings
    from app.database import async_session_factory
    from app.models.sync_log import SyncLog
    from app.services.station_registry import route_profile_key
    from app.tasks.scheduler import new_run_id

    steps = list(steps or full_sync_steps())
    total = len(steps)
    run_id = new_run_id()

    async with async_session_factory() as session:
        parent = SyncLog(sync_type="daily_full", status="running", level="task", run_id=run_id,
                         step=f"0/{total} 准备中", source="manual")
        session.add(parent)
        await session.commit()
        parent_id = parent.id

    step_by_key = {step.key: step for step in steps}
    dependency_events = {step.key: asyncio.Event() for step in steps}
    dependency_ok: dict[str, bool | None] = {step.key: None for step in steps}
    result_by_key: dict[str, dict] = {}
    resource_locks = {
        resource: asyncio.Lock()
        for resource in {
            r
            for step in steps
            for r in with_products_resource(getattr(step, "resources", ()) or ())
        }
    }
    global_semaphore = asyncio.Semaphore(max(1, int(settings.SYNC_MAX_CONCURRENCY)))
    progress_lock = asyncio.Lock()
    running: set[str] = set()
    finished = 0

    async def _update_parent_progress() -> None:
        """串行更新同一父记录，避免并发步骤互相覆盖进度。"""
        async with async_session_factory() as session:
            row = await session.get(SyncLog, parent_id)
            if row is not None:
                if finished >= total:
                    text = f"{total}/{total} 完成"
                else:
                    labels = "、".join(
                        step_by_key[key].label for key in sorted(running) if key in step_by_key
                    )
                    text = f"已完成 {finished}/{total}"
                    if labels:
                        text += f"；运行中：{labels}"
                row.step = text[:40]
                session.add(row)
                await session.commit()

    async def _run_step(step: SyncStep) -> None:
        nonlocal finished
        stations = [
            {"route": route, "profile": route_profile_key(route)}
            for route in (getattr(step, "station_routes", ()) or ())
        ]
        dependencies = tuple(getattr(step, "depends_on", ()) or ())
        await asyncio.gather(
            *(dependency_events[key].wait() for key in dependencies if key in dependency_events)
        )
        failed_dependencies = [
            key for key in dependencies
            if dependency_ok.get(key) is not True
        ]
        if failed_dependencies:
            result_by_key[step.key] = {
                "key": step.key,
                "label": step.label,
                "status": "blocked",
                "ok": False,
                "error": f"前置步骤未成功: {', '.join(failed_dependencies)}",
                "ms": 0,
                "stations": stations,
            }
            dependency_ok[step.key] = False
            async with progress_lock:
                finished += 1
                await _update_parent_progress()
            dependency_events[step.key].set()
            return

        from app.services.station_risk import active_cooldown_for_routes

        cooling = await active_cooldown_for_routes(step.station_routes)
        if cooling:
            result_by_key[step.key] = {
                "key": step.key,
                "label": step.label,
                "status": "cooling",
                "ok": False,
                "error": cooling.get("message") or "领星账号 429 风控冷却中",
                "ms": 0,
                "stations": stations,
            }
            dependency_ok[step.key] = False
            async with progress_lock:
                finished += 1
                await _update_parent_progress()
            dependency_events[step.key].set()
            return

        resources = list(with_products_resource(getattr(step, "resources", ()) or ()))
        async with AsyncExitStack() as stack:
            for resource in resources:
                await stack.enter_async_context(resource_locks[resource])
            async with global_semaphore:
                from app.services.sync_locks import sync_resource_guard

                t0 = _time.monotonic()
                async with sync_resource_guard(resources, wait_seconds=60) as acquired:
                    if not acquired:
                        raised = "共享资源被独立同步任务占用"
                        step_status = "blocked"
                        step_error = raised
                        ok = False
                    else:
                        async with progress_lock:
                            running.add(step.key)
                            await _update_parent_progress()

                        event_started = datetime.now()
                        since = event_started - timedelta(seconds=2)
                        raised: str | None = None
                        try:
                            await asyncio.wait_for(
                                step.runner(),
                                timeout=max(1.0, float(settings.SYNC_STEP_TIMEOUT_SECONDS)),
                            )
                        except asyncio.TimeoutError:
                            raised = f"TimeoutError: 超过 {settings.SYNC_STEP_TIMEOUT_SECONDS:g} 秒"
                        except Exception as e:  # noqa: BLE001  单步异常不终止其他并行分支
                            raised = f"{type(e).__name__}: {e}"

                        # 各任务自身已写终态行 → 取本次运行该步骤最新一行。
                        step_status, step_error = None, raised
                        async with async_session_factory() as session:
                            stmt = (
                                select(SyncLog)
                                .where(
                                    SyncLog.sync_type == step.key,
                                    SyncLog.level == "task",
                                    SyncLog.started_at >= since,
                                )
                                .order_by(SyncLog.id.desc())
                                .limit(1)
                            )
                            log_row = (await session.execute(stmt)).scalar_one_or_none()
                            if log_row is not None:
                                step_status = log_row.status
                                step_error = step_error or log_row.error_message
                        ok = step_status in ("success", "skipped")
                        cooling = await active_cooldown_for_routes(step.station_routes)
                        if cooling:
                            step_status = "cooling"
                            step_error = cooling.get("message") or "领星账号 429 风控冷却中"
                            ok = False
                        if step_status in ("success", "skipped", "partial"):
                            from app.services.sync_refresh import record_change_event

                            await record_change_event(step.key, event_started, datetime.now())

                    result_by_key[step.key] = {
                        "key": step.key,
                        "label": step.label,
                        "status": step_status or ("failed" if raised else "unknown"),
                        "ok": ok,
                        "error": step_error,
                        "ms": int((_time.monotonic() - t0) * 1000),
                        "stations": stations,
                    }
                    dependency_ok[step.key] = ok
                    async with progress_lock:
                        running.discard(step.key)
                        finished += 1
                        await _update_parent_progress()
                    dependency_events[step.key].set()

    async def _run_step_safe(step: SyncStep) -> None:
        nonlocal finished
        try:
            await _run_step(step)
        except Exception as e:  # noqa: BLE001  编排异常也必须释放依赖事件
            if step.key not in result_by_key:
                result_by_key[step.key] = {
                    "key": step.key,
                    "label": step.label,
                    "status": "failed",
                    "ok": False,
                    "error": f"编排异常: {type(e).__name__}: {e}",
                    "ms": 0,
                    "stations": [],
                }
                dependency_ok[step.key] = False
                async with progress_lock:
                    running.discard(step.key)
                    finished += 1
                    try:
                        await _update_parent_progress()
                    except Exception:
                        pass
            dependency_events[step.key].set()

    await asyncio.gather(*(_run_step_safe(step) for step in steps))

    results = [result_by_key[step.key] for step in steps]
    ok_count = sum(1 for result in results if result["ok"])
    failed = [r for r in results if not r["ok"]]
    if not failed:
        status = "success"
    elif ok_count:
        status = "partial"
    else:
        status = "failed"
    message = "" if not failed else "；".join(
        f"{r['label']}[{r['status']}]{(r['error'] or '')[:120]}" for r in failed)[:2000]

    async with async_session_factory() as session:
        row = await session.get(SyncLog, parent_id)
        if row is not None:
            row.step = f"{total}/{total} 完成"
            row.status = status
            row.total_count = total
            row.success_count = ok_count
            row.error_message = message or None
            row.stats_json = _json.dumps({"run_id": run_id, "steps": results},
                                         ensure_ascii=False, default=str)[:60000]
            row.completed_at = datetime.now()
            if row.started_at:
                row.duration_ms = int((row.completed_at - row.started_at).total_seconds() * 1000)
            session.add(row)
            await session.commit()

    return {"run_id": run_id, "status": status, "total": total, "success": ok_count,
            "steps": results}
