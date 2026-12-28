# -*- coding: utf-8 -*-
"""独立周期同步清单与「一键全量同步」编排单元测试

锁死两条不变量：
  1) 独立周期调度与页面「立即同步」共用同一份 runner；
  2) 每个 runner 必须是 APScheduler 可识别的协程函数（async def 或其 functools.partial）。
     禁止 lambda：APScheduler 用 iscoroutinefunction_partial 判定，lambda 返回的协程
     会被丢进线程池而无人 await，任务**静默不执行**（2026-10-15 采购单产品明细近60天的事故）。
"""

import asyncio
import inspect
import re

import pytest
from apscheduler.util import iscoroutinefunction_partial

from app.tasks import sync_sequence as seq

EXPECTED_KEYS = [
    "product", "product_tags", "sales", "inventory", "purchase_orders", "box_quantity",
    "sales_statistics", "fx_rate", "monthly_lingxing", "profit_report", "daily_sales",
    "purchase_sources", "logistics_arrival", "purchase_order_items", "ad_campaign",
    "base_analysis", "acos",
]


def _raw_func(runner):
    """取 partial 里的原函数（APScheduler 判定与源码检查都要用原函数）"""
    return runner.func if hasattr(runner, "func") else runner


def test_keys_order_and_uniqueness():
    """清单顺序固定；周期项和人工全量项分别明确。"""
    steps = seq.daily_sync_steps()
    assert [s.key for s in steps] == EXPECTED_KEYS
    assert len({s.key for s in steps}) == len(steps)
    full_keys = [s.key for s in seq.full_sync_steps()]
    assert "acos" not in full_keys       # 广告任务内部已回填 ACOS，不再重复
    assert len(full_keys) == 15        # monthly_lingxing 已停用并移出一键全量
    assert "monthly_lingxing" not in full_keys
    recurring = {s.key: s for s in seq.scheduled_steps()}
    assert "ad_campaign" in recurring
    assert recurring["ad_campaign"].interval_minutes == 60
    assert "base_analysis" in recurring
    assert recurring["base_analysis"].interval_minutes == 30
    assert recurring["product"].interval_minutes == 5


def test_all_runners_are_awaitable_by_apscheduler():
    """每个步骤的 runner 必须能被 APScheduler 识别为协程函数（防 lambda 回归）"""
    for step in seq.daily_sync_steps():
        assert iscoroutinefunction_partial(step.runner), (
            f"{step.key} 的 runner 不是协程函数（lambda 会导致任务静默不执行）"
        )


def test_runner_writes_same_sync_type_as_key():
    """任务自身写的 sync_logs.sync_type 必须等于清单 key（一键全量同步按此聚合各步结果）"""
    for step in seq.daily_sync_steps():
        src = inspect.getsource(_raw_func(step.runner))
        m = re.search(r'SyncLog\(\s*sync_type="([^"]+)"', src)
        assert m, f"{step.key}: 源码里找不到 SyncLog(sync_type=...) 字面量"
        assert m.group(1) == step.key, f"{step.key} 与任务写入的 sync_type={m.group(1)} 不一致"


def test_purchase_order_items_uses_recent60_partial():
    """每日采购单产品明细 = recent60（与定时一致，且必须是 partial 而不是 lambda）"""
    step = seq.step_by_key("purchase_order_items")
    assert step is not None
    assert step.runner.func.__name__ == "sync_purchase_order_items"
    assert dict(step.runner.keywords) == {"mode": "recent60"}
    assert step.interval_minutes == 10


def test_parallel_metadata_covers_dependencies_resources_and_all_station_routes():
    from app.services.station_registry import STATION_ROUTES

    steps = {step.key: step for step in seq.daily_sync_steps()}
    assert steps["product_tags"].depends_on == ("product",)
    assert steps["acos"].depends_on == ("ad_campaign",)
    assert "ad_campaign" not in steps["base_analysis"].depends_on
    assert "products.purchase_on_order" in steps["purchase_orders"].resources
    assert "products.purchase_on_order" in steps["purchase_sources"].resources
    assert "inventory.snapshots" in steps["purchase_sources"].resources
    all_routes = {route for step in steps.values() for route in step.station_routes}
    assert all_routes == {route.key for route in STATION_ROUTES}


def test_product_tags_follows_product_and_precedes_sales():
    """标签必须读取产品同步刚生成的最新 MSKU 清单，并在一键全量中排在产品之后。"""
    keys = [s.key for s in seq.full_sync_steps()]
    assert keys.index("product") < keys.index("product_tags") < keys.index("sales")
    step = seq.step_by_key("product_tags")
    assert step is not None
    assert step.interval_minutes == 10


def test_logistics_arrival_is_daily_and_in_full_sync():
    """物流实时库必须独立周期运行并进入一键全量。"""
    step = seq.step_by_key("logistics_arrival")
    assert step is not None
    assert step.interval_minutes == 5
    assert step.key in [s.key for s in seq.full_sync_steps()]
    assert step.key in [s.key for s in seq.scheduled_steps()]


def test_step_by_key_and_describe():
    assert seq.step_by_key("ad_campaign").key == "ad_campaign"
    assert seq.step_by_key("not_exists") is None

    desc = seq.describe_steps()
    assert [d["key"] for d in desc] == EXPECTED_KEYS
    assert next(d for d in desc if d["key"] == "product")["schedule"] == "每 5 分钟"
    assert next(d for d in desc if d["key"] == "ad_campaign")["auto_enabled"] is True
    assert next(d for d in desc if d["key"] == "acos")["in_daily_full"] is False
    assert all(d["label"].strip() and d["note"].strip() for d in desc)


def test_full_sync_claim_is_process_atomic(monkeypatch):
    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_impl(steps=None):
        started.set()
        await release.wait()
        return {"status": "success"}

    monkeypatch.setattr(seq, "_run_all_daily_sync_impl", fake_impl)

    async def _run():
        first = asyncio.create_task(seq.run_all_daily_sync([]))
        await started.wait()
        with pytest.raises(seq.FullSyncAlreadyRunning):
            await seq.run_all_daily_sync([])
        release.set()
        return await first

    assert asyncio.run(_run()) == {"status": "success"}
    assert not seq.full_sync_in_progress()


def test_concurrent_step_rows_use_relative_offsets():
    from datetime import datetime

    from app.tasks.scheduler import _write_step_rows

    class _Session:
        def __init__(self):
            self.rows = []

        def add(self, row):
            self.rows.append(row)

    async def _run():
        session = _Session()
        started = datetime(2026, 10, 30, 8, 0, 0)
        count = await _write_step_rows(
            session,
            1,
            "__parallel",
            {
                "steps": {
                    "plan": {"ok": True, "start_ms": 0, "end_ms": 5000, "ms": 5000},
                    "board": {"ok": True, "start_ms": 0, "end_ms": 7000, "ms": 7000},
                }
            },
            started_at=started,
            completed_at=datetime(2026, 10, 30, 8, 0, 7),
        )
        return count, session.rows

    count, rows = asyncio.run(_run())
    assert count == 2
    assert rows[0].started_at == rows[1].started_at == datetime(2026, 10, 30, 8, 0, 0)
    assert rows[0].completed_at != rows[1].completed_at


@pytest.mark.integration
def test_run_all_starts_independent_steps_together_and_waits_for_dependency():
    """真实库集成：无依赖步骤同时启动，依赖步骤等待前置成功。"""
    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    import app.database as database
    from app.config import settings
    from app.models.sync_log import SyncLog

    test_engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def _run():
        started = {
            "__parallel_a": asyncio.Event(),
            "__parallel_b": asyncio.Event(),
            "__parallel_c": asyncio.Event(),
        }
        release = asyncio.Event()

        # 同步日志的 sync_type 必须与编排 key 一致。
        class _LoggedStep:
            def __init__(self, key, depends_on=()):
                self.key = key
                self.label = key
                self.depends_on = depends_on
                self.resources = ()
                self.station_routes = ()

            async def runner(self):
                started[self.key].set()
                await release.wait()
                async with session_factory() as session:
                    session.add(SyncLog(
                        sync_type=self.key,
                        status="success",
                        level="task",
                        total_count=1,
                        success_count=1,
                    ))
                    await session.commit()

        steps = [
            _LoggedStep("__parallel_a"),
            _LoggedStep("__parallel_b"),
            _LoggedStep("__parallel_c", depends_on=("__parallel_a",)),
        ]
        original_factory = database.async_session_factory
        database.async_session_factory = session_factory
        try:
            task = asyncio.create_task(seq.run_all_daily_sync(steps))
            await asyncio.wait_for(
                asyncio.gather(started["__parallel_a"].wait(), started["__parallel_b"].wait()),
                timeout=5,
            )
            assert not started["__parallel_c"].is_set()
            release.set()
            result = await asyncio.wait_for(task, timeout=10)
            async with session_factory() as session:
                await session.execute(delete(SyncLog).where(
                    SyncLog.sync_type == "daily_full",
                    SyncLog.run_id == result["run_id"],
                ))
                await session.execute(delete(SyncLog).where(
                    SyncLog.sync_type.in_(["__parallel_a", "__parallel_b", "__parallel_c"]),
                ))
                await session.commit()
        finally:
            database.async_session_factory = original_factory
            await test_engine.dispose()
        return result

    result = asyncio.run(_run())
    assert result["status"] == "success"
    assert result["success"] == 3


def test_setup_scheduler_registers_dispatcher_and_refresh_tick():
    """同步任务由统一 dispatcher 领取，刷新由独立防抖协调器执行。"""
    from app.tasks.scheduler import setup_scheduler

    async def _collect():
        sched = setup_scheduler()
        sched.start()
        try:
            return {j.id: j for j in sched.get_jobs()}
        finally:
            sched.shutdown(wait=False)

    jobs = asyncio.run(_collect())
    assert "interval_sync_dispatch" in jobs
    assert "incremental_data_refresh" in jobs
    assert iscoroutinefunction_partial(jobs["interval_sync_dispatch"].func)
    assert iscoroutinefunction_partial(jobs["incremental_data_refresh"].func)

    # 计算+日报主流程独立于同步清单，仍须存在（一键全量同步不触发它）
    assert "daily_flow" in jobs
    assert "old_product_advance_add_scan" in jobs


@pytest.mark.integration
def test_run_all_daily_sync_aggregates_steps():
    """编排聚合：单步失败不中断、父记录写终态与进度（依赖真实库 → integration，CI 默认跳过）

    用**本用例私有的 NullPool 引擎**读写库：全局 engine 的连接会绑定到本用例
    asyncio.run 的事件循环上，循环关闭后再被 TestClient 用例复用会报
    "attached to a different loop"，隔离引擎可避免污染其它用例。
    """
    from sqlalchemy import delete, or_, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    import app.database as database
    from app.config import settings
    from app.models.sync_log import SyncLog

    test_engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    monkeypatch_ok = True  # noqa: F841  仅用于可读性：本用例直接传 factory，不 monkeypatch 全局

    class _FakeStep:
        def __init__(self, key: str, status: str = "success"):
            self.key, self.label, self.status = key, f"假步骤-{key}", status

        async def runner(self):
            async with session_factory() as s:
                s.add(SyncLog(sync_type=self.key, status=self.status,
                              level="task", total_count=1, success_count=1,
                              error_message="模拟失败" if self.status == "failed" else None))
                await s.commit()

    async def _run():
        # 第 2 步幂等跳过（skipped）应算通过；第 3 步失败不应中断第 4 步
        steps = [_FakeStep("__test_step_a"),
                 _FakeStep("__test_step_b", status="skipped"),
                 _FakeStep("__test_step_c", status="failed"),
                 _FakeStep("__test_step_d")]
        # run_all_daily_sync 内部按需 import async_session_factory，指向本用例的隔离引擎
        orig_factory = database.async_session_factory
        database.async_session_factory = session_factory
        try:
            out = await seq.run_all_daily_sync(steps)
            async with session_factory() as s:
                rows = (await s.execute(
                    select(SyncLog).where(SyncLog.sync_type == "daily_full",
                                          SyncLog.run_id == out["run_id"])
                )).scalars().all()
                parent_status, parent_step = (rows[0].status, rows[0].step) if rows else (None, None)
                # 只清本次测试自己造的数据：父记录（本次 run_id）+ 测试专用 sync_type。
                # 注意：**不要**按 sync_type="daily_full" 批量删——那是线上「一键全量同步」的记录类型。
                await s.execute(delete(SyncLog).where(or_(
                    SyncLog.run_id == out["run_id"],
                    SyncLog.sync_type.in_(["__test_step_a", "__test_step_b", "__test_step_c",
                                           "__test_step_d"]),
                )))
                await s.commit()
        finally:
            database.async_session_factory = orig_factory
            await test_engine.dispose()
        return out, parent_status, parent_step

    out, parent_status, parent_step = asyncio.run(_run())
    assert out["total"] == 4
    assert out["success"] == 3                      # success + skipped 记通过；failed 不通过
    assert out["status"] == "partial"
    assert [s["ok"] for s in out["steps"]] == [True, True, False, True]   # 失败不阻断后续步骤
    assert [s["status"] for s in out["steps"]] == ["success", "skipped", "failed", "success"]
    assert parent_status == "partial"
    assert parent_step == "4/4 完成"
