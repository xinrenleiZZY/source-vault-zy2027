"""独立调度服务入口（Phase 3 / B-03）

容器内用法：`python -m app.scheduler_service`

职责（与 API 进程完全解耦）：
  · 独占 APScheduler：独立周期同步/增量刷新/主流程/节假滚年等定时任务
  · 启动巡检：同步日志的超时 running 标记 + 任务大厅单ASIN任务的孤儿 running 标记
  · 每 30 秒轮询 task_jobs，把 API 登记的"定时任务大厅-单ASIN"任务注册进来
    （API 侧 RUN_SCHEDULER_IN_API=false，不再往进程内调度器加任务）

与 API 的边界：**同一时刻只能有一个调度器在跑**。API 通过 RUN_SCHEDULER_IN_API 控制，
compose 里 api 设为 false、本服务独占。
"""

import asyncio
import logging
import signal
from datetime import datetime, timedelta

from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.services import job_store
from app.tasks.scheduler import (
    mark_stale_running_interrupted,
    run_old_product_advance_add_scan,
    set_scheduler,
    setup_scheduler,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("app.scheduler_service")

_registered: set[str] = set()


def _task_dict(p: dict) -> dict:
    return {
        "id": p["task_id"],
        "asin": p["asin"],
        "operator": p.get("operator"),
        "run_at": p["run_at"],
        "status": "scheduled",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "started_at": None,
        "finished_at": None,
        "stats": None,
        "error": None,
    }


async def _register_pending_singles(scheduler) -> int:
    """把 API 登记、尚未注册的定时私发任务加进调度器（幂等：已注册的跳过）。"""
    added = 0
    try:
        from app.api.v1.calculation import _run_single_notify_task

        for p in await job_store.pending_scheduled_singles():
            tid = p.get("task_id")
            if not tid or tid in _registered or not p.get("asin") or not p.get("run_at"):
                continue
            try:
                run_dt = datetime.fromisoformat(str(p["run_at"]))
            except ValueError:
                logger.warning("定时时间格式非法，跳过：task_id=%s run_at=%s", tid, p.get("run_at"))
                continue
            if run_dt <= datetime.now():
                continue
            scheduler.add_job(
                _run_single_notify_task,
                trigger=DateTrigger(run_date=run_dt),
                args=[_task_dict(p)],
                id=f"task_hall_single_{tid}",
                name=f"单ASIN私发 {p['asin']}",
                replace_existing=True,
                misfire_grace_time=600,
            )
            _registered.add(tid)
            added += 1
            logger.info("已注册定时私发任务：%s @ %s（task_id=%s）", p["asin"], run_dt, tid)
    except Exception as e:  # noqa: BLE001
        logger.error("注册定时任务失败: %s", e)
    return added


async def _register_pending_plans(scheduler) -> int:
    """把方案大厅登记的定时分析任务注册到独立调度器。"""
    added = 0
    try:
        from app.services.plan_hall import run_scheduled_plan_job

        for task in await job_store.pending_scheduled_plan_jobs():
            job_id = str(task.get("job_id") or "")
            if not job_id or job_id in _registered or not task.get("plan_id") or not task.get("run_at"):
                continue
            try:
                run_dt = datetime.fromisoformat(str(task["run_at"]))
            except ValueError:
                logger.warning("方案定时时间格式非法，跳过：job_id=%s run_at=%s", job_id, task.get("run_at"))
                continue
            if run_dt <= datetime.now():
                # 调度服务停机期间错过的方案任务：恢复后补跑，避免永久停留在 scheduled。
                run_dt = datetime.now() + timedelta(seconds=2)
            scheduler.add_job(
                run_scheduled_plan_job,
                trigger=DateTrigger(run_date=run_dt),
                args=[task],
                id=f"plan_analysis_{job_id}",
                name=f"方案分析 {task.get('plan_name') or task['plan_id']}",
                replace_existing=True,
                misfire_grace_time=600,
            )
            _registered.add(job_id)
            added += 1
            logger.info("已注册方案定时任务：%s @ %s（job_id=%s）", task.get("plan_name"), run_dt, job_id)
    except Exception as e:  # noqa: BLE001
        logger.error("注册方案定时任务失败: %s", e)
    return added


async def _register_advance_add_catchup(scheduler) -> bool:
    """调度服务晚于当天计划时间启动时，补跑一次提前加订分析。"""
    from datetime import date
    from sqlalchemy import func, select

    from app.config import settings
    from app.database import async_session_factory
    from app.models.old_product_advance_add import OldProductAdvanceAddResult

    hour, minute = (int(part) for part in settings.ADVANCE_ADD_SCAN_TIME.split(":"))
    now = datetime.now()
    if (now.hour, now.minute) < (hour, minute):
        return False
    async with async_session_factory() as session:
        count = (await session.execute(
            select(func.count())
            .select_from(OldProductAdvanceAddResult)
            .where(OldProductAdvanceAddResult.calc_date == date.today())
        )).scalar_one()
    if count:
        return False
    scheduler.add_job(
        run_old_product_advance_add_scan,
        trigger=DateTrigger(run_date=now + timedelta(seconds=2)),
        id="old_product_advance_add_catchup",
        name="老品提前加订错过09:00补跑",
        replace_existing=True,
        misfire_grace_time=600,
    )
    logger.warning("今日提前加订结果为空且已过 %02d:%02d，已安排补跑", hour, minute)
    return True


async def main() -> None:
    from app.services.sync_scheduler import (
        ensure_sync_automation,
        ensure_sync_schedules,
        reset_schedule_leases,
    )
    from app.database import async_session_factory
    from app.models.sync_runtime import DataRefreshState
    from sqlalchemy import update

    await ensure_sync_automation()
    await ensure_sync_schedules()
    released = await reset_schedule_leases()
    if released:
        logger.warning("启动清理遗留同步租约 %d 条", released)
    async with async_session_factory() as session:
        await session.execute(update(DataRefreshState).values(running_until=None))
        await session.commit()
    scheduler = setup_scheduler()
    set_scheduler(scheduler)
    scheduler.start()
    jobs = scheduler.get_jobs()
    logger.info("调度服务已启动：共 %d 个定时任务", len(jobs))
    for j in jobs:
        logger.info("  · %s | next_run=%s", j.name or j.id, getattr(j, "next_run_time", None))

    # 启动巡检（只清自己负责的那类任务，避免误标 API 正在跑的任务）
    n1 = await mark_stale_running_interrupted(0)
    n2 = await job_store.mark_orphan_running_interrupted(only_kinds=("task-hall-single", "plan-analysis"))
    logger.info("启动巡检：超时同步记录 %d 条、遗留定时任务 %d 条 标记为 interrupted", n1, n2)

    added = await _register_pending_singles(scheduler)
    logger.info("启动时恢复定时私发任务 %d 个", added)
    added_plans = await _register_pending_plans(scheduler)
    logger.info("启动时恢复方案定时任务 %d 个", added_plans)
    catchup_added = await _register_advance_add_catchup(scheduler)
    logger.info("启动时提前加订补跑任务：%s", "已安排" if catchup_added else "无需安排")

    # 定时轮询：API 新登记的定时任务由这里接管注册
    # 注意：AsyncIOScheduler 要求直接提交协程函数，不能用
    # lambda + create_task（执行器线程里没有 running loop，会 RuntimeError）
    async def _poll_pending_singles() -> None:
        await _register_pending_singles(scheduler)
        await _register_pending_plans(scheduler)

    scheduler.add_job(
        _poll_pending_singles,
        trigger=IntervalTrigger(seconds=30),
        id="b03_poll_pending_singles",
        name="轮询待注册的定时任务（30s）",
        replace_existing=True,
        max_instances=1,
    )

    stop = asyncio.Event()

    def _shutdown(*_args):
        logger.info("收到退出信号，准备关闭调度服务…")
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _shutdown)
        except NotImplementedError:  # Windows
            signal.signal(sig, _shutdown)
    await stop.wait()
    scheduler.shutdown(wait=False)
    logger.info("调度服务已停止")


if __name__ == "__main__":
    asyncio.run(main())
