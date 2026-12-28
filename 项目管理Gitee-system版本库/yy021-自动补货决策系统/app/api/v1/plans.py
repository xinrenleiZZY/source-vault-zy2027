"""方案大厅 API。"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.analysis_plan import AnalysisPlan, AnalysisPlanReport
from app.models.product import Product
from app.services import job_store
from app.security import current_login_name
from app.services.plan_hall import (
    MODE_LABELS,
    execute_plan_analysis,
    json_dump,
    json_load_list,
    normalize_mode,
    plan_to_dict,
    report_to_dict,
    resolve_plan_products,
)

router = APIRouter()
logger = logging.getLogger(__name__)


class PlanPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    product_level_mode: str = "all"
    product_levels: list[str] = Field(default_factory=list)
    life_cycle_mode: str = "all"
    life_cycles: list[str] = Field(default_factory=list)
    operator_mode: str = "all"
    operators: list[str] = Field(default_factory=list)
    category_mode: str = "all"
    categories: list[str] = Field(default_factory=list)
    asin_mode: str = "all"
    asins: list[str] = Field(default_factory=list)
    with_daily_report: bool = True
    with_board_image: bool = False
    operator: Optional[str] = None


class PlanAsinCandidatePayload(BaseModel):
    product_level_mode: str = "all"
    product_levels: list[str] = Field(default_factory=list)
    life_cycle_mode: str = "all"
    life_cycles: list[str] = Field(default_factory=list)
    operator_mode: str = "all"
    operators: list[str] = Field(default_factory=list)
    category_mode: str = "all"
    categories: list[str] = Field(default_factory=list)
    keyword: Optional[str] = None
    exclude_asins: list[str] = Field(default_factory=list)
    skip: int = Field(0, ge=0)
    limit: int = Field(50, ge=1, le=200)


class PlanTaskPayload(BaseModel):
    mode: str = "immediate"
    run_at: Optional[str] = None
    operator: Optional[str] = None
    with_daily_report: Optional[bool] = None
    with_board_image: Optional[bool] = None


class AdoptPlanReportPayload(BaseModel):
    adopted: bool = True
    operator: Optional[str] = None
    note: Optional[str] = None


def _plain(values: list[str]) -> list[str]:
    return list(dict.fromkeys(
        str(value or "").strip()
        for value in values
        if str(value or "").strip()
    ))


def _validate_dimension(name: str, mode: str, values: list[str]) -> tuple[str, list[str]]:
    normalized = normalize_mode(mode)
    items = _plain(values)
    if normalized == "all":
        return normalized, []
    if not items:
        raise HTTPException(status_code=400, detail=f"{name}选择「{MODE_LABELS[normalized]}」时至少需要一项")
    if normalized == "single" and len(items) != 1:
        raise HTTPException(status_code=400, detail=f"{name}选择「单选」时只能保留一项")
    return normalized, items


def _payload_values(data: PlanPayload) -> dict:
    dimensions = {
        "产品等级": _validate_dimension("产品等级", data.product_level_mode, data.product_levels),
        "生命周期": _validate_dimension("生命周期", data.life_cycle_mode, data.life_cycles),
        "负责人": _validate_dimension("负责人", data.operator_mode, data.operators),
        "分类": _validate_dimension("分类", data.category_mode, data.categories),
        "ASIN": _validate_dimension("ASIN", data.asin_mode, data.asins),
    }
    return {
        "product_level_mode": dimensions["产品等级"][0],
        "product_levels_json": json_dump(dimensions["产品等级"][1]),
        "life_cycle_mode": dimensions["生命周期"][0],
        "life_cycles_json": json_dump(dimensions["生命周期"][1]),
        "operator_mode": dimensions["负责人"][0],
        "operators_json": json_dump(dimensions["负责人"][1]),
        "category_mode": dimensions["分类"][0],
        "categories_json": json_dump(dimensions["分类"][1]),
        "asin_mode": dimensions["ASIN"][0],
        "asins_json": json_dump([value.upper() for value in dimensions["ASIN"][1]]),
    }


async def _get_plan(session: AsyncSession, plan_id: int) -> AnalysisPlan:
    plan = await session.get(AnalysisPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="方案不存在")
    return plan


@router.get("/options")
async def plan_options(session: AsyncSession = Depends(get_session)):
    """创建方案时的候选人选项。ASIN 由产品搜索复用 /products 接口。"""
    operators = [
        row[0] for row in (await session.execute(
            select(Product.primary_operator)
            .where(Product.status == True, Product.primary_operator.isnot(None), Product.primary_operator != "")  # noqa: E712
            .distinct()
            .order_by(Product.primary_operator)
        )).all()
        if row[0]
    ]
    categories = [
        row[0] for row in (await session.execute(
            select(Product.category)
            .where(Product.status == True, Product.category.isnot(None), Product.category != "")  # noqa: E712
            .distinct()
            .order_by(Product.category)
        )).all()
        if row[0]
    ]
    life_cycles = [
        row[0] for row in (await session.execute(
            select(Product.life_cycle)
            .where(Product.status == True, Product.life_cycle.isnot(None), Product.life_cycle != "")  # noqa: E712
            .distinct()
            .order_by(Product.life_cycle)
        )).all()
        if row[0]
    ]
    return {
        "product_levels": ["S", "A", "B", "C", "D"],
        "life_cycles": sorted(set(life_cycles) | {"启动期", "增长期", "热卖期", "成熟期", "下降期", "未知"}),
        "operators": operators,
        "categories": categories,
    }


@router.post("/asin-candidates")
async def plan_asin_candidates(
    data: PlanAsinCandidatePayload,
    session: AsyncSession = Depends(get_session),
):
    """按前四个维度返回 ASIN 可选列表，并排除已选 ASIN。"""
    levels = _validate_dimension("产品等级", data.product_level_mode, data.product_levels)
    life_cycles = _validate_dimension("生命周期", data.life_cycle_mode, data.life_cycles)
    operators = _validate_dimension("负责人", data.operator_mode, data.operators)
    categories = _validate_dimension("分类", data.category_mode, data.categories)
    draft = AnalysisPlan(
        name="__asin_candidate_scope__",
        product_level_mode=levels[0],
        product_levels_json=json_dump(levels[1]),
        life_cycle_mode=life_cycles[0],
        life_cycles_json=json_dump(life_cycles[1]),
        operator_mode=operators[0],
        operators_json=json_dump(operators[1]),
        category_mode=categories[0],
        categories_json=json_dump(categories[1]),
        asin_mode="all",
        asins_json="[]",
    )
    from app.services.plan_hall import plan_conditions

    conditions = plan_conditions(draft)
    query = select(Product).where(Product.status == True)  # noqa: E712
    if conditions:
        query = query.where(*conditions)
    keyword = (data.keyword or "").strip()
    if keyword:
        like = f"%{keyword}%"
        query = query.where(or_(
            Product.asin.ilike(like),
            Product.product_name.ilike(like),
            Product.category.ilike(like),
        ))
    excluded = [value.strip().upper() for value in data.exclude_asins if value.strip()]
    if excluded:
        query = query.where(Product.asin.notin_(excluded))
    total = (await session.execute(select(func.count()).select_from(query.subquery()))).scalar() or 0
    rows = (await session.execute(
        query.order_by(Product.asin).offset(data.skip).limit(data.limit)
    )).scalars().all()
    return {
        "total": total,
        "skip": data.skip,
        "limit": data.limit,
        "items": [
            {
                "asin": product.asin,
                "product_name": product.product_name,
                "product_level": product.product_level,
                "life_cycle": product.life_cycle,
                "primary_operator": product.primary_operator,
                "category": product.category,
            }
            for product in rows
        ],
    }


@router.get("")
async def list_plans(session: AsyncSession = Depends(get_session)):
    plans = (await session.execute(
        select(AnalysisPlan).order_by(AnalysisPlan.updated_at.desc(), AnalysisPlan.id.desc())
    )).scalars().all()
    return {
        "items": [await plan_to_dict(session, plan) for plan in plans],
        "total": len(plans),
    }


@router.post("")
async def create_plan(data: PlanPayload, session: AsyncSession = Depends(get_session)):
    name = data.name.strip()
    exists = (await session.execute(
        select(AnalysisPlan.id).where(func.lower(AnalysisPlan.name) == name.lower())
    )).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail=f"方案名称「{name}」已存在")
    plan = AnalysisPlan(
        name=name,
        created_by=(data.operator or "").strip() or "system",
        updated_by=(data.operator or "").strip() or "system",
        with_daily_report=data.with_daily_report,
        with_board_image=data.with_board_image,
        **_payload_values(data),
    )
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return await plan_to_dict(session, plan)


@router.get("/{plan_id}")
async def get_plan(plan_id: int, session: AsyncSession = Depends(get_session)):
    plan = await _get_plan(session, plan_id)
    return await plan_to_dict(session, plan)


@router.put("/{plan_id}")
async def update_plan(plan_id: int, data: PlanPayload, session: AsyncSession = Depends(get_session)):
    plan = await _get_plan(session, plan_id)
    name = data.name.strip()
    duplicate = (await session.execute(
        select(AnalysisPlan.id).where(
            func.lower(AnalysisPlan.name) == name.lower(),
            AnalysisPlan.id != plan_id,
        )
    )).scalar_one_or_none()
    if duplicate:
        raise HTTPException(status_code=409, detail=f"方案名称「{name}」已存在")
    for key, value in _payload_values(data).items():
        setattr(plan, key, value)
    plan.name = name
    plan.with_daily_report = data.with_daily_report
    plan.with_board_image = data.with_board_image
    plan.updated_by = (data.operator or "").strip() or plan.updated_by or "system"
    await session.commit()
    await session.refresh(plan)
    return await plan_to_dict(session, plan)


@router.delete("/{plan_id}")
async def delete_plan(plan_id: int, session: AsyncSession = Depends(get_session)):
    plan = await _get_plan(session, plan_id)
    await session.execute(delete(AnalysisPlanReport).where(AnalysisPlanReport.plan_id == plan_id))
    await session.delete(plan)
    await session.commit()
    return {"message": f"方案「{plan.name}」已删除"}


@router.get("/{plan_id}/estimate")
async def estimate_plan(
    plan_id: int,
    session: AsyncSession = Depends(get_session),
):
    plan = await _get_plan(session, plan_id)
    products = await resolve_plan_products(session, plan)
    # 与当前 5 路并发的经验值一致；至少 15 秒，给同步和报告生成预留时间。
    estimated_seconds = max(15, int(len(products) * 2.5 / 5) + 10)
    return {
        "plan_id": plan.id,
        "plan_name": plan.name,
        "asin_count": len(products),
        "estimated_seconds": estimated_seconds,
        "estimated_minutes": max(1, round(estimated_seconds / 60)),
        "asins": [product.asin for product in products[:100]],
    }


@router.post("/{plan_id}/tasks")
async def create_plan_task(
    request: Request,
    plan_id: int,
    data: PlanTaskPayload,
    session: AsyncSession = Depends(get_session),
):
    plan = await _get_plan(session, plan_id)
    products = await resolve_plan_products(session, plan)
    if not products:
        raise HTTPException(status_code=400, detail="方案当前没有匹配的在售 ASIN")
    mode = (data.mode or "immediate").strip().lower()
    if mode not in ("immediate", "scheduled"):
        raise HTTPException(status_code=400, detail="执行方式仅支持 immediate 或 scheduled")
    run_at = (data.run_at or "").strip() or None
    if mode == "scheduled":
        if not run_at:
            raise HTTPException(status_code=400, detail="定时执行必须填写执行时间")
        try:
            run_dt = datetime.fromisoformat(run_at)
        except ValueError:
            raise HTTPException(status_code=400, detail="定时时间格式不正确，应为 ISO 时间")
        if run_dt <= datetime.now():
            raise HTTPException(status_code=400, detail="定时时间需晚于当前时间")

    job_id = uuid.uuid4().hex[:12]
    with_report = plan.with_daily_report if data.with_daily_report is None else data.with_daily_report
    with_image = plan.with_board_image if data.with_board_image is None else data.with_board_image
    params = {
        "plan_id": plan.id,
        "plan_name": plan.name,
        "run_at": run_at,
        "with_report": with_report,
        "with_image": with_image and with_report,
        "asin_count": len(products),
    }
    if mode == "scheduled":
        await job_store.create_job_record(
            job_id=job_id,
            kind="plan-analysis",
            status="scheduled",
            params=params,
            operator=(data.operator or "").strip() or None,
            created_by=current_login_name(request),
            progress={"total": len(products), "done": 0, "percent": 0, "stage": "等待定时执行"},
        )
        from app.services.audit_service import bind_job_to_request

        bind_job_to_request(request, job_id)
        return {
            "message": f"方案任务已登记，将于 {run_at.replace('T', ' ')[:16]} 执行",
            "job_id": job_id,
            "status": "scheduled",
            "asin_count": len(products),
        }

    await job_store.create_job_record(
        job_id=job_id,
        kind="plan-analysis",
        status="running",
        params=params,
        operator=(data.operator or "").strip() or None,
        created_by=current_login_name(request),
        progress={"total": len(products), "done": 0, "percent": 0, "stage": "任务已提交"},
    )

    async def _run() -> None:
        try:
            await execute_plan_analysis(
                job_id,
                plan.id,
                with_report=with_report,
                with_image=with_image,
                operator=(data.operator or "").strip() or None,
            )
        except Exception:  # noqa: BLE001
            pass

    asyncio.create_task(_run())
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": "方案任务已提交",
        "job_id": job_id,
        "status": "running",
        "asin_count": len(products),
    }


@router.get("/{plan_id}/reports")
async def list_plan_reports(plan_id: int, session: AsyncSession = Depends(get_session)):
    await _get_plan(session, plan_id)
    reports = (await session.execute(
        select(AnalysisPlanReport)
        .where(AnalysisPlanReport.plan_id == plan_id)
        .order_by(AnalysisPlanReport.analysis_date.desc())
    )).scalars().all()
    return {"items": [report_to_dict(report) for report in reports]}


@router.get("/{plan_id}/reports/latest")
async def latest_plan_report(plan_id: int, session: AsyncSession = Depends(get_session)):
    await _get_plan(session, plan_id)
    report = (await session.execute(
        select(AnalysisPlanReport)
        .where(AnalysisPlanReport.plan_id == plan_id)
        .order_by(AnalysisPlanReport.analysis_date.desc())
        .limit(1)
    )).scalar_one_or_none()
    return {"report": report_to_dict(report, include_summary=True) if report else None}


@router.get("/{plan_id}/reports/{analysis_date}")
async def get_plan_report(
    plan_id: int,
    analysis_date: date,
    session: AsyncSession = Depends(get_session),
):
    await _get_plan(session, plan_id)
    report = (await session.execute(
        select(AnalysisPlanReport).where(
            AnalysisPlanReport.plan_id == plan_id,
            AnalysisPlanReport.analysis_date == analysis_date,
        )
    )).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail=f"{analysis_date.isoformat()} 暂无方案报告")
    return report_to_dict(report, include_summary=True)


@router.post("/{plan_id}/reports/{analysis_date}/adopt")
async def adopt_plan_report(
    plan_id: int,
    analysis_date: date,
    data: AdoptPlanReportPayload,
    session: AsyncSession = Depends(get_session),
):
    await _get_plan(session, plan_id)
    report = (await session.execute(
        select(AnalysisPlanReport).where(
            AnalysisPlanReport.plan_id == plan_id,
            AnalysisPlanReport.analysis_date == analysis_date,
        )
    )).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="方案报告不存在")
    report.adopted = data.adopted
    if data.adopted:
        report.adopted_at = datetime.now()
        report.adopted_by = (data.operator or "").strip() or "未署名"
        report.adoption_note = (data.note or "").strip() or None
    else:
        report.adopted_at = None
        report.adopted_by = None
        report.adoption_note = None
    await session.commit()
    await session.refresh(report)
    return report_to_dict(report)
