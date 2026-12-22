# -*- coding: utf-8 -*-
"""同步日志页的两个「一键」流程：基础数据刷新 / 全量分析并发送日报

与每天 09:00 主流程（app/tasks/scheduler.py::run_daily_flow）同口径：

    数据同步（「一键全量同步」负责）→ 基础数据刷新 → 全量计算 → 生成并推送日报

两个流程各自在 sync_logs 写一行 level="task" 记录（step 字段实时写进度），
与「一键全量同步」（sync_type="daily_full"）一致，供同步日志页轮询展示；
同时返回结构化结果，便于接口直接回给前端。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime

from app.database import async_session_factory
from app.models.sync_log import SyncLog

logger = logging.getLogger(__name__)

# sync_logs.sync_type（同步日志页按钮/进程行文案据此展示）
FOUNDATION_SYNC_TYPE = "foundation_refresh"
FULL_ANALYSIS_SYNC_TYPE = "full_analysis_report"

# 进度落库节流（秒）：全量计算每个 ASIN 都回写会刷屏，按间隔落一次
_PROGRESS_FLUSH_SECONDS = 10.0


async def _start_log(sync_type: str, step: str) -> int:
    async with async_session_factory() as session:
        row = SyncLog(sync_type=sync_type, status="running", level="task", step=step, source="manual")
        session.add(row)
        await session.commit()
        return row.id


async def _update_log(row_id: int, *, step: str | None = None, status: str | None = None,
                      total: int | None = None, success: int | None = None,
                      error: str | None = None, stats: dict | None = None,
                      finished: bool = False) -> None:
    async with async_session_factory() as session:
        row = await session.get(SyncLog, row_id)
        if row is None:
            return
        if step is not None:
            row.step = step[:40]
        if status is not None:
            row.status = status
        if total is not None:
            row.total_count = total
        if success is not None:
            row.success_count = success
        if error is not None:
            row.error_message = error[:2000]
        if stats is not None:
            row.stats_json = json.dumps(stats, ensure_ascii=False, default=str)[:60000]
        if finished:
            row.completed_at = datetime.now()
            if row.started_at:
                row.duration_ms = int((row.completed_at - row.started_at).total_seconds() * 1000)
        session.add(row)
        await session.commit()


async def refresh_foundation_only() -> dict:
    """一键刷新数据：基础数据刷新（新老品 → 等级 → 节日 → 生命周期 → 语义分类）

    不抓外部数据，只按当前库内数据重算派生字段；对应每天 09:00 主流程里的
    refresh_foundation 那一步（任务大厅/手动单ASIN 触发都**不**做这一步）。
    """
    from app.services.foundation import refresh_foundation

    row_id = await _start_log(FOUNDATION_SYNC_TYPE, "正在刷新：新老品/等级/节日/生命周期")
    t0 = time.monotonic()
    try:
        async with async_session_factory() as session:
            stats = await refresh_foundation(session)
    except Exception as e:  # noqa: BLE001
        logger.error("基础数据刷新失败: %s", e)
        await _update_log(row_id, status="failed", error=f"{type(e).__name__}: {e}",
                          step="失败", finished=True)
        return {"ok": False, "error": str(e)}

    stats = stats or {}
    total = int(stats.get("total") or 0)
    await _update_log(row_id, status="success", step="完成", total=total, success=total,
                      stats=stats, finished=True)
    logger.info("一键刷新数据完成: %s（耗时 %.1fs）", stats, time.monotonic() - t0)
    return {"ok": True, "stats": stats}


async def push_daily_report(*, with_image: bool = True, levels: str | None = None) -> dict:
    """生成日报（含 AI 总结）并推送飞书 —— 与 /calculation/daily-report/push 同口径

    群白名单取参数 feishu_group_whitelist；飞书未配置时返回 sent=False 而不是抛错，
    供「一键全量分析并发送日报」这种长流程把"计算成功但没推出去"如实报出来。
    """
    from app.integrations.feishu import FeishuNotifier
    from app.services import ai_eval, config_service
    from app.tasks.calculation_tasks import get_daily_summary

    async with async_session_factory() as session:
        summary = await get_daily_summary(session, levels=levels)
        if ai_eval.ai_enabled():
            try:
                summary = await ai_eval.generate_daily_report_ai(summary, session)
            except Exception as e:  # noqa: BLE001
                logger.warning("AI 日报生成失败，使用规则日报推送: %s", e)
        whitelist = await config_service.get_param(session, "feishu_group_whitelist") or ""

    chat_ids = [c.strip() for c in str(whitelist).split(",") if c.strip()]
    notifier = FeishuNotifier(chat_ids=chat_ids or None)
    if not notifier.app_mode and not notifier.webhook_url:
        logger.warning("飞书通知未配置，跳过日报推送")
        return {"sent": False, "reason": "飞书通知未配置（FEISHU_* 环境变量为空）"}

    ok = await notifier.send_daily_report(summary)
    image_ok = False
    if ok and with_image and notifier.app_mode:
        try:
            from app.services.report_image import generate_and_send

            image_ok = await generate_and_send(notifier)
        except Exception as e:  # noqa: BLE001
            logger.error("日报大屏图片发送失败: %s", e)

    return {
        "sent": bool(ok),
        "image_sent": bool(image_ok),
        "total_asins": summary.get("total_asins"),
        "immediate_count": summary.get("immediate_count"),
        "observe_count": summary.get("observe_count"),
        "pause_count": summary.get("pause_count"),
    }


async def run_full_analysis_and_report(*, with_report: bool = True, with_image: bool = True,
                                       levels: str | None = None) -> dict:
    """一键全量分析并发送日报：全量计算（所有启用产品）→ 生成并推送日报

    · 计算走 run_due_calculation(force=True)：忽略等级频率（当前 S/A/B/C/D 频率已按
      "每天全部产品"配置），也忽略日报生命周期过滤，确保"全量"；
    · force 模式同时跳过数据门禁，因此在日志/返回里显式标注"全量重算（忽略频率）"；
    · 推送失败不影响计算结果落库，两者都写进这一行的 stats_json。
    """
    from app.tasks.calculation_tasks import run_due_calculation

    row_id = await _start_log(FULL_ANALYSIS_SYNC_TYPE, "全量计算：准备中")
    progress = {"total": 0, "done": 0, "percent": 0, "current_asin": None}
    stop = asyncio.Event()

    async def _flush_progress() -> None:
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=_PROGRESS_FLUSH_SECONDS)
            except asyncio.TimeoutError:
                pass
            if stop.is_set():
                return
            current = f"（{progress['current_asin']}）" if progress.get("current_asin") else ""
            await _update_log(row_id, step=f"全量计算：{progress['done']}/{progress['total']}{current}")

    flusher = asyncio.create_task(_flush_progress())
    t0 = time.monotonic()
    try:
        stats = await run_due_calculation(force=True, progress=progress)
    except Exception as e:  # noqa: BLE001
        logger.error("全量计算失败: %s", e)
        stop.set()
        await asyncio.gather(flusher, return_exceptions=True)
        await _update_log(row_id, status="failed", error=f"{type(e).__name__}: {e}",
                          step="计算失败", finished=True)
        return {"ok": False, "error": str(e)}
    finally:
        stop.set()
        await asyncio.gather(flusher, return_exceptions=True)

    calc_stats = {k: stats.get(k) for k in
                  ("total", "due", "skipped", "success", "failed", "immediate", "observe", "pause")}
    await _update_log(row_id, total=int(stats.get("due") or 0), success=int(stats.get("success") or 0),
                      step=f"计算完成：成功 {calc_stats['success']} / 失败 {calc_stats['failed']}")

    report: dict = {"sent": False, "reason": "未请求推送（with_report=false）"}
    if with_report:
        await _update_log(row_id, step="生成并推送日报…")
        try:
            report = await push_daily_report(with_image=with_image, levels=levels)
        except Exception as e:  # noqa: BLE001
            logger.error("日报生成/推送失败: %s", e)
            report = {"sent": False, "reason": f"{type(e).__name__}: {e}"}

    errors = stats.get("errors") or []
    failed = int(calc_stats.get("failed") or 0)
    if failed and failed < int(calc_stats.get("due") or 0):
        status = "partial"
    elif failed:
        status = "failed"
    else:
        status = "success"

    # 错误信息：优先报计算失败明细；其次报日报没推出去的原因
    if failed:
        error_text = f"计算失败 {failed} 个，例如：{errors[:3]}"
    elif with_report and not report.get("sent"):
        error_text = f"日报未推送：{report.get('reason') or '未知原因'}"
    else:
        error_text = None

    await _update_log(
        row_id, status=status, step="完成", error=error_text,
        stats={"calc": calc_stats, "report": report, "elapsed_sec": round(time.monotonic() - t0, 1)},
        finished=True,
    )
    logger.info("一键全量分析并发送日报完成: calc=%s report=%s", calc_stats, report)
    return {"ok": True, "calc": calc_stats, "report": report}
