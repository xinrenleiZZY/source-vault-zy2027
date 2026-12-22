"""方案大厅：方案解析、精确 ASIN 分析、按日报告与方案任务编排。"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.integrations.feishu import FeishuNotifier
from app.models.analysis_plan import AnalysisPlan, AnalysisPlanReport
from app.models.product import Product
from app.services import ai_eval, config_service, job_store
from app.services.calc.flow import get_daily_summary, run_single_calculation

logger = logging.getLogger(__name__)

MODE_LABELS = {"all": "全选", "multiple": "多选", "single": "单选"}
DIMENSIONS = (
    ("product_level", "product_level_mode", "product_levels_json"),
    ("life_cycle", "life_cycle_mode", "life_cycles_json"),
    ("operator", "operator_mode", "operators_json"),
    ("category", "category_mode", "categories_json"),
    ("asin", "asin_mode", "asins_json"),
)


def json_load_list(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if str(v).strip()]


def json_dump(values: list[str] | None) -> str:
    return json.dumps(list(dict.fromkeys(values or [])), ensure_ascii=False)


def normalize_mode(mode: str | None) -> str:
    value = (mode or "all").strip().lower()
    return value if value in MODE_LABELS else "all"


def _dimension_values(plan: AnalysisPlan, mode_attr: str, values_attr: str) -> tuple[str, list[str]]:
    mode = normalize_mode(getattr(plan, mode_attr, "all"))
    values = json_load_list(getattr(plan, values_attr, None))
    return mode, values


def plan_conditions(plan: AnalysisPlan) -> list:
    """方案维度项内 OR、维度间 AND；全选不增加筛选条件。"""
    conditions: list = []
    level_mode, levels = _dimension_values(plan, "product_level_mode", "product_levels_json")
    if level_mode != "all" and levels:
        conditions.append(func.upper(Product.product_level).in_([v.upper() for v in levels]))

    life_mode, life_cycles = _dimension_values(plan, "life_cycle_mode", "life_cycles_json")
    if life_mode != "all" and life_cycles:
        life_conditions = []
        for value in life_cycles:
            if value in ("未知", "__empty__"):
                life_conditions.append(or_(
                    Product.life_cycle.is_(None),
                    Product.life_cycle == "",
                    Product.life_cycle == "未知",
                ))
            else:
                life_conditions.append(Product.life_cycle == value)
        conditions.append(or_(*life_conditions))

    operator_mode, operators = _dimension_values(plan, "operator_mode", "operators_json")
    if operator_mode != "all" and operators:
        conditions.append(or_(*[
            Product.primary_operator.ilike(f"%{operator}%") for operator in operators
        ]))

    category_mode, categories = _dimension_values(plan, "category_mode", "categories_json")
    if category_mode != "all" and categories:
        conditions.append(Product.category.in_(categories))

    asin_mode, asins = _dimension_values(plan, "asin_mode", "asins_json")
    if asin_mode != "all" and asins:
        conditions.append(Product.asin.in_([value.upper() for value in asins]))
    return conditions


async def resolve_plan_products(
    session: AsyncSession,
    plan: AnalysisPlan,
    *,
    active_only: bool = True,
) -> list[Product]:
    query = select(Product)
    if active_only:
        query = query.where(Product.status == True)  # noqa: E712
    conditions = plan_conditions(plan)
    if conditions:
        query = query.where(*conditions)
    return list((await session.execute(query.order_by(Product.asin))).scalars().all())


async def resolve_plan_asins(
    session: AsyncSession,
    plan_id: int,
    *,
    active_only: bool = True,
) -> list[str]:
    plan = await session.get(AnalysisPlan, plan_id)
    if plan is None:
        return []
    return [p.asin for p in await resolve_plan_products(session, plan, active_only=active_only)]


def _dimension_payload(plan: AnalysisPlan, key: str, mode_attr: str, values_attr: str) -> dict:
    mode = normalize_mode(getattr(plan, mode_attr, "all"))
    values = json_load_list(getattr(plan, values_attr, None))
    return {
        "key": key,
        "mode": mode,
        "mode_label": MODE_LABELS[mode],
        "values": values,
    }


async def plan_to_dict(session: AsyncSession, plan: AnalysisPlan, *, include_count: bool = True) -> dict:
    conditions = plan_conditions(plan)
    count_query = select(func.count()).select_from(Product).where(Product.status == True)  # noqa: E712
    if conditions:
        count_query = count_query.where(*conditions)
    asin_count = ((await session.execute(count_query)).scalar() or 0) if include_count else None
    dimensions = {
        key: _dimension_payload(plan, key, mode_attr, values_attr)
        for key, mode_attr, values_attr in DIMENSIONS
    }
    return {
        "id": plan.id,
        "name": plan.name,
        "dimensions": dimensions,
        "asin_count": asin_count,
        "with_daily_report": plan.with_daily_report,
        "with_board_image": plan.with_board_image,
        "created_by": plan.created_by,
        "updated_by": plan.updated_by,
        "last_analyzed_at": plan.last_analyzed_at.isoformat() if plan.last_analyzed_at else None,
        "created_at": plan.created_at.isoformat() if plan.created_at else None,
        "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
    }


def _summary_for_plan(
    base_summary: dict,
    products: list[Product],
) -> dict:
    plan_asins = {p.asin for p in products}
    product_map = {p.asin: p for p in products}
    raw_results = [r for r in (base_summary.get("results") or []) if r.get("asin") in plan_asins]
    found = {str(r.get("asin")) for r in raw_results}
    for product in products:
        if product.asin in found:
            continue
        raw_results.append({
            "asin": product.asin,
            "product_name": product.product_name,
            "operator": product.operator,
            "primary_operator": product.primary_operator,
            "product_level": product.product_level,
            "purchase_level": "暂无结果",
            "purchase_score": None,
            "base_score": None,
            "suggested_qty": None,
            "inventory_days": None,
            "available_stock": product.afn_fulfillable_quantity,
            "replenishment_cycle": None,
            "purchase_trigger": "本次方案分析未生成结果",
            "ai_analysis": None,
        })

    actual_results = [r for r in raw_results if r.get("purchase_level") != "暂无结果"]
    immediate = sum(1 for r in actual_results if r.get("purchase_level") == "立即采购")
    observe = sum(1 for r in actual_results if r.get("purchase_level") == "观察")
    pause = sum(1 for r in actual_results if r.get("purchase_level") == "暂停")
    stockout = sum(
        1 for r in actual_results
        if r.get("inventory_days") is not None
        and r.get("replenishment_cycle") is not None
        and int(r["inventory_days"]) < int(r["replenishment_cycle"])
    )
    overstock = sum(
        1 for r in actual_results
        if r.get("inventory_days") is not None and int(r["inventory_days"]) > 90
    )

    existing_alerts = {
        str(a.get("asin")): a
        for a in (base_summary.get("top_alerts") or [])
        if a.get("asin") in plan_asins
    }
    for result in actual_results:
        asin = str(result.get("asin"))
        if asin in existing_alerts or result.get("purchase_level") not in ("立即采购", "观察"):
            continue
        product = product_map.get(asin)
        existing_alerts[asin] = {
            **result,
            "alert_type": result.get("purchase_level"),
            "alert_reason": result.get("purchase_trigger"),
            "profit_rate": getattr(product, "profit_rate", None),
        }
    alerts = list(existing_alerts.values())
    level_order = {"立即采购": 0, "观察": 1, "断货风险": 2}
    alerts.sort(key=lambda a: (
        level_order.get(str(a.get("alert_type") or ""), 3),
        -(float(a.get("purchase_score") or 0)),
    ))

    cost_summary = {"sea": 0, "air": 0, "express": 0, "all_loss": 0, "total": 0}
    for result in actual_results:
        channels = (result.get("cost_table") or {}).get("channels") or {}
        if channels:
            cost_summary["total"] += 1
            for mode in ("sea", "air", "express"):
                if (channels.get(mode) or {}).get("profitable"):
                    cost_summary[mode] += 1
            if not (result.get("cost_table") or {}).get("all_profitable"):
                cost_summary["all_loss"] += 1

    return {
        **base_summary,
        "calc_date": date.today().isoformat(),
        "total_asins": len(products),
        "result_count": len(actual_results),
        "immediate_count": immediate,
        "observe_count": observe,
        "pause_count": pause,
        "stockout_count": stockout,
        "overstock_count": overstock,
        "cost_summary": cost_summary,
        "top_alerts": alerts[:12],
        "results": raw_results,
    }


async def _adopted_history(session: AsyncSession, plan_id: int) -> list[dict]:
    rows = (await session.execute(
        select(AnalysisPlanReport)
        .where(AnalysisPlanReport.plan_id == plan_id, AnalysisPlanReport.adopted == True)  # noqa: E712
        .order_by(AnalysisPlanReport.analysis_date.desc())
        .limit(5)
    )).scalars().all()
    return [
        {
            "日期": row.analysis_date.isoformat(),
            "AI总结": row.ai_summary,
            "采纳人": row.adopted_by,
            "采纳备注": row.adoption_note,
            "立即采购": row.immediate_count,
            "观察": row.observe_count,
            "暂停": row.pause_count,
            "断货风险": row.stockout_count,
        }
        for row in rows
    ]


async def build_and_store_report(
    session: AsyncSession,
    plan: AnalysisPlan,
    products: list[Product],
    *,
    source_job_id: str | None = None,
    success_count: int = 0,
    failed_count: int = 0,
) -> AnalysisPlanReport:
    base = await get_daily_summary(session, include_results=True)
    summary = _summary_for_plan(base, products)
    history = await _adopted_history(session, plan.id)
    if ai_eval.ai_enabled():
        summary = await ai_eval.generate_plan_report_ai(
            summary,
            session,
            plan_id=plan.id,
            plan_name=plan.name,
            adopted_history=history,
        )
    else:
        summary["ai_summary"] = (
            f"方案 {plan.name} 共 {summary['total_asins']} 个 ASIN，"
            f"立即采购 {summary['immediate_count']}、观察 {summary['observe_count']}、"
            f"暂停 {summary['pause_count']}，断货风险 {summary['stockout_count']}。"
            "AI 当前未启用，已保留完整规则分析结果。"
        )

    analysis_date = date.today()
    report = (await session.execute(
        select(AnalysisPlanReport).where(
            AnalysisPlanReport.plan_id == plan.id,
            AnalysisPlanReport.analysis_date == analysis_date,
        )
    )).scalar_one_or_none()
    if report is None:
        report = AnalysisPlanReport(plan_id=plan.id, analysis_date=analysis_date)
        session.add(report)
    report.data_date = date.fromisoformat(str(summary.get("data_date") or analysis_date)) \
        if summary.get("data_date") else analysis_date
    report.total_asins = int(summary.get("total_asins") or 0)
    report.result_count = int(summary.get("result_count") or 0)
    report.immediate_count = int(summary.get("immediate_count") or 0)
    report.observe_count = int(summary.get("observe_count") or 0)
    report.pause_count = int(summary.get("pause_count") or 0)
    report.stockout_count = int(summary.get("stockout_count") or 0)
    report.overstock_count = int(summary.get("overstock_count") or 0)
    report.success_count = success_count
    report.failed_count = failed_count
    report.summary_json = json.dumps(summary, ensure_ascii=False, default=str)
    report.ai_summary = summary.get("ai_summary")
    report.source_job_id = source_job_id
    plan.last_analyzed_at = datetime.now()
    await session.flush()
    return report


async def send_plan_report(
    summary: dict,
    *,
    with_image: bool = False,
    report_url: str | None = None,
) -> dict:
    async with async_session_factory() as session:
        whitelist = await config_service.get_param(session, "feishu_group_whitelist") or ""
    chat_ids = [item.strip() for item in str(whitelist).split(",") if item.strip()]
    notifier = FeishuNotifier(chat_ids=chat_ids or None)
    if not notifier.app_mode and not notifier.webhook_url:
        return {"sent": False, "reason": "飞书通知未配置", "image_sent": False}
    sent = await notifier.send_daily_report(summary)
    image_sent = False
    if sent and with_image and notifier.app_mode and report_url:
        try:
            from app.services.report_image import generate_and_send

            image_sent = await generate_and_send(notifier, url=report_url)
        except Exception as e:  # noqa: BLE001
            logger.error("方案大屏图片发送失败: %s", e)
    return {
        "sent": sent,
        "image_sent": image_sent,
        "total_asins": summary.get("total_asins"),
        "immediate_count": summary.get("immediate_count"),
        "observe_count": summary.get("observe_count"),
        "pause_count": summary.get("pause_count"),
    }


def _report_url(plan_id: int, report_date: date) -> str:
    from app.config import settings

    base = (getattr(settings, "REPORT_IMAGE_URL", "") or "http://auto_replenish_web:8000/board").rstrip("/")
    origin = base.split("/board", 1)[0] or "http://auto_replenish_web:8000"
    return f"{origin}/plans/{plan_id}?report_date={report_date.isoformat()}&sso_checked=1"


async def execute_plan_analysis(
    job_id: str,
    plan_id: int,
    *,
    with_report: bool | None = None,
    with_image: bool | None = None,
    operator: str | None = None,
) -> dict:
    """执行一个方案任务：精确计算方案 ASIN -> 固化日报 -> 可选推送/大屏图。"""
    job = {
        "job_id": job_id,
        "kind": "plan-analysis",
        "status": "running",
        "operator": operator,
        "params": {"plan_id": plan_id},
        "stats": None,
        "error": None,
        "progress": {"total": 0, "done": 0, "percent": 0, "current_asin": None, "stage": "解析方案范围"},
    }
    await job_store.save_calc_job(job)
    try:
        async with async_session_factory() as session:
            plan = await session.get(AnalysisPlan, plan_id)
            if plan is None:
                raise RuntimeError("方案不存在")
            plan_name = plan.name
            report_daily = plan.with_daily_report if with_report is None else with_report
            report_image = plan.with_board_image if with_image is None else with_image
            products = await resolve_plan_products(session, plan)
        if not products:
            raise RuntimeError("方案当前没有匹配的在售 ASIN，请检查筛选条件")
        job["params"].update({
            "plan_id": plan_id,
            "plan_name": plan_name,
            "with_report": report_daily,
            "with_image": report_image,
        })
        job["progress"].update({
            "total": len(products),
            "stage": f"精确计算 {len(products)} 个方案 ASIN",
        })
        await job_store.save_calc_job(job)

        try:
            from app.tasks.sync_tasks import sync_purchase_order_items

            job["progress"]["stage"] = "同步采购单产品明细"
            await job_store.save_calc_job(job)
            await sync_purchase_order_items(mode="recent30")
        except Exception as e:  # noqa: BLE001
            logger.error("方案分析同步采购单产品明细失败: %s", e)

        done = 0
        success = 0
        failed = 0
        semaphore = asyncio.Semaphore(5)
        errors: list[dict] = []

        async def _calc_one(product: Product) -> None:
            nonlocal done, success, failed
            async with semaphore:
                try:
                    async with async_session_factory() as calc_session:
                        result = await run_single_calculation(product.asin, calc_session)
                        await calc_session.commit()
                    if result.get("error"):
                        raise RuntimeError(str(result.get("error")))
                    success += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    errors.append({"asin": product.asin, "error": str(e)})
                done += 1
                job["progress"].update({
                    "done": done,
                    "percent": round(done / max(len(products), 1) * 100),
                    "current_asin": product.asin,
                    "stage": f"计算 {done}/{len(products)}",
                })
                if done == len(products) or done % 5 == 0:
                    await job_store.save_calc_job(job)

        await asyncio.gather(*[asyncio.create_task(_calc_one(p)) for p in products])
        job["progress"]["stage"] = "生成方案 AI 总结"
        await job_store.save_calc_job(job)
        async with async_session_factory() as report_session:
            plan = await report_session.get(AnalysisPlan, plan_id)
            if plan is None:
                raise RuntimeError("方案已删除，无法保存分析结果")
            report = await build_and_store_report(
                report_session,
                plan,
                products,
                source_job_id=job_id,
                success_count=success,
                failed_count=failed,
            )
            await report_session.commit()
            summary = json.loads(report.summary_json or "{}")
            report_date = report.analysis_date
        push_result = None
        if report_daily:
            job["progress"]["stage"] = "推送方案日报"
            await job_store.save_calc_job(job)
            push_result = await send_plan_report(
                summary,
                with_image=report_image,
                report_url=_report_url(plan_id, report_date),
            )
        result = {
            "plan_id": plan_id,
            "plan_name": plan_name,
            "report_date": report_date.isoformat(),
            "calc": {
                "total": len(products),
                "success": success,
                "failed": failed,
                "immediate": summary.get("immediate_count"),
                "observe": summary.get("observe_count"),
                "pause": summary.get("pause_count"),
            },
            "report": push_result,
            "errors": errors[:20],
        }
        job["stats"] = result
        job["status"] = "done"
        job["progress"].update({"percent": 100, "current_asin": None, "stage": None})
        return result
    except Exception as e:  # noqa: BLE001
        job["status"] = "failed"
        job["error"] = str(e)
        logger.exception("方案分析任务失败 job_id=%s plan_id=%s", job_id, plan_id)
        raise
    finally:
        if job.get("status") == "running":
            job["status"] = "failed"
        await job_store.save_calc_job(job)


async def run_scheduled_plan_job(task: dict) -> None:
    plan_id = int(task.get("plan_id") or 0)
    if not plan_id:
        return
    await execute_plan_analysis(
        str(task["job_id"]),
        plan_id,
        with_report=task.get("with_report"),
        with_image=task.get("with_image"),
        operator=task.get("operator"),
    )


def report_to_dict(report: AnalysisPlanReport, *, include_summary: bool = False) -> dict:
    summary = json.loads(report.summary_json or "{}") if report.summary_json else {}
    payload = {
        "id": report.id,
        "plan_id": report.plan_id,
        "analysis_date": report.analysis_date.isoformat(),
        "data_date": report.data_date.isoformat() if report.data_date else None,
        "total_asins": report.total_asins,
        "result_count": report.result_count,
        "immediate_count": report.immediate_count,
        "observe_count": report.observe_count,
        "pause_count": report.pause_count,
        "stockout_count": report.stockout_count,
        "overstock_count": report.overstock_count,
        "success_count": report.success_count,
        "failed_count": report.failed_count,
        "ai_summary": report.ai_summary,
        "adopted": report.adopted,
        "adopted_at": report.adopted_at.isoformat() if report.adopted_at else None,
        "adopted_by": report.adopted_by,
        "adoption_note": report.adoption_note,
        "source_job_id": report.source_job_id,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "updated_at": report.updated_at.isoformat() if report.updated_at else None,
    }
    if include_summary:
        payload["summary"] = summary
    return payload
