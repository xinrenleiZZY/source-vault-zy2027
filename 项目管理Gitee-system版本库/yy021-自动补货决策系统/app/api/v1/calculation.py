"""计算任务 API 路由"""

import json
import logging
import re
import time
import uuid
import asyncio
import csv
import io
from datetime import date, datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory, get_session
from app.models.calculation import (
    CalculationResult,
    CalculationStepResult,
    CalculationTimelineReset,
    CalculationSkipLog,
)
from app.models.product import Product
from app.models.operator import Operator
from app.models.ai_evaluation import AiEvaluation
from app.models.old_product_advance_add import OldProductAdvanceAddResult
from app.models.sync_runtime import DataRefreshState
from app.api.v1.products import EMPTY_FILTER_VALUE
from app.schemas.calculation import CalculationResultResponse, FeedbackRequest, AdoptRequest, TimelineResetRequest
from app.tasks.calculation_tasks import (
    run_single_calculation,
    run_batch_calculation,
    run_due_calculation,
    run_level_calculation,
    get_due_calculation_stats,
    get_next_calculation_info,
    get_daily_summary,
    reset_calculation_timeline,
    level_tier_values,
    normalize_level,
    _normalize_levels,
    _load_report_lifecycles,
)
from app.integrations.feishu import FeishuNotifier
from app.services import config_service
from app.services import ai_eval
from app.services.asin_text import parse_asins
from app.services.calc.flow import (
    get_daily_results_page,
    get_effective_calculation_rows,
)
from app.services import job_store
from app.services import manual_guard
from app.services import ops_pipeline
from app.services.daily_report_cache import (
    cached_daily_report_summary,
    clear_daily_report_cache,
)
from app.models.sync_log import SyncLog
from app.tasks import sync_sequence
from app.security import current_login_name

router = APIRouter()
logger = logging.getLogger(__name__)


class AdvanceAddExclusionRequest(BaseModel):
    asins: list[str] = Field(min_length=1, max_length=500)

# 后台计算任务（内存登记，单 worker 场景够用；重启后任务丢失可重新触发）
_jobs: dict[str, dict] = {}


def _start_job(
    run_factory,
    progress: dict | None = None,
    kind: str | None = None,
    params: dict | None = None,
    operator: str | None = None,
    created_by: str | None = None,
) -> str:
    """提交后台任务并返回 job_id；kind 用于区分任务来源，便于按来源查询/恢复"""
    clear_daily_report_cache()
    job_id = uuid.uuid4().hex[:12]
    _jobs[job_id] = {"job_id": job_id, "kind": kind, "status": "running", "started_at": time.time(),
                     "finished_at": None, "stats": None, "error": None,
                     "params": params, "operator": operator, "created_by": created_by,
                     "progress": progress or {"total": 0, "done": 0, "percent": 0, "current_asin": None}}
    # Phase 3 / B-04：任务落库（内存仍是实时进度来源，DB 用于留痕/重启后查询）
    job_store.save_calc_job_bg(_jobs[job_id])

    async def _runner():
        try:
            stats = await run_factory()
            _jobs[job_id]["stats"] = stats
            _jobs[job_id]["status"] = "done"
            _jobs[job_id]["progress"]["percent"] = 100
            _jobs[job_id]["progress"]["done"] = _jobs[job_id]["progress"]["total"]
            _jobs[job_id]["progress"]["current_asin"] = None
        except Exception as e:  # noqa: BLE001
            logger.error("后台任务 %s 失败: %s", job_id, e)
            _jobs[job_id]["status"] = "failed"
            _jobs[job_id]["error"] = str(e)
        finally:
            clear_daily_report_cache()
            _jobs[job_id]["finished_at"] = time.time()
            await job_store.save_calc_job(_jobs[job_id])

    asyncio.create_task(_runner())
    return job_id


def _parse_json(s: str | None):
    """JSON字符串转对象"""
    if not s:
        return None
    import json
    try:
        return json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return s


def _to_float(val, default=None):
    """安全转 float"""
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


@router.get("/results", response_model=List[CalculationResultResponse])
async def list_results(
    asin: Optional[str] = Query(None),
    purchase_level: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    """获取计算结果列表"""
    query = select(CalculationResult)
    if asin:
        query = query.where(CalculationResult.asin == asin)
    if purchase_level:
        # 级别筛选取三档口径（立即采购=含建议采购；暂停=含未触发/终止）
        query = query.where(CalculationResult.purchase_level.in_(level_tier_values(purchase_level)))
    query = query.order_by(CalculationResult.calc_date.desc()).offset(skip).limit(limit)
    result = await session.execute(query)
    return result.scalars().all()


def _parse_query_date(value: str | None, field: str = "calc_date") -> date | None:
    """解析日期参数（YYYY-MM-DD）；格式非法抛 400"""
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field} 格式错误，应为 YYYY-MM-DD")


# 多项精确搜索的 ASIN 个数上限：列表查询走 GET，请求头/URL 长度受 Node 与网关默认上限
# （8~16KB）约束，超过直接报错（不做静默截断）；更大批量请用「导出」或产品页的 ASIN 比对。
ASIN_FILTER_LIMIT = 500


def _as_list(value) -> list[str]:
    """单值 / 逗号（中英文）、分号、空白分隔 / 重复参数 → 去空白、去重、保序的列表"""
    if value is None:
        return []
    items = value if isinstance(value, (list, tuple, set)) else [value]
    out: list[str] = []
    for item in items:
        for part in re.split(r"[,，;；\s]+", str(item or "")):
            part = part.strip()
            if part and part not in out:
                out.append(part)
    return out


def _validate_asin_filter(asins: list[str]) -> None:
    """多项精确搜索的 ASIN 个数校验（超过上限直接报错，不静默截断）"""
    if len(asins) > ASIN_FILTER_LIMIT:
        raise HTTPException(
            status_code=400,
            detail=(
                f"多项精确搜索一次最多 {ASIN_FILTER_LIMIT} 个 ASIN（当前 {len(asins)} 个）；"
                "请分批查询，或改用「导出」/产品页的 ASIN 比对功能"
            ),
        )


def _operator_condition(values: list[str]):
    """负责人多选：任一所选姓名包含命中；「未分配」= NULL/空串"""
    from sqlalchemy import or_

    conds = []
    for v in values:
        if v == EMPTY_FILTER_VALUE:
            conds.append(or_(Product.primary_operator.is_(None), Product.primary_operator == ""))
        else:
            conds.append(Product.primary_operator.ilike(f"%{v}%"))
    return or_(*conds)


def _product_level_condition(values: list[str]):
    """产品等级多选；「未定级」= NULL/空串"""
    from sqlalchemy import or_

    conds = []
    for v in values:
        if v == EMPTY_FILTER_VALUE:
            conds.append(or_(Product.product_level.is_(None), Product.product_level == ""))
        else:
            conds.append(func.upper(Product.product_level) == v.upper())
    return or_(*conds)


def _life_cycle_condition(values: list[str]):
    """生命周期多选；「未知」= NULL / 空串 / 字面量「未知」"""
    from sqlalchemy import or_

    conds = []
    for v in values:
        if v in (EMPTY_FILTER_VALUE, "未知"):
            conds.append(or_(
                Product.life_cycle.is_(None),
                Product.life_cycle == "",
                Product.life_cycle == "未知",
            ))
        else:
            conds.append(Product.life_cycle == v)
    return or_(*conds)


async def _overview_page(
    session: AsyncSession,
    *,
    keyword: Optional[str] = None,
    asins: str | list[str] | None = None,
    operator: str | list[str] | None = None,
    product_level: str | list[str] | None = None,
    life_cycle: str | list[str] | None = None,
    purchase_level: str | list[str] | None = None,
    query_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    plan_id: int | None = None,
    skip: int | None = None,
    limit: int | None = None,
) -> tuple[int, list[dict]]:
    """全部产品 + 计算结果（列表页与导出共用同一筛选口径）

    多值参数（operator/product_level/life_cycle/purchase_level/asins）：**同一项内 OR，项与项之间 AND**。
    日期：不传取每个 ASIN 最近一次结果；传 query_date 等价于单日窗口；传 date_from/date_to 取窗口内
    有结果、且展示窗口内最新一条的 ASIN。
    skip/limit 为 None 时不翻页（导出取全量）。
    """
    from sqlalchemy import and_, or_

    # 精确搜索：大小写/分隔符/杂文本统一归一（与产品页 ASIN 比对同一口径）
    asin_list = parse_asins(asins)
    if plan_id is not None:
        from app.services.plan_hall import resolve_plan_asins

        plan_asins = set(await resolve_plan_asins(session, plan_id))
        asin_list = list(set(asin_list) & plan_asins) if asin_list else sorted(plan_asins)
    operators = _as_list(operator)
    level_values = _as_list(product_level)
    life_values = _as_list(life_cycle)
    tiers = _as_list(purchase_level)
    _validate_asin_filter(asin_list)

    # 日期窗口：query_date（单日，兼容旧调用）与 date_from/date_to 合并
    win_from = query_date or date_from
    win_to = query_date or date_to
    window = []
    if win_from is not None:
        window.append(CalculationResult.calc_date >= win_from)
    if win_to is not None:
        window.append(CalculationResult.calc_date <= win_to)

    latest_base = select(CalculationResult.asin, func.max(CalculationResult.calc_date).label("d"))
    if window:
        latest_base = latest_base.where(*window)
    latest_sub = latest_base.group_by(CalculationResult.asin).subquery()
    latest_join = (
        select(CalculationResult)
        .join(
            latest_sub,
            and_(CalculationResult.asin == latest_sub.c.asin, CalculationResult.calc_date == latest_sub.c.d),
        )
        .subquery()
    )

    base = select(Product).where(Product.status == True)  # noqa: E712
    if asin_list:
        # 多项精确搜索：按 ASIN 精确命中（列表页与导出同一口径）
        base = base.where(Product.asin.in_(asin_list))
    if keyword:
        like = f"%{keyword.strip()}%"
        base = base.where(or_(
            Product.asin.ilike(like),
            Product.product_name.ilike(like),
            Product.category.ilike(like),
        ))
    if operators:
        base = base.where(_operator_condition(operators))
    if level_values:
        base = base.where(_product_level_condition(level_values))
    if life_values:
        base = base.where(_life_cycle_condition(life_values))
    if tiers:
        # 级别筛选取三档口径（立即采购=含建议采购；暂停=含未触发/终止），多选即各档并集
        wanted_levels = sorted({raw for tier in tiers for raw in level_tier_values(tier)})
        base = base.where(
            Product.asin.in_(
                select(latest_join.c.asin).where(latest_join.c.purchase_level.in_(wanted_levels))
            )
        )
    # 日期窗口内仅展示有计算结果的 ASIN（窗口内取最新一条，单日时为该日最新一条）
    if window:
        base = base.where(
            Product.asin.in_(select(CalculationResult.asin).where(*window))
        )

    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar() or 0
    page_query = base.order_by(Product.asin)
    if skip is not None:
        page_query = page_query.offset(skip)
    if limit is not None:
        page_query = page_query.limit(limit)
    rows = (await session.execute(page_query)).scalars().all()

    asins = [p.asin for p in rows]
    latest: dict[str, dict] = {}
    if asins:
        q = (
            select(
                latest_join.c.asin,
                latest_join.c.calc_date,
                latest_join.c.purchase_score,
                latest_join.c.purchase_level,
                latest_join.c.suggested_qty,
                latest_join.c.inventory_days,
                latest_join.c.replenishment_cycle,
                latest_join.c.available_stock,
                latest_join.c.urgency_score,
                latest_join.c.purchase_trigger,
                latest_join.c.user_feedback,
                latest_join.c.feedback_at,
                latest_join.c.adopted,
                latest_join.c.adopted_at,
                latest_join.c.adopted_by,
                latest_join.c.adopted_confidence,
                latest_join.c.base_score,
                latest_join.c.product_stage,
                latest_join.c.product_level,
                latest_join.c.life_cycle,
            )
            .where(latest_join.c.asin.in_(asins))
        )
        for row in (await session.execute(q)).all():
            latest[row[0]] = {
                "calc_date": row[1].isoformat() if row[1] else None,
                "purchase_score": row[2],
                "purchase_level": row[3],
                "suggested_qty": row[4],
                "inventory_days": row[5],
                "replenishment_cycle": row[6],
                "available_stock": row[7],
                "urgency_score": row[8],
                "purchase_trigger": row[9],
                "user_feedback": row[10],
                "feedback_at": row[11].isoformat() if row[11] else None,
                "adopted": row[12],
                "adopted_at": row[13].isoformat() if row[13] else None,
                "adopted_by": row[14],
                "adopted_confidence": row[15],
                "base_score": row[16],
                "product_stage": row[17],
                "product_level": row[18],
                "life_cycle": row[19],
            }

    advance_map: dict[tuple[str, str], dict] = {}
    result_dates = {
        item["calc_date"] for item in latest.values()
        if item.get("calc_date")
    }
    if result_dates:
        from app.services.old_product_advance_add import DECISION_LABELS

        advance_rows = (await session.execute(
            select(
                OldProductAdvanceAddResult.asin,
                OldProductAdvanceAddResult.calc_date,
                OldProductAdvanceAddResult.decision_key,
                OldProductAdvanceAddResult.listing_date,
                OldProductAdvanceAddResult.days_until_listing,
                OldProductAdvanceAddResult.final_add_qty,
            )
            .where(
                OldProductAdvanceAddResult.asin.in_(asins),
                OldProductAdvanceAddResult.visible.is_(True),
                OldProductAdvanceAddResult.calc_date.in_(
                    [date.fromisoformat(value) for value in result_dates]
                ),
            )
        )).all()
        for row in advance_rows:
            calc_key = row[1].isoformat()
            advance_map[(row[0], calc_key)] = {
                "advance_add_decision": row[2],
                "advance_add_label": DECISION_LABELS.get(row[2], "-"),
                "advance_add_listing_date": row[3].isoformat() if row[3] else None,
                "advance_add_days_until_listing": row[4],
                "advance_add_final_qty": row[5],
            }

    items = []
    for p in rows:
        r = latest.get(p.asin)
        advance = advance_map.get((p.asin, r["calc_date"] if r else None), {})
        items.append({
            "asin": p.asin,
            "product_name": p.product_name,
            "operator": p.operator,
            "primary_operator": p.primary_operator,
            # 产品等级/生命周期/新老品一律取产品档案值：与「产品等级」「生命周期」筛选项
            # 同源，避免筛出「S 级」却显示成计算快照里的其它等级
            "product_level": p.product_level,
            "life_cycle": p.life_cycle,
            "product_stage": p.product_stage,
            "product_type": p.product_type,
            "calc_date": r["calc_date"] if r else None,
            "purchase_score": r["purchase_score"] if r else None,
            "base_score": r["base_score"] if r else None,
            "purchase_level": normalize_level(r["purchase_level"]) if r else None,
            "suggested_qty": r["suggested_qty"] if r else None,
            "inventory_days": r["inventory_days"] if r else None,
            "replenishment_cycle": r["replenishment_cycle"] if r else None,
            "available_stock": r["available_stock"] if r else None,
            "urgency_score": r["urgency_score"] if r else None,
            "purchase_trigger": r["purchase_trigger"] if r else None,
            "user_feedback": r["user_feedback"] if r else None,
            "feedback_at": r["feedback_at"] if r else None,
            "adopted": r["adopted"] if r else None,
            "adopted_at": r["adopted_at"] if r else None,
            "adopted_by": r["adopted_by"] if r else None,
            "adopted_confidence": r["adopted_confidence"] if r else None,
            "advance_add_decision": advance.get("advance_add_decision"),
            "advance_add_label": advance.get("advance_add_label"),
            "advance_add_listing_date": advance.get("advance_add_listing_date"),
            "advance_add_days_until_listing": advance.get("advance_add_days_until_listing"),
            "advance_add_final_qty": advance.get("advance_add_final_qty"),
        })

    return total, items


@router.get("/results/overview")
async def list_results_overview(
    keyword: Optional[str] = Query(None, description="按 ASIN/产品名称/分类搜索"),
    asins: Optional[List[str]] = Query(
        None, description=f"多项精确搜索：精确匹配的 ASIN（重复参数或逗号分隔），最多 {ASIN_FILTER_LIMIT} 个"
    ),
    operator: Optional[List[str]] = Query(None, description="负责人多选（包含即命中）：重复参数或逗号分隔"),
    product_level: Optional[List[str]] = Query(None, description="产品等级多选：S/A/B/C/D/未定级(__empty__)"),
    life_cycle: Optional[List[str]] = Query(None, description="生命周期多选：五期/未知(__empty__)"),
    purchase_level: Optional[List[str]] = Query(None, description="级别多选：立即采购/观察/暂停（按三档口径）"),
    calc_date: Optional[str] = Query(None, description="指定查询日期（YYYY-MM-DD，单日），不传则取最近一次结果"),
    calc_date_from: Optional[str] = Query(None, description="计算日期区间起（YYYY-MM-DD，含当天）"),
    calc_date_to: Optional[str] = Query(None, description="计算日期区间止（YYYY-MM-DD，含当天）"),
    plan_id: Optional[int] = Query(None, description="方案ID：只展示方案筛选出的 ASIN"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    """全部产品 + 计算结果（多选：项内 OR、项间 AND；不传日期取最近一次；传日期取窗口内最新一条）"""
    total, items = await _overview_page(
        session,
        keyword=keyword,
        asins=asins,
        operator=operator,
        product_level=product_level,
        life_cycle=life_cycle,
        purchase_level=purchase_level,
        query_date=_parse_query_date(calc_date),
        date_from=_parse_query_date(calc_date_from, "calc_date_from"),
        date_to=_parse_query_date(calc_date_to, "calc_date_to"),
        plan_id=plan_id,
        skip=skip,
        limit=limit,
    )
    return {"total": total, "items": items}


@router.get("/advance-add/results")
async def list_old_product_advance_add_results(
    analysis_date: Optional[date] = Query(None, description="分析日期；不传=今天"),
    decision: Optional[List[str]] = Query(
        None,
        description="老品加订分类多选：purchase/observe/data_missing/blocked，重复参数或逗号分隔",
    ),
    keyword: Optional[str] = Query(None, description="按 ASIN/品名搜索"),
    festival: Optional[str] = Query(None, description="按节日筛选"),
    product_level: Optional[str] = Query(None, description="按产品等级筛选"),
    operator: Optional[str] = Query(None, description="按负责人筛选"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    """老品提前加订独立页面：按分析日期返回明细和三类汇总。"""
    from app.services.old_product_advance_add import list_advance_add_results

    return await list_advance_add_results(
        session,
        analysis_date=analysis_date or date.today(),
        decision_keys=_as_list(decision),
        keyword=keyword,
        festival_name=festival,
        product_level=product_level,
        operator=operator,
        skip=skip,
        limit=limit,
    )


@router.get("/advance-add/management")
async def get_old_product_advance_add_management(
    analysis_date: Optional[date] = Query(None, description="当前列表分析日期；不传=今天"),
    session: AsyncSession = Depends(get_session),
):
    """老品提前加订管理页：当前可见 ASIN 与排除名单。"""
    from app.services.old_product_advance_add import get_advance_add_management

    return await get_advance_add_management(
        session,
        analysis_date or date.today(),
    )


@router.post("/advance-add/exclusions")
async def add_old_product_advance_add_exclusions(
    payload: AdvanceAddExclusionRequest,
    session: AsyncSession = Depends(get_session),
):
    """加入排除名单；只影响下一次老品提前加订分析。"""
    from app.services.old_product_advance_add import add_advance_add_exclusions

    try:
        result = await add_advance_add_exclusions(session, payload.asins)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "message": "已加入排除列表，下次分析生效",
        **result,
    }


@router.delete("/advance-add/exclusions/{asin}")
async def delete_old_product_advance_add_exclusion(
    asin: str,
    session: AsyncSession = Depends(get_session),
):
    """从排除名单移除 ASIN，恢复下一次提前加订分析。"""
    from app.services.old_product_advance_add import delete_advance_add_exclusion

    try:
        removed = await delete_advance_add_exclusion(session, asin)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="该 ASIN 不在排除列表中")
    return {"message": "已从排除列表移除，下次分析生效", "asin": asin.upper()}


# 导出字段标签（与计算结果列表「字段显隐」范围一致；末尾两个为额外可选的「操作字段」）
CALC_EXPORT_FIELD_LABELS: dict[str, str] = {
    "asin": "ASIN",
    "product_name": "品名",
    "product_stage": "新老品",
    "primary_operator": "主运营负责人",
    "purchase_score": "评分",
    "base_score": "原始分",
    "purchase_level": "级别",
    "suggested_qty": "建议数量",
    "inventory_days": "库存天数",
    "purchase_trigger": "触发",
    "product_level": "产品等级",
    "life_cycle": "生命周期",
    "product_type": "产品类型",
    "available_stock": "可用库存",
    "replenishment_cycle": "补货周期",
    "calc_date": "计算日期",
    "advance_add_label": "老品加订",
    # ── 操作字段（额外可选，默认不导出）──
    "user_feedback": "反馈",
    "adopted": "采纳",
}

# 未指定 fields 时的默认导出字段（与列表默认可见字段一致）
CALC_DEFAULT_EXPORT_FIELDS = [
    "asin", "product_name", "product_stage", "primary_operator", "purchase_score",
    "base_score", "purchase_level", "suggested_qty", "inventory_days", "purchase_trigger",
]


def _calc_export_value(item: dict, key: str):
    """导出单元格格式化（与列表展示口径一致）"""
    v = item.get(key)
    if v is None or v == "":
        return ""
    if key == "calc_date":
        return str(v)[:10]
    if key == "adopted":
        return "已采纳" if v else "未采纳"
    return v


def resolve_export_keys(fields: str | list | None) -> list[str]:
    """导出字段解析：字符串(逗号分隔)/列表 → 合法字段列表（按定义顺序、去重）；空则用默认字段"""
    if isinstance(fields, str):
        raw = [f.strip() for f in fields.split(",")]
    elif isinstance(fields, (list, tuple)):
        raw = [str(f).strip() for f in fields]
    else:
        raw = []
    keys = [k for k in raw if k in CALC_EXPORT_FIELD_LABELS]
    keys = sorted(dict.fromkeys(keys), key=list(CALC_EXPORT_FIELD_LABELS).index)
    return keys or list(CALC_DEFAULT_EXPORT_FIELDS)


@router.get("/results/export")
async def export_results(
    keyword: Optional[str] = Query(None, description="按 ASIN/产品名称/分类搜索"),
    asins: Optional[List[str]] = Query(None, description="多项精确搜索：精确匹配的 ASIN"),
    operator: Optional[List[str]] = Query(None, description="负责人多选（包含即命中）"),
    product_level: Optional[List[str]] = Query(None, description="产品等级多选"),
    life_cycle: Optional[List[str]] = Query(None, description="生命周期多选"),
    purchase_level: Optional[List[str]] = Query(None, description="级别多选（三档口径）"),
    calc_date: Optional[str] = Query(None, description="指定查询日期（YYYY-MM-DD，单日）"),
    calc_date_from: Optional[str] = Query(None, description="计算日期区间起（YYYY-MM-DD，含当天）"),
    calc_date_to: Optional[str] = Query(None, description="计算日期区间止（YYYY-MM-DD，含当天）"),
    plan_id: Optional[int] = Query(None, description="方案ID"),
    fields: Optional[str] = Query(
        None,
        description="导出字段（逗号分隔，与列表字段显隐范围一致，另支持操作字段 user_feedback/adopted）；不传用默认字段",
    ),
    session: AsyncSession = Depends(get_session),
):
    """导出计算结果列表 CSV：范围＝当前筛选数据结果（全量，不分页），字段可选"""
    total, items = await _overview_page(
        session,
        keyword=keyword,
        asins=asins,
        operator=operator,
        product_level=product_level,
        life_cycle=life_cycle,
        purchase_level=purchase_level,
        query_date=_parse_query_date(calc_date),
        date_from=_parse_query_date(calc_date_from, "calc_date_from"),
        date_to=_parse_query_date(calc_date_to, "calc_date_to"),
        plan_id=plan_id,
    )

    keys = resolve_export_keys(fields)

    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM，Excel 直接可读
    writer = csv.writer(buf)
    writer.writerow([CALC_EXPORT_FIELD_LABELS[k] for k in keys])
    for item in items:
        writer.writerow([_calc_export_value(item, k) for k in keys])

    logger.info("导出计算结果 CSV：%s 条，%s 个字段", total, len(keys))
    filename = f"calc_results_{date.today().isoformat()}.csv"
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/inventory-health")
async def list_inventory_health(
    keyword: Optional[str] = Query(None, description="按 ASIN/品名/分类搜索"),
    operator: Optional[str] = Query(None, description="按负责人筛选（多个负责人时包含即命中）"),
    urgency: Optional[str] = Query(None, description="紧急程度：危险/偏低/健康/过量"),
    purchase_level: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    """库存健康分析：全部字段 + 品名/负责人 + 紧急程度分档（阈值可在库存页/参数页调整）

    取数逻辑见 `_inventory_health_items`（导出中心用同一函数，但**不传 limit**，导出全量）。
    """
    total, items, thresholds = await _inventory_health_items(
        session, keyword=keyword, operator=operator, urgency=urgency,
        purchase_level=purchase_level, skip=skip, limit=limit,
    )
    return {"total": total, "items": items, "thresholds": thresholds}


async def _inventory_health_items(
    session: AsyncSession,
    *,
    keyword: Optional[str] = None,
    operator: Optional[str] = None,
    urgency: Optional[str] = None,
    purchase_level: Optional[str] = None,
    skip: int | None = None,
    limit: int | None = None,
) -> tuple[int, list[dict], dict]:
    """库存健康分析取数（列表接口与导出中心共用；skip/limit 为空 → 全量不分页）"""
    from sqlalchemy import and_, or_

    danger = await config_service.get_param(session, "inventory_danger_max_days") or 15
    low = await config_service.get_param(session, "inventory_low_max_days") or 30
    healthy = await config_service.get_param(session, "inventory_healthy_max_days") or 90

    def classify(days: int | None) -> str | None:
        if days is None:
            return None
        if days < danger:
            return "危险"
        if days < low:
            return "偏低"
        if days <= healthy:
            return "健康"
        return "过量"

    latest_sub = (
        select(CalculationResult.asin, func.max(CalculationResult.calc_date).label("d"))
        .group_by(CalculationResult.asin)
        .subquery()
    )
    latest_join = (
        select(CalculationResult)
        .join(
            latest_sub,
            and_(CalculationResult.asin == latest_sub.c.asin, CalculationResult.calc_date == latest_sub.c.d),
        )
        .subquery()
    )

    base = select(Product).where(Product.status == True)  # noqa: E712
    if keyword:
        like = f"%{keyword.strip()}%"
        base = base.where(or_(
            Product.asin.ilike(like),
            Product.product_name.ilike(like),
            Product.category.ilike(like),
        ))
    if operator:
        like = f"%{operator.strip()}%"
        base = base.where(Product.primary_operator.ilike(like))
    if purchase_level:
        # 级别筛选取三档口径（立即采购=含建议采购；暂停=含未触发/终止）
        base = base.where(
            Product.asin.in_(
                select(latest_join.c.asin).where(
                    latest_join.c.purchase_level.in_(level_tier_values(purchase_level))
                )
            )
        )
    if urgency:
        if urgency == "危险":
            cond = latest_join.c.inventory_days < danger
        elif urgency == "偏低":
            cond = (latest_join.c.inventory_days >= danger) & (latest_join.c.inventory_days < low)
        elif urgency == "健康":
            cond = (latest_join.c.inventory_days >= low) & (latest_join.c.inventory_days <= healthy)
        elif urgency == "过量":
            cond = latest_join.c.inventory_days > healthy
        else:
            cond = None
        if cond is not None:
            base = base.join(latest_join, Product.asin == latest_join.c.asin).where(cond)

    total = (await session.execute(select(func.count()).select_from(base.subquery()))).scalar() or 0
    # skip/limit 均为空 → 全量（导出中心用）；否则按页面分页
    stmt = base.order_by(Product.asin)
    if skip:
        stmt = stmt.offset(skip)
    if limit:
        stmt = stmt.limit(limit)
    rows = (await session.execute(stmt)).scalars().all()

    asins = [p.asin for p in rows]
    latest: dict[str, dict] = {}
    if asins:
        q = (
            select(
                latest_join.c.asin,
                latest_join.c.calc_date,
                latest_join.c.forecast_total,
                latest_join.c.available_stock,
                latest_join.c.inventory_days,
                latest_join.c.replenishment_cycle,
                latest_join.c.urgency_score,
                latest_join.c.purchase_trigger,
                latest_join.c.suggested_qty,
                latest_join.c.batch_plan,
                latest_join.c.purchase_score,
                latest_join.c.purchase_level,
                latest_join.c.score_detail,
                latest_join.c.base_score,
                latest_join.c.product_stage,
                latest_join.c.product_level,
                latest_join.c.life_cycle,
            )
            .where(latest_join.c.asin.in_(asins))
        )
        for row in (await session.execute(q)).all():
            latest[row[0]] = {
                "calc_date": row[1].isoformat() if row[1] else None,
                "forecast_total": row[2],
                "available_stock": row[3],
                "inventory_days": row[4],
                "replenishment_cycle": row[5],
                "urgency_score": row[6],
                "purchase_trigger": row[7],
                "suggested_qty": row[8],
                "batch_plan": row[9],
                "purchase_score": row[10],
                "purchase_level": row[11],
                "score_detail": row[12],
                "base_score": row[13],
                "product_stage": row[14],
                "product_level": row[15],
                "life_cycle": row[16],
            }

    items = []
    for p in rows:
        r = latest.get(p.asin)
        days = r["inventory_days"] if r else None
        items.append({
            "asin": p.asin,
            "product_name": p.product_name,
            "operator": p.operator,
            "primary_operator": p.primary_operator,
            # 产品等级/生命周期取产品档案值（与筛选项同源，避免展示与筛选不一致）
            "product_level": p.product_level,
            "life_cycle": p.life_cycle,
            "product_type": p.product_type,
            "calc_date": r["calc_date"] if r else None,
            "forecast_total": r["forecast_total"] if r else None,
            "available_stock": r["available_stock"] if r else None,
            "inventory_days": days,
            "replenishment_cycle": r["replenishment_cycle"] if r else None,
            "urgency_score": r["urgency_score"] if r else None,
            "urgency_level": classify(days),
            "purchase_trigger": r["purchase_trigger"] if r else None,
            "suggested_qty": r["suggested_qty"] if r else None,
            "batch_plan": r["batch_plan"] if r else None,
            "purchase_score": r["purchase_score"] if r else None,
            "base_score": r["base_score"] if r else None,
            # 与列表/筛选同一三档口径，避免筛选出「暂停」却显示「终止/未触发」
            "purchase_level": normalize_level(r["purchase_level"]) if r else None,
            "score_detail": r["score_detail"] if r else None,
        })

    return total, items, {"danger": danger, "low": low, "healthy": healthy}


async def _calculation_version_flags(
    session: AsyncSession,
    row: CalculationResult,
    product: Product | None = None,
) -> dict:
    state = await session.get(DataRefreshState, 1)
    current_version = int(state.revision or 0) if state else 0
    if product is None:
        product = (await session.execute(
            select(Product).where(Product.asin == row.asin)
        )).scalar_one_or_none()
    reasons = []
    if row.data_version is None:
        reasons.append("历史结果未记录数据版本")

    snapshot = {}
    if row.input_snapshot_json:
        try:
            snapshot = json.loads(row.input_snapshot_json)
        except (json.JSONDecodeError, TypeError):
            reasons.append("计算输入快照无法解析")

    if product is not None and isinstance(snapshot, dict) and snapshot:
        inventory = snapshot.get("inventory")
        inventory = inventory if isinstance(inventory, dict) else {}
        # 只比较不会被计算流程自身回写的库存输入。新老品、生命周期、节日解析
        # 等字段会在计算中按规则刷新，直接用它们比较会把正常计算误报为过期。
        inventory_fields = (
            ("fba_available", product.afn_fulfillable_quantity, "FBA可售"),
            ("fba_reserved", product.afn_reserved_quantity, "FBA预留"),
            ("fba_inbound", product.afn_inbound_shipped_quantity, "FBA在途"),
            ("fc_transfers", product.reserved_fc_transfers, "待调仓"),
            ("local_stock", product.quantity, "本地库存"),
            ("purchase_on_order", product.purchase_on_order, "采购待到货"),
        )
        changed = [
            label
            for key, current, label in inventory_fields
            if key in inventory and inventory.get(key) != current
        ]
        if changed:
            reasons.append(f"产品输入已更新：{'、'.join(changed)}")
    elif row.data_version is not None and current_version > int(row.data_version):
        # 兼容尚未记录输入快照的历史结果；新结果不因全局版本变化误报。
        reasons.append(f"计算结果版本{row.data_version}，当前数据版本{current_version}")
    return {
        "current_data_version": current_version,
        "is_stale": bool(reasons),
        "stale_reason": "；".join(reasons) if reasons else None,
    }


@router.get("/results/{asin}/latest", response_model=CalculationResultResponse)
async def get_latest_result(asin: str, session: AsyncSession = Depends(get_session)):
    """获取最新计算结果（含每步溯源）"""
    query = (
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date.desc())
        .limit(1)
    )
    result = await session.execute(query)
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"ASIN {asin} 暂无计算结果")
    # 附带品名，供计算详情页“ASIN + 品名”展示
    data = CalculationResultResponse.model_validate(row).model_dump()
    prod = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if prod:
        data["product_name"] = prod.product_name
        if not data.get("product_stage"):
            data["product_stage"] = prod.product_stage
    data.update(await _calculation_version_flags(session, row, prod))
    return data


def _step_payload(step: CalculationStepResult) -> dict:
    return {
        "step_no": step.step_no,
        "step_name": step.step_name,
        "status": step.status,
        "input": _parse_json(step.input_data),
        "output": _parse_json(step.output_data),
        "reason": step.reason,
        "computed_at": step.computed_at.isoformat() if step.computed_at else None,
    }


def _history_payload(row: CalculationResult) -> dict:
    return {
        "calc_date": row.calc_date.isoformat(),
        "purchase_score": row.purchase_score,
        "base_score": row.base_score,
        "product_stage": row.product_stage,
        "product_level": row.product_level,
        "life_cycle": row.life_cycle,
        "suggested_qty": row.suggested_qty,
        "inventory_days": row.inventory_days,
        "replenishment_cycle": row.replenishment_cycle,
        "purchase_level": row.purchase_level,
        "purchase_trigger": row.purchase_trigger,
    }


async def _load_ai_evaluation_for_result(
    session: AsyncSession,
    asin: str,
    calculation_id: int,
    calc_date: date,
) -> dict:
    """优先按 calculation_id 精确取当日评估；存量未绑定数据按 ASIN+日期兜底。"""
    base = select(AiEvaluation).where(
        AiEvaluation.asin == asin,
        AiEvaluation.eval_type == "purchase_advice",
    )
    order = (
        (AiEvaluation.status == "success").desc(),
        AiEvaluation.created_at.desc(),
    )
    row = (await session.execute(
        base.where(AiEvaluation.calculation_id == calculation_id)
        .order_by(*order)
        .limit(1)
    )).scalar_one_or_none()
    if row is None:
        row = (await session.execute(
            base.where(
                AiEvaluation.calculation_id.is_(None),
                AiEvaluation.calc_date == calc_date,
            )
            .order_by(*order)
            .limit(1)
        )).scalar_one_or_none()
    if row is None:
        return {"status": "none", "asin": asin}

    out = _parse_json(row.output_data)
    if not isinstance(out, dict):
        out = {}
    out["status"] = out.get("status") or row.status or "success"
    out.update({
        "asin": asin,
        "evaluation_id": row.id,
        "calculation_id": row.calculation_id,
        "eval_date": row.calc_date.isoformat(),
        "model": row.model,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    })
    return out


async def _load_old_product_advance_add(
    session: AsyncSession,
    asin: str,
    eval_date: date,
) -> dict | None:
    from app.services.old_product_advance_add import (
        get_visible_result,
        result_to_payload,
    )

    row = await get_visible_result(session, asin, eval_date)
    return result_to_payload(row)


@router.get("/results/{asin}/advance-add")
async def get_old_product_advance_add(
    asin: str,
    session: AsyncSession = Depends(get_session),
):
    """独立返回老品季节性提前加订结果；未触发时返回 null。"""
    payload = await _load_old_product_advance_add(session, asin, date.today())
    return {"asin": asin, "data": payload}


@router.post("/results/{asin}/advance-add/refresh")
async def refresh_old_product_advance_add(
    asin: str,
    session: AsyncSession = Depends(get_session),
):
    """重新执行独立规则并强制刷新AI解释；不改动现有补货结果。"""
    from app.services.old_product_advance_add import refresh_for_asin

    payload = await refresh_for_asin(
        session,
        asin,
        generate_ai=True,
        force_ai=True,
    )
    return {
        "asin": asin,
        "status": "success" if payload else "not_triggered",
        "data": payload,
    }


@router.get("/results/{asin}/detail")
async def get_result_detail(
    asin: str,
    calc_date: Optional[date] = Query(None, description="计算日期 YYYY-MM-DD；不传取最新一次"),
    session: AsyncSession = Depends(get_session),
):
    """单 ASIN 指定日期的完整详情：计算结果 + 全部步骤 + 当日 AI 评估 + 历史摘要。"""
    rows = (await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date)
    )).scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail=f"ASIN {asin} 暂无计算结果")

    row = rows[-1] if calc_date is None else next(
        (r for r in rows if r.calc_date == calc_date), None
    )
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"ASIN {asin} 在 {calc_date.isoformat()} 暂无计算结果",
        )

    data = CalculationResultResponse.model_validate(row).model_dump()
    prod = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if prod:
        data["product_name"] = prod.product_name
        if not data.get("product_stage"):
            data["product_stage"] = prod.product_stage
        # 基础信息利润率（经营利润报表回填）：分析报告与 AI 评估使用同一口径
        data["profit_rate"] = prod.profit_rate
    data.update(await _calculation_version_flags(session, row, prod))
    data.update({
        "forecast_months": _parse_json(row.forecast_months),
        "user_feedback": row.user_feedback,
        "feedback_at": row.feedback_at.isoformat() if row.feedback_at else None,
        "lx_available_days": row.lx_available_days,
        "lx_stockout_date": row.lx_stockout_date.isoformat() if row.lx_stockout_date else None,
        "lx_estimated_daily_sales": row.lx_estimated_daily_sales,
        "logic_version": row.logic_version,
        "input_snapshot": _parse_json(row.input_snapshot_json),
    })

    steps = (await session.execute(
        select(CalculationStepResult)
        .where(CalculationStepResult.calculation_id == row.id)
        .order_by(CalculationStepResult.step_no)
    )).scalars().all()
    ai_evaluation = await _load_ai_evaluation_for_result(
        session, asin, row.id, row.calc_date
    )
    old_product_advance_add = await _load_old_product_advance_add(
        session, asin, row.calc_date
    )

    latest_calc_date = rows[-1].calc_date
    return {
        **data,
        "steps": [_step_payload(s) for s in steps],
        "ai_evaluation": ai_evaluation,
        "old_product_advance_add": old_product_advance_add,
        "history": [_history_payload(r) for r in rows],
        "available_dates": [r.calc_date.isoformat() for r in reversed(rows)],
        "latest_calc_date": latest_calc_date.isoformat(),
        "is_latest": row.calc_date == latest_calc_date,
    }


@router.get("/results/{asin}/latest/steps")
async def get_latest_result_steps(asin: str, session: AsyncSession = Depends(get_session)):
    """获取最新计算结果的每一步溯源明细（输入/输出/原因）"""
    # 最新计算结果
    result = await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date.desc())
        .limit(1)
    )
    calc = result.scalar_one_or_none()
    if calc is None:
        raise HTTPException(status_code=404, detail=f"ASIN {asin} 暂无计算结果")

    # 查询步骤明细
    steps_result = await session.execute(
        select(CalculationStepResult)
        .where(CalculationStepResult.calculation_id == calc.id)
        .order_by(CalculationStepResult.step_no)
    )
    steps = steps_result.scalars().all()

    return {
        "calculation_id": calc.id,
        "asin": asin,
        "calc_date": calc.calc_date.isoformat(),
        "purchase_score": calc.purchase_score,
        "base_score": calc.base_score,
        "product_stage": calc.product_stage,
        "product_level": calc.product_level,
        "life_cycle": calc.life_cycle,
        "purchase_level": calc.purchase_level,
        "suggested_qty": calc.suggested_qty,
        "steps": [_step_payload(s) for s in steps],
    }


@router.get("/results/{asin}/history")
async def get_result_history(asin: str, session: AsyncSession = Depends(get_session)):
    """获取单ASIN历史计算结果（按日期升序，用于趋势图/溯源对比）"""
    result = await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date)
    )
    rows = result.scalars().all()
    return [_history_payload(r) for r in rows]


@router.post("/results/feedback")
async def submit_feedback(payload: FeedbackRequest, session: AsyncSession = Depends(get_session)):
    """写入人工反馈：按 ASIN(+日期) 定位计算结果，写入反馈内容与时间（供 AI 评估参考）"""
    if not payload.feedback or not payload.feedback.strip():
        raise HTTPException(status_code=400, detail="反馈内容不能为空")

    query = select(CalculationResult).where(CalculationResult.asin == payload.asin)
    if payload.calc_date:
        query = query.where(CalculationResult.calc_date == payload.calc_date)
    else:
        query = query.order_by(CalculationResult.calc_date.desc())
    result = (await session.execute(query)).scalars().first()
    if result is None:
        detail = f"ASIN {payload.asin}" + (f" 在 {payload.calc_date.isoformat()}" if payload.calc_date else "") + " 暂无计算结果，无法写入反馈"
        raise HTTPException(status_code=404, detail=detail)

    result.user_feedback = payload.feedback.strip()
    result.feedback_at = datetime.now()
    if payload.operator:
        result.operator_confirmed = payload.operator
    await session.commit()
    logger.info("已写入反馈 ASIN=%s calc_date=%s feedback=%s", payload.asin, result.calc_date, payload.feedback)
    return {
        "asin": payload.asin,
        "calc_date": result.calc_date.isoformat(),
        "user_feedback": result.user_feedback,
        "feedback_at": result.feedback_at.isoformat(),
    }


@router.post("/results/adopt")
async def submit_adopt(payload: AdoptRequest, session: AsyncSession = Depends(get_session)):
    """标记/取消 采纳：按 ASIN(+日期) 定位计算结果，记录该日/该ASIN 分析已被采纳（分析正确率为 confidence）"""
    query = select(CalculationResult).where(CalculationResult.asin == payload.asin)
    if payload.calc_date:
        query = query.where(CalculationResult.calc_date == payload.calc_date)
    else:
        query = query.order_by(CalculationResult.calc_date.desc())
    result = (await session.execute(query)).scalars().first()
    if result is None:
        detail = f"ASIN {payload.asin}" + (f" 在 {payload.calc_date.isoformat()}" if payload.calc_date else "") + " 暂无计算结果，无法采纳"
        raise HTTPException(status_code=404, detail=detail)

    result.adopted = payload.adopted
    if payload.adopted:
        result.adopted_at = datetime.now()
        result.adopted_by = (payload.operator or "").strip() or result.operator_confirmed or None
        result.adopted_confidence = payload.confidence
    else:
        result.adopted_at = None
        result.adopted_by = None
        result.adopted_confidence = None
    await session.commit()
    logger.info("已%s采纳 ASIN=%s calc_date=%s confidence=%s", "标记" if payload.adopted else "取消", payload.asin, result.calc_date, result.adopted_confidence)
    return {
        "asin": payload.asin,
        "calc_date": result.calc_date.isoformat(),
        "adopted": result.adopted,
        "adopted_at": result.adopted_at.isoformat() if result.adopted_at else None,
        "adopted_by": result.adopted_by,
        "adopted_confidence": result.adopted_confidence,
    }


async def _plan_scope_asins(session: AsyncSession, plan_id: int | None) -> set[str] | None:
    if plan_id is None:
        return None
    from app.services.plan_hall import resolve_plan_asins

    return set(await resolve_plan_asins(session, plan_id))


@router.get("/risks")
async def get_purchase_risks(
    plan_id: Optional[int] = Query(None, description="方案ID：只统计方案筛选出的 ASIN"),
    session: AsyncSession = Depends(get_session),
):
    """实时采购风险提醒：断货 / 库存积压 / 利润风险（含 ASIN/等级/原因）"""
    today = date.today()
    healthy_days = await config_service.get_param(session, "inventory_healthy_max_days") or 90
    scope_asins = await _plan_scope_asins(session, plan_id)
    rows, _data_date, _data_scope = await get_effective_calculation_rows(
        session,
        asins=scope_asins,
    )
    # 仅统计在售产品（排除停售/已删除）
    active_rows = await session.execute(
        select(Product.asin).where(
            Product.asin.in_([r.asin for r in rows]), Product.status == True  # noqa: E712
        )
    )
    active_set = {r[0] for r in active_rows.all()}
    rows = [r for r in rows if r.asin in active_set]

    asins = [r.asin for r in rows]
    prod_info: dict[str, tuple] = {}
    if asins:
        prods = await session.execute(
            select(Product.asin, Product.product_level, Product.profit_rate)
            .where(Product.asin.in_(asins))
        )
        for row in prods.all():
            prod_info[row[0]] = (row[1], row[2])

    stockout, overstock, profit = [], [], []
    for r in rows:
        days = r.inventory_days
        cycle = r.replenishment_cycle
        product_level, profit_rate = prod_info.get(r.asin, (None, None))
        if days is not None and cycle is not None and days < cycle:
            stockout.append({
                "asin": r.asin,
                "product_level": product_level,
                "purchase_level": r.purchase_level,
                "inventory_days": days,
                "replenishment_cycle": cycle,
                "reason": f"库存仅覆盖{days}天，低于补货周期{cycle}天",
            })
        if days is not None and days > healthy_days:
            overstock.append({
                "asin": r.asin,
                "product_level": product_level,
                "purchase_level": r.purchase_level,
                "inventory_days": days,
                "reason": f"库存覆盖{days}天，超过{healthy_days}天警戒线",
            })
        if profit_rate is not None and profit_rate < 0:
            profit.append({
                "asin": r.asin,
                "product_level": product_level,
                "purchase_level": r.purchase_level,
                "profit_rate": profit_rate,
                "reason": f"利润率{profit_rate * 100:.1f}%，处于亏损状态",
            })

    stockout.sort(key=lambda x: x["inventory_days"])
    overstock.sort(key=lambda x: -x["inventory_days"])
    profit.sort(key=lambda x: x["profit_rate"])
    return {
        "date": today.isoformat(),
        "stockout": stockout[:20],
        "overstock": overstock[:20],
        "profit": profit[:20],
    }


@router.get("/cost-table/{asin}")
async def get_cost_table(
    asin: str,
    price: Optional[float] = Query(None, description="模拟售价（如竞对旺季售价），不传则用产品当前售价"),
    session: AsyncSession = Depends(get_session),
):
    """三渠道成本表利润（海运/空派/快递）+ 盈利结论，支持竞对售价模拟重算"""
    from app.services import new_product_policy

    product = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="产品不存在")
    # 与计算流程一致：读取可配置成本参数（汇率/费率/重量兜底等）
    from app.tasks.calculation_tasks import _get_new_product_cfg
    from app.models.product_cost import ProductCost

    cfg = await _get_new_product_cfg(session)
    cost_row = (await session.execute(
        select(ProductCost).where(ProductCost.asin == asin)
    )).scalar_one_or_none()
    override = {}
    if cost_row is not None:
        override = {
            k: getattr(cost_row, k)
            for k in (
                "price", "cost_cny", "exchange_rate", "length_cm", "width_cm", "height_cm",
                "weight_kg", "freight_sea_cny", "freight_air_cny", "freight_express_cny",
                "sorting_fee", "referral_fee", "packing_fee", "inbound_fee", "storage_fee",
                "ad_fee", "return_loss", "over_threshold_loss", "misc_fee", "notes",
            )
            if getattr(cost_row, k) is not None
        }
    table = new_product_policy.calc_cost_table(
        product, cfg=cfg, price_override=price, override=override
    )
    ok, reason = new_product_policy.check_cost_table(table)
    return {
        "asin": asin,
        "product_name": product.product_name,
        "price": table["price"],
        "is_peak": table.get("is_peak"),
        "unit_cost": table["unit_cost"],
        "cost_price_cny": _to_float(product.cost_price),
        "exchange_rate": table.get("exchange_rate"),
        "freight_basis": table.get("freight_basis"),
        "weight_kg": table.get("weight_kg"),
        "fba_fee": table["fba_fee"],
        "referral_fee": table["referral_fee"],
        "extra_fees_usd": table.get("extra_fees_usd") or {},
        "extra_fees_total": table.get("extra_fees_total") or 0,
        "channels": table["channels"],
        "profitable_modes": table["profitable_modes"],
        "all_profitable": table["all_profitable"],
        "conclusion_ok": ok,
        "conclusion": reason,
    }


@router.post("/trigger/batch")
async def trigger_batch_calculation(request: Request):
    """手动触发批量计算（全量重算，异步任务，含实时进度）"""
    ok, deny = await manual_guard.manual_gate.acquire("batch")
    if not ok:
        raise HTTPException(status_code=429, detail=deny)
    progress = {"total": 0, "done": 0, "percent": 0, "current_asin": None}

    async def _guarded():
        try:
            return await run_batch_calculation(progress=progress)
        finally:
            manual_guard.manual_gate.release("batch")

    job_id = _start_job(_guarded, progress=progress, kind="batch")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": "批量计算已提交",
        "job_id": job_id,
        "status": "running",
    }


@router.get("/due-stats")
async def due_calculation_stats(session: AsyncSession = Depends(get_session)):
    """查看按等级频率计算的到期情况（不执行计算）"""
    return await get_due_calculation_stats(session)


@router.get("/next-calculation")
async def next_calculation_info(session: AsyncSession = Depends(get_session)):
    """仪表盘预告：下一次自动分析时间 + 涉及的产品等级 + 到期产品数（不执行计算）"""
    return await get_next_calculation_info(session)


@router.post("/timeline/reset")
async def timeline_reset(payload: TimelineResetRequest, session: AsyncSession = Depends(get_session)):
    """排程重置(时间调节器)：把下次分析时间线拨到指定等级在 target_date 到期（不动频率配置）"""
    try:
        result = await reset_calculation_timeline(
            session, levels=payload.levels, target_date=payload.target_date
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


@router.get("/timeline/resets")
async def list_timeline_resets(session: AsyncSession = Depends(get_session)):
    """查看当前有效的排程重置覆盖列表"""
    rows = (await session.execute(
        select(CalculationTimelineReset)
        .order_by(CalculationTimelineReset.target_date, CalculationTimelineReset.asin)
    )).scalars().all()
    return [
        {
            "asin": r.asin,
            "override_last_date": r.override_last_date.isoformat(),
            "target_date": r.target_date.isoformat(),
        }
        for r in rows
    ]


@router.delete("/timeline/reset")
async def clear_timeline_resets(session: AsyncSession = Depends(get_session)):
    """清空全部排程重置覆盖（恢复常态排程）"""
    # 删除前保留数量用于反馈
    count = (await session.execute(
        select(func.count()).select_from(CalculationTimelineReset)
    )).scalar() or 0
    await session.execute(delete(CalculationTimelineReset))
    await session.commit()
    return {"message": "已清空排程重置", "cleared_count": count}


@router.post("/trigger/due")
async def trigger_due_calculation(
    request: Request,
    ignore_gate: bool = Query(False, description="跳过 B-05 数据门禁（默认不跳过；跳过会写入告警日志）"),
):
    """手动触发按等级频率计算（异步任务，含实时进度）；默认受数据门禁约束。"""
    ok, deny = await manual_guard.manual_gate.acquire("due")
    if not ok:
        raise HTTPException(status_code=429, detail=deny)
    progress = {"total": 0, "done": 0, "percent": 0, "current_asin": None}

    async def _guarded():
        try:
            return await run_due_calculation(progress=progress, ignore_gate=ignore_gate)
        finally:
            manual_guard.manual_gate.release("due")

    job_id = _start_job(_guarded, progress=progress, kind="due")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": "按频率计算已提交",
        "job_id": job_id,
        "status": "running",
    }


@router.post("/trigger/level/{level}")
async def trigger_level_calculation(
    request: Request,
    level: str,
    lifecycles: Optional[str] = Query(None, description="按生命周期过滤，逗号分隔，如 启动期,增长期,热卖期；不传=全部"),
):
    """立即计算指定等级（S/A/B/C/D），忽略频率（异步任务，含实时进度）"""
    ok, deny = await manual_guard.manual_gate.acquire(f"level-{level}")
    if not ok:
        raise HTTPException(status_code=429, detail=deny)
    progress = {"total": 0, "done": 0, "percent": 0, "current_asin": None}

    async def _guarded():
        try:
            return await run_level_calculation(level, progress=progress, lifecycles=lifecycles)
        finally:
            manual_guard.manual_gate.release(f"level-{level}")

    job_id = _start_job(_guarded, progress=progress, kind="level")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": f"{level.upper()} 级计算已提交",
        "job_id": job_id,
        "status": "running",
    }


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    """查询后台计算任务状态"""
    job = _jobs.get(job_id)
    if job is None:
        # Phase 3 / B-04：内存没有（例如 API 重启过）则回落数据库
        job = await job_store.fetch_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return job


def _fmt_score_detail(sd) -> str:
    """格式化评分明细（新品四维/老品六维评分 + 特例/覆盖判定）"""
    if not isinstance(sd, dict) or not sd:
        return "  暂无评分明细"
    dim_block_key = "四维评分" if isinstance(sd.get("四维评分"), dict) else "六维评分"
    dims_source = sd.get(dim_block_key)
    if not isinstance(dims_source, dict):
        dims_source = sd
    dims = [
        (k, v) for k, v in dims_source.items()
        if isinstance(v, dict) and isinstance(v.get("value"), (int, float))
    ]
    skip = {"level", "suggested_qty", "reason", "steps", "cost_table", "triggered",
            "四维评分", "六维评分", "score_4d"}
    specials = {
        k: v for k, v in sd.items()
        if k not in ("四维评分", "六维评分", "score_4d")
        and k not in skip
        and not (isinstance(v, dict) and isinstance(v.get("value"), (int, float)))
    }
    out = []
    if dims:
        out.append(f"【{'四维评分' if dim_block_key == '四维评分' else '六维评分'}】")
        for k, v in dims:
            label = v.get("label") or k
            raw = v.get("value") or 0
            weight = v.get("weight")
            w = f"（权重 {round(float(weight) * 100)}%）" if isinstance(weight, (int, float)) else ""
            out.append(f"  {label}: {raw}分{w}")
    if specials:
        out.append("【特例/覆盖判定】")
        for k, v in specials.items():
            out.append(f"  {k}: {_fmt_special_val(v)}")
    return "\n".join(out) if out else "  暂无评分明细"


def _fmt_special_val(v) -> str:
    if isinstance(v, dict):
        parts = [
            f"{f}={v[f]}" for f in ("level", "qty", "ai_qty", "conclusion", "lifecycle", "source", "name", "id")
            if v.get(f) not in (None, "")
        ]
        base = (v.get("detail") or "").strip()
        if parts:
            base = f"（{'；'.join(parts)}）{base}"
        return base or json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        out = []
        for i in v:
            if isinstance(i, dict):
                name = i.get("name") or i.get("id")
                detail = (i.get("detail") or "").strip()
                out.append(f"{name}: {detail}" if name else detail)
            else:
                out.append(str(i))
        return "；".join(out) if out else "-"
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)


def _fmt_percent(value) -> str:
    """小数比率 → 一位小数百分比（0.328 → 32.8%）；缺失/非法返回“—”。"""
    try:
        if value is None or value == "":
            return "—"
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return "—"


def _profit_rate_text(result: dict) -> str:
    """私发报告统一利润率文案（缺失时明确标注未回填）。"""
    rate = result.get("profit_rate")
    if rate is None or rate == "":
        return "—（未回填）"
    return f"{_fmt_percent(rate)}（经营利润报表回填）"


def _format_advance_add_section(result: dict) -> str:
    """老品提前加订私发栏目；未触发或利润为负时不展示。"""
    data = result.get("old_product_advance_add")
    if not isinstance(data, dict):
        return ""
    decision = data.get("decision") or {}
    if not decision.get("visible") or decision.get("key") == "blocked":
        return ""

    history = data.get("history") or {}
    inventory = data.get("inventory") or {}
    quantity = data.get("quantity") or {}
    ai = data.get("ai") or {}
    profit_rate = history.get("profit_rate")
    profit_text = (
        f"{float(profit_rate) * 100:.1f}%"
        if isinstance(profit_rate, (int, float))
        else "—"
    )
    lines = [
        "【🌱 老品提前加订】",
        f"结论: {decision.get('label') or decision.get('title') or '—'}",
        (
            f"节日: {data.get('festival_name') or '—'}"
            f" ｜ 开售日期: {data.get('listing_date') or '—'}"
            f" ｜ 距开售: {data.get('days_until_listing', '—')}天"
        ),
        (
            f"上一个周期: 销量 {history.get('sales') if history.get('sales') is not None else '—'} 件"
            f" ｜ 利润率 {profit_text}"
            f" ｜ ACOS {_fmt_percent(history.get('acos'))}"
        ),
        (
            f"当前可用库存: {inventory.get('current_inventory') if inventory.get('current_inventory') is not None else '—'}"
            f" ｜ 其中在途: {inventory.get('in_transit_total') if inventory.get('in_transit_total') is not None else '—'}"
        ),
        (
            f"建议数量: 最终 {quantity.get('final_add_qty') if quantity.get('final_add_qty') is not None else '—'}"
            f" ｜ 首批 {quantity.get('first_add_qty') if quantity.get('first_add_qty') is not None else '—'}"
            f" ｜ 基数 {quantity.get('base_add_qty') if quantity.get('base_add_qty') is not None else '—'}"
            f" ｜ 箱规 {quantity.get('box_quantity') if quantity.get('box_quantity') is not None else '—'}"
        ),
    ]
    issues = data.get("data_issues") or []
    if issues:
        lines.append("待核实/风险:")
        lines.extend(f"  • {issue}" for issue in issues[:8])
    if ai.get("analysis"):
        lines.append(f"规则解释: {ai['analysis']}")
    return "\n".join(lines)


def _format_private_report_card(result: dict) -> dict:
    """单 ASIN 私发富文本卡片。规则和 AI 只填充内容，不改变固定结构。"""
    decision = result.get("purchase_trigger") or "—"
    level = result.get("purchase_level") or "—"
    score = result.get("purchase_score")
    score_text = score if score is not None else "—"
    template = "orange" if decision == "需要采购" else "blue"

    overview = (
        f"**产品：**{result.get('product_name') or '—'}（{result.get('asin') or ''}）\n"
        f"**分析日期：**{result.get('calc_date') or '—'} ｜ "
        f"**生命周期：**{result.get('life_cycle') or '—'}\n"
        f"**基础信息利润率：**{_profit_rate_text(result)}"
    )
    decision_text = (
        f"**决策：{decision}** ｜ **级别：{level}** ｜ **评分：{score_text}分**\n"
        f"建议采购：**{int(result.get('suggested_qty') or 0):,} 件**\n"
        f"可用库存：{result.get('available_stock') if result.get('available_stock') is not None else '—'} 件 ｜ "
        f"预测总销量：{result.get('forecast_total') if result.get('forecast_total') is not None else '—'} 件\n"
        f"库存覆盖：{result.get('inventory_days') if result.get('inventory_days') is not None else '—'} 天 ｜ "
        f"补货周期：{result.get('replenishment_cycle') if result.get('replenishment_cycle') is not None else '—'} 天 ｜ "
        f"紧急程度：{result.get('urgency_score') if result.get('urgency_score') is not None else '—'}"
    )
    reason = (result.get("reason") or "").strip()
    if reason:
        decision_text += f"\n**原因：**{reason}"

    elements = [
        {"tag": "div", "text": {"tag": "lark_md", "content": overview}},
        {"tag": "hr"},
        {"tag": "div", "text": {"tag": "lark_md", "content": "**📌 采购决策**\n" + decision_text}},
        {"tag": "hr"},
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": "**🧮 评分明细**\n" + _fmt_score_detail(result.get("score_detail")),
            },
        },
    ]

    advance_text = _format_advance_add_section(result)
    if advance_text:
        elements.extend([
            {"tag": "hr"},
            {"tag": "div", "text": {"tag": "lark_md", "content": advance_text}},
        ])

    ai = result.get("ai_analysis")
    ai_lines = ["**🤖 DeepSeek AI 评估**"]
    if ai:
        factors = ai.get("factors") or {}
        ai_lines.extend(f"- {key}：{value}" for key, value in factors.items())
        forecast = ai.get("forecast") or {}
        if forecast.get("assessment"):
            ai_lines.append(f"- 未来销量评估：{forecast['assessment']}")
        ai_lines.append(f"- 结论：{ai.get('conclusion') or '—'} ｜ 信心：{ai.get('confidence') or '—'}")
        if ai.get("reason"):
            ai_lines.append(f"- 理由：{ai['reason']}")
        for risk in (ai.get("risks") or [])[:5]:
            ai_lines.append(f"- 风险：{risk}")
    else:
        ai_lines.append("本次未启用/未获取 AI 评估")
    elements.extend([
        {"tag": "hr"},
        {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(ai_lines)}},
    ])

    cost = result.get("cost_table")
    if cost:
        channels = cost.get("channels") or {}
        cost_lines = ["**📊 成本表（三渠道 Profit）**"]
        for mode, label in (("sea", "海运"), ("air", "空派"), ("express", "快递")):
            channel = channels.get(mode) or {}
            cost_lines.append(
                f"- {label}：利润 ${channel.get('profit') if channel.get('profit') is not None else '—'}"
                f" ｜ 毛利率 {_fmt_percent(channel.get('margin'))}"
                f" ｜ {'盈利' if channel.get('profitable') else '亏损' if channel.get('profit') is not None else '未计算'}"
            )
        cost_check = result.get("cost_check") or {}
        if cost_check.get("reason"):
            cost_lines.append(f"- 结论：{cost_check['reason']}")
        elements.extend([
            {"tag": "hr"},
            {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(cost_lines)}},
        ])

    history = result.get("history") or []
    history_lines = ["**📈 历史对比趋势**"]
    if len(history) < 2:
        history_lines.append("暂无足够历史数据")
    else:
        for item in history[-8:]:
            history_lines.append(
                f"- {item.get('calc_date')}：评分 {item.get('purchase_score') if item.get('purchase_score') is not None else '—'}"
                f" ｜ 建议 {int(item.get('suggested_qty') or 0):,} 件"
                f" ｜ 库存 {item.get('inventory_days') if item.get('inventory_days') is not None else '—'} 天"
                f" ｜ {item.get('purchase_level') or '—'}"
            )
    elements.extend([
        {"tag": "hr"},
        {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(history_lines)}},
    ])
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": template,
            "title": {"tag": "plain_text", "content": "📊 自动补货决策 · 单 ASIN 分析完成"},
        },
        "elements": elements,
    }


def _format_private_report(result: dict) -> str:
    """将单ASIN计算结果格式化为私发文本（与网页数据分析详情同等详细）"""
    score = result.get("purchase_score")
    stock = result.get("available_stock")
    days = result.get("inventory_days")
    cycle = result.get("replenishment_cycle")
    fore = result.get("forecast_total")
    urg = result.get("urgency_score")
    reason = (result.get("reason") or "").strip()
    if not reason:
        ai = result.get("ai_analysis") or {}
        reason = (ai.get("reason") or ai.get("conclusion") or "").strip()

    lines = [
        "📊 自动补货决策 · 单ASIN分析完成",
        f"产品: {result.get('product_name') or '—'} ({result.get('asin', '')})",
        f"分析日期: {result.get('calc_date', '—')} ｜ 生命周期: {result.get('life_cycle') or '—'}",
        f"基础信息利润率: {_profit_rate_text(result)}",
        "",
        "【采购决策】",
        f"决策: {result.get('purchase_trigger') or '—'} ｜ 级别: {result.get('purchase_level') or '—'} ｜ 评分: {score if score is not None else '—'}分",
        f"建议采购: {int(result.get('suggested_qty') or 0):,} 件",
        f"可用库存: {stock if stock is not None else '—'} 件 ｜ 预测总销量: {fore if fore is not None else '—'} 件",
        f"库存覆盖: {days if days is not None else '—'} 天 ｜ 补货周期: {cycle if cycle is not None else '—'} 天 ｜ 紧急程度: {urg if urg is not None else '—'}",
    ]
    batches = (result.get("batch_plan") or {}).get("batches") or []
    if batches:
        for b in batches:
            lines.append(
                f"建议批次: 第{b.get('batch_no', '—')}批 {b.get('method') or ''} "
                f"到货{b.get('days', '—')}天 {b.get('qty', '—')}件"
            )
    if reason:
        lines.append(f"原因: {reason}")

    # 评分明细
    lines.append("")
    lines.append("【评分明细】")
    lines.append(_fmt_score_detail(result.get("score_detail")))

    advance_text = _format_advance_add_section(result)
    if advance_text:
        lines.append("")
        lines.append(advance_text)

    # DeepSeek AI 评估
    lines.append("")
    ai = result.get("ai_analysis")
    if ai:
        lines.append("【🤖 DeepSeek AI 评估】")
        lines.append(f"  基础信息利润率: {_profit_rate_text(result)}")
        factors = ai.get("factors") or {}
        if factors:
            lines.append("多维评估:")
            lines.extend(f"  {k}: {v}" for k, v in factors.items())
        fc = ai.get("forecast") or {}
        if fc:
            lines.append(f"📈 未来销量评估: {fc.get('assessment') or ''}")
            if fc.get("suggested_forecast_total") is not None:
                lines.append(f"  AI建议预测总量: {int(fc['suggested_forecast_total']):,} ｜ 趋势: {fc.get('trend') or '—'}")
        ai_parts = [f"结论: {ai.get('conclusion') or '—'}"]
        if ai.get("suggested_qty") is not None:
            ai_parts.append(f"建议数量: {int(ai['suggested_qty']):,}")
        if ai.get("confidence"):
            ai_parts.append(f"信心: {ai['confidence']}")
        lines.append("  " + " ｜ ".join(ai_parts))
        if ai.get("reason"):
            lines.append(f"理由: {ai['reason']}")
        risks = ai.get("risks") or []
        if risks:
            lines.append("风险:")
            lines.extend(f"  • {r}" for r in risks)
    else:
        lines.append("【🤖 DeepSeek AI 评估】本次未启用/未获取AI评估")

    # 成本表（三渠道 Profit）
    lines.append("")
    ct = result.get("cost_table")
    if ct:
        ch = ct.get("channels") or {}
        lines.append("【📊 成本表（三渠道 Profit）】")
        season = "旺季" if ct.get("is_peak") else "淡季"
        if ct.get("freight_basis") == "weight":
            basis = (
                f"按四源最大重量计费 {ct.get('chargeable_weight_kg') or ct.get('weight_kg') or 0}kg"
                f"（{ct.get('chargeable_weight_label') or '未知来源'}）"
            )
        else:
            basis = "四种重量来源均缺失，未计算运费和利润"
        sea_fee = (ch.get("sea") or {}).get("freight_fee")
        air_fee = (ch.get("air") or {}).get("freight_fee")
        exp_fee = (ch.get("express") or {}).get("freight_fee")
        fee_text = lambda value: f"{value}￥/kg" if value is not None else "-"
        lines.append(
            f"售价 ${ct.get('price')} ｜ 运费阶段: {season}"
            f"（海运{fee_text(sea_fee)}/空派{fee_text(air_fee)}/快递{fee_text(exp_fee)}） ｜ {basis}"
        )
        lines.append("渠道 | 售价($) | 单件运费($) | 单件利润($) | 毛利率 | 盈亏")
        for m in ("sea", "air", "express"):
            c = ch.get(m)
            if not c:
                continue
            margin = f"{(c['margin'] * 100):.1f}%" if c.get("margin") is not None else "-"
            freight_usd = f"${c['freight_fee_usd']}" if c.get("freight_fee_usd") is not None else "-"
            profit = f"${c['profit']}" if c.get("profit") is not None else "-"
            state = "未计算" if c.get("profit") is None else ("盈利" if c.get("profitable") else "亏损")
            lines.append(
                f"{c.get('label')} | ${ct.get('price')} | {freight_usd} | "
                f"{profit} | {margin} | {state}"
            )
        if ct.get("cost_price_cny") is not None:
            lines.append(
                f"采购成本: ¥{ct.get('cost_price_cny')}/件（≈${ct.get('unit_cost')} USD，汇率 {ct.get('exchange_rate')}）"
            )
        ck = result.get("cost_check") or {}
        if ck.get("reason"):
            lines.append(f"结论: {ck['reason']}")
    else:
        lines.append("【📊 成本表（三渠道 Profit）】无成本表数据")

    # 历史对比趋势
    lines.append("")
    history = result.get("history") or []
    lines.append("【历史对比趋势】")
    if len(history) < 2:
        lines.append("  暂无足够历史数据，连续多日计算后将形成趋势")
    else:
        for h in history[-10:]:
            lines.append(
                f"  {h['calc_date']}: 评分{h['purchase_score'] if h['purchase_score'] is not None else '—'} / "
                f"建议{int(h['suggested_qty'] or 0):,}件 / 库存{h['inventory_days'] if h['inventory_days'] is not None else '—'}天 / {h['purchase_level'] or '—'}"
            )

    return "\n".join(lines)


async def _notify_operator_private(asin: str, result: dict, session: AsyncSession) -> dict:
    """计算成功后私发分析结果给对应运营负责人（飞书单聊）

    通过 Product.primary_operator → Operator.feishu_user_id 匹配接收人；
    负责人未绑定飞书UID / 未配置应用机器人 / 发送失败等情况均不阻断主流程，仅记录日志。
    """
    prod = (await session.execute(
        select(Product.primary_operator).where(Product.asin == asin)
    )).scalar_one_or_none()
    if not prod:
        return {"sent": False, "reason": "产品未配置负责人"}
    from app.services.operator_sync import clean_operator_name
    primary = clean_operator_name(prod)
    if not primary:
        return {"sent": False, "reason": "产品负责人为空"}
    uid = (await session.execute(
        select(Operator.feishu_user_id).where(Operator.name == primary)
    )).scalar_one_or_none()
    if not uid:
        return {"sent": False, "reason": f"负责人「{primary}」未绑定飞书UID", "operator": primary}

    notifier = FeishuNotifier()
    if notifier.app_mode:
        err = await notifier.send_private_card(uid, _format_private_report_card(result))
        if err is None:
            logger.info("已私发分析结果 ASIN=%s → 负责人「%s」", asin, primary)
            return {"sent": True, "operator": primary}
        logger.warning("飞书私发失败 ASIN=%s → 负责人「%s」: %s", asin, primary, err)
        return {"sent": False, "reason": err, "operator": primary}
    return {"sent": False, "reason": "飞书应用机器人未配置", "operator": primary}


async def _calculate_and_notify_single(
    asin: str,
    progress: dict | None = None,
    on_progress=None,
) -> dict:
    """使用数据库现有数据计算单个 ASIN，并私发负责人。"""
    if progress is not None:
        progress.update({
            "total": 2,
            "done": 0,
            "percent": 10,
            "current_asin": asin,
            "stage": "计算分析",
        })
        if on_progress is not None:
            await on_progress()

    stats: dict = {"asin": asin}
    async with async_session_factory() as session:
        result = await run_single_calculation(asin, session)
        await session.commit()

        if result.get("skipped"):
            stats.update({"skipped": True, "reason": result.get("reason")})
        elif "error" in result:
            stats.update({"error": result["error"]})
        else:
            if progress is not None:
                progress.update({"done": 1, "percent": 50, "stage": "私发负责人"})
                if on_progress is not None:
                    await on_progress()
            stats["notify"] = await _notify_operator_private(asin, result, session)

    if progress is not None:
        progress.update({"done": 2, "percent": 100, "current_asin": None, "stage": None})
        if on_progress is not None:
            await on_progress()
    return stats


async def _run_single_with_sync(asin: str, progress: dict | None = None) -> dict:
    """同步并分析：先全量重拉四类数据 → 单品计算 → 私发负责人

    同步为全量同步（与定时任务同源同口径），耗时较长，故整体作为后台任务执行并回报进度。
    任一同步失败即停止，不使用旧数据继续计算。
    """
    from app.tasks.sync_tasks import (
        sync_sales_data, sync_inventory, sync_purchase_orders, sync_purchase_order_items,
    )

    steps = [
        ("同步销量数据", sync_sales_data),
        ("同步库存数据", sync_inventory),
        ("同步待到货量", sync_purchase_orders),
        ("同步采购单产品明细", lambda: sync_purchase_order_items(mode="recent30")),
    ]
    total_steps = len(steps) + 1
    sync_errors: list[str] = []
    if progress is not None:
        progress["total"] = total_steps
        progress["done"] = 0
        progress["percent"] = 0
        progress["current_asin"] = asin
        progress["stage"] = steps[0][0]

    for i, (name, fn) in enumerate(steps):
        if progress is not None:
            progress["stage"] = name
        try:
            await fn()
        except Exception as e:  # noqa: BLE001
            logger.error("手动分析前%s失败 ASIN=%s: %s", name, asin, e)
            sync_errors.append(f"{name}: {e}")
            break
        if progress is not None:
            progress["done"] = i + 1
            progress["percent"] = round((i + 1) / total_steps * 100)

    if sync_errors:
        raise RuntimeError("同步并分析已停止：" + "；".join(sync_errors))

    if progress is not None:
        progress["stage"] = "计算分析"

    stats = await _calculate_and_notify_single(asin)

    if progress is not None:
        progress["done"] = total_steps
        progress["percent"] = 100
        progress["stage"] = None
    return stats


@router.post("/trigger/{asin}")
async def trigger_single_calculation(
    request: Request,
    asin: str,
    force: bool = Query(False, description="定时同步窗口内强制触发（默认拒绝，避免抢占定时任务配额）"),
):
    """同步并分析单个 ASIN：重新拉取四类基础数据，再计算并私发负责人。

    Phase 3 / B-06：07:00–09:00 定时同步窗口内默认拒绝（force=true 可强制）；
    同类任务串行 + 最小间隔，避免并发全量同步互相争抢外部接口。
    """
    if manual_guard.in_sync_window() and not force:
        raise HTTPException(status_code=409, detail=manual_guard.window_reason())
    ok, deny = await manual_guard.manual_gate.acquire("single-fullsync")
    if not ok:
        raise HTTPException(status_code=429, detail=deny)
    progress = {"total": 0, "done": 0, "percent": 0, "current_asin": asin, "stage": None}

    async def _guarded():
        try:
            return await _run_single_with_sync(asin, progress=progress)
        finally:
            manual_guard.manual_gate.release("single-fullsync")

    job_id = _start_job(_guarded, progress=progress, kind="single")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": f"ASIN {asin} 已提交：正在同步数据后分析",
        "job_id": job_id,
        "status": "running",
    }


@router.post("/analyze/{asin}")
async def analyze_single_current(request: Request, asin: str):
    """立即分析：不拉取任何外部数据，直接基于当前数据库数据计算并私发负责人。"""
    progress = {
        "total": 2,
        "done": 0,
        "percent": 0,
        "current_asin": asin,
        "stage": "准备计算",
    }

    async def _direct():
        return await _calculate_and_notify_single(asin, progress=progress)

    job_id = _start_job(_direct, progress=progress, kind="single-analysis")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": f"ASIN {asin} 已提交：正在基于当前数据库数据分析",
        "job_id": job_id,
        "status": "running",
    }


async def _load_latest_result_for_notify(asin: str, session: AsyncSession) -> dict | None:
    """从库中还原某 ASIN 最新一次计算结果的完整字典（用于「立刻发送」不重算、直接私发）"""
    row = (await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date.desc())
        .limit(1)
    )).scalar_one_or_none()
    if row is None:
        return None

    prod = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()

    # AI 评估：取该 ASIN 最新一次成功的采购评估（与计算结果同源）
    ai_analysis = None
    ai_row = (await session.execute(
        select(AiEvaluation.output_data)
        .where(
            AiEvaluation.asin == asin,
            AiEvaluation.eval_type == "purchase_advice",
            AiEvaluation.status == "success",
        )
        .order_by(AiEvaluation.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    if ai_row:
        ai_analysis = _parse_json(ai_row)
        if not isinstance(ai_analysis, dict):
            ai_analysis = None

    # 成本表（与 /cost-table 接口同口径重算）
    cost_table = None
    cost_ok, cost_reason = None, ""
    try:
        from app.services import new_product_policy
        from app.tasks.calculation_tasks import _get_new_product_cfg
        from app.models.product_cost import ProductCost

        if prod is not None:
            cfg = await _get_new_product_cfg(session)
            cost_row = (await session.execute(
                select(ProductCost).where(ProductCost.asin == asin)
            )).scalar_one_or_none()
            override = {}
            if cost_row is not None:
                override = {
                    k: getattr(cost_row, k)
                    for k in (
                        "price", "cost_cny", "exchange_rate", "length_cm", "width_cm", "height_cm",
                        "weight_kg", "freight_sea_cny", "freight_air_cny", "freight_express_cny",
                        "sorting_fee", "referral_fee", "packing_fee", "inbound_fee", "storage_fee",
                        "ad_fee", "return_loss", "over_threshold_loss", "misc_fee", "notes",
                    )
                    if getattr(cost_row, k) is not None
                }
            cost_table = new_product_policy.calc_cost_table(prod, cfg=cfg, override=override)
            cost_ok, cost_reason = new_product_policy.check_cost_table(cost_table)
    except Exception as e:  # noqa: BLE001
        logger.warning("还原成本表失败 ASIN=%s: %s", asin, e)
        cost_table = None

    # 历史对比趋势
    history_rows = (await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date)
    )).scalars().all()
    history = [
        {
            "calc_date": r.calc_date.isoformat(),
            "purchase_score": r.purchase_score,
            "suggested_qty": r.suggested_qty,
            "inventory_days": r.inventory_days,
            "purchase_level": r.purchase_level,
            "purchase_trigger": r.purchase_trigger,
        }
        for r in history_rows
    ]

    batch_plan = _parse_json(row.batch_plan)
    if not isinstance(batch_plan, dict):
        batch_plan = {}
    score_detail = _parse_json(row.score_detail)

    return {
        "asin": asin,
        "product_name": prod.product_name if prod else None,
        "profit_rate": prod.profit_rate if prod else None,
        "calc_date": row.calc_date.isoformat(),
        "life_cycle": row.life_cycle,
        "forecast_total": row.forecast_total,
        "available_stock": row.available_stock,
        "inventory_days": row.inventory_days,
        "replenishment_cycle": row.replenishment_cycle,
        "urgency_score": row.urgency_score,
        "purchase_trigger": row.purchase_trigger,
        "suggested_qty": row.suggested_qty,
        "batch_plan": batch_plan,
        "purchase_score": row.purchase_score,
        "purchase_level": row.purchase_level,
        "score_detail": score_detail,
        "ai_analysis": ai_analysis,
        "reason": "",
        "cost_table": cost_table,
        "cost_check": {"ok": cost_ok, "reason": cost_reason},
        "history": history,
    }


@router.post("/trigger/{asin}/notify")
async def notify_single_result(asin: str, session: AsyncSession = Depends(get_session)):
    """将某 ASIN 最新一次分析报告私发给对应运营负责人（不重算，仅发送）"""
    result = await _load_latest_result_for_notify(asin, session)
    if result is None:
        raise HTTPException(status_code=404, detail=f"ASIN {asin} 暂无计算结果，请先执行「立即分析」")
    notify = await _notify_operator_private(asin, result, session)
    if not notify.get("sent"):
        return {
            "message": f"未发送：{notify.get('reason', '未知原因')}",
            "notify": notify,
            "calc_date": result["calc_date"],
        }
    return {
        "message": f"已将 {asin}（{result['calc_date']}）的分析报告私发给负责人「{notify.get('operator')}」",
        "notify": notify,
        "calc_date": result["calc_date"],
    }


@router.get("/daily-report")
async def daily_report(
    include_results: bool = Query(True, description="是否返回全部结果明细（看板可传 false 减少负载）"),
    plan_id: Optional[int] = Query(None, description="方案ID：只统计方案筛选出的 ASIN"),
    session: AsyncSession = Depends(get_session),
):
    """兼容接口：摘要请求走短缓存，明细请求保持原返回结构。"""
    scope_asins = await _plan_scope_asins(session, plan_id)
    if include_results:
        return await get_daily_summary(
            session,
            include_results=True,
            asins=scope_asins,
        )
    return await cached_daily_report_summary(
        f"daily-summary:{plan_id or 'all'}:{date.today().isoformat()}",
        lambda: get_daily_summary(
            session,
            include_results=False,
            asins=scope_asins,
        ),
    )


@router.get("/daily-report/summary")
async def daily_report_summary(
    plan_id: Optional[int] = Query(None, description="方案ID：只统计方案筛选出的 ASIN"),
    levels: Optional[str] = Query(None, description="产品等级，逗号分隔"),
    lifecycles: Optional[str] = Query(None, description="生命周期，逗号分隔"),
    session: AsyncSession = Depends(get_session),
):
    """轻量日报摘要：只返回 KPI、提醒和汇总，不计算结果明细趋势。"""
    scope_asins = await _plan_scope_asins(session, plan_id)
    key = (
        f"daily-summary:{plan_id or 'all'}:{levels or ''}:{lifecycles or ''}:"
        f"{date.today().isoformat()}"
    )
    return await cached_daily_report_summary(
        key,
        lambda: get_daily_summary(
            session,
            include_results=False,
            levels=levels,
            lifecycles=lifecycles,
            asins=scope_asins,
        ),
    )


@router.get("/daily-report/results")
async def daily_report_results(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    plan_id: Optional[int] = Query(None, description="方案ID：只统计方案筛选出的 ASIN"),
    levels: Optional[str] = Query(None, description="产品等级，逗号分隔"),
    lifecycles: Optional[str] = Query(None, description="生命周期，逗号分隔"),
    session: AsyncSession = Depends(get_session),
):
    """分页日报结果：只装配当前页详情。"""
    scope_asins = await _plan_scope_asins(session, plan_id)
    return await get_daily_results_page(
        session,
        page=page,
        page_size=page_size,
        levels=levels,
        lifecycles=lifecycles,
        asins=scope_asins,
    )


# ==================== 一键流程（同步日志页）：刷新数据 / 全量分析并发送日报 ====================


async def _running_heavy_ops() -> list[str]:
    """当前仍在跑的重任务类型（同步任务 / 一键全量同步 / 刷新数据 / 全量分析）

    用于一键流程的并发保护：全量同步、全量计算都会长时间占用外部接口与 DB，
    互相叠加会抢配额、也会让"结果到底基于哪一版数据"说不清。

    自愈：单项同步正常都在 30 分钟内跑完；超过 60 分钟仍 running 的一律视为
    进程已死（Docker 引擎重启/进程被杀，日志没有终态），就地标记 interrupted 后
    不再计入——否则一条孤儿记录会把一键流程永久卡死（与启动巡检 mark_stale_running_interrupted
    同一口径，只是提前生效）。
    """
    stale_cutoff = datetime.now() - timedelta(minutes=60)
    single_types = [s.key for s in sync_sequence.daily_sync_steps()]
    async with async_session_factory() as session:
        await session.execute(
            update(SyncLog)
            .where(SyncLog.status == "running", SyncLog.level == "task",
                   SyncLog.started_at < stale_cutoff,
                   SyncLog.sync_type.in_(single_types))
            .values(status="interrupted", completed_at=datetime.now(),
                    error_message="进程中断：超过 60 分钟未写入终态，已由一键流程并发检查标记")
        )
        await session.commit()
        rows = await session.execute(
            select(SyncLog.sync_type).where(SyncLog.status == "running", SyncLog.level == "task")
        )
    return sorted({r[0] for r in rows.all()})


@router.post("/refresh-foundation")
async def trigger_refresh_foundation(
    request: Request,
    force: bool = Query(False, description="有任务在跑时强制执行"),
):
    """一键刷新数据：基础数据刷新（新老品 → 等级 → 节日 → 生命周期 → 语义分类）

    不抓外部数据，只按当前库内数据重算派生字段；对应每天 09:00 主流程里的 refresh_foundation。
    任务大厅的任务与手动单ASIN触发都**不**做这一步，故单独提供按钮。
    """
    running = await _running_heavy_ops()
    if running and not force:
        raise HTTPException(status_code=409, detail=(
            f"当前有任务正在执行（{'、'.join(running)}），刷新基础数据会与之争抢资源；"
            "如需强制执行请加 force=true"))
    job_id = _start_job(ops_pipeline.refresh_foundation_only, kind="foundation-refresh")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {"message": "一键刷新数据已提交：正在重算 新老品/等级/节日/生命周期",
            "job_id": job_id, "status": "running"}


@router.post("/full-analysis-report")
async def trigger_full_analysis_report(
    request: Request,
    with_report: bool = Query(True, description="是否生成并推送日报到飞书"),
    with_image: bool = Query(True, description="是否附带推送日报大屏图（需 with_report=true）"),
    force: bool = Query(False, description="有任务在跑时强制执行"),
):
    """一键全量分析并发送日报：全量计算（所有启用产品，忽略等级频率）→ 生成并推送日报

    与每天 09:00 主流程同口径的后半段（基础数据刷新请先点「一键刷新数据」）。
    """
    running = await _running_heavy_ops()
    if running and not force:
        raise HTTPException(status_code=409, detail=(
            f"当前有任务正在执行（{'、'.join(running)}），全量计算会与之争抢资源；"
            "如需强制执行请加 force=true"))

    async def _run():
        return await ops_pipeline.run_full_analysis_and_report(
            with_report=with_report, with_image=with_image)

    job_id = _start_job(_run, kind="full-analysis-report")
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {"message": "一键全量分析并发送日报已提交：全量计算 → 生成并推送日报",
            "job_id": job_id, "status": "running", "with_report": with_report,
            "with_image": with_image}


@router.post("/daily-report/push")
async def push_daily_report(session: AsyncSession = Depends(get_session)):
    """手动推送日报到飞书"""
    summary = await get_daily_summary(session)

    # AI 日报总结（启用时自动生成，失败不影响推送）
    if ai_eval.ai_enabled():
        try:
            summary = await ai_eval.generate_daily_report_ai(summary, session)
        except Exception as e:
            logger.warning(f"AI 日报生成失败，使用规则日报推送: {e}")

    # 群白名单：参数设置里配置，可多个群，逗号分隔
    whitelist = await config_service.get_param(session, "feishu_group_whitelist") or ""
    chat_ids = [c.strip() for c in str(whitelist).split(",") if c.strip()]
    notifier = FeishuNotifier(chat_ids=chat_ids or None)
    if not notifier.app_mode and not notifier.webhook_url:
        raise HTTPException(
            status_code=400,
            detail="飞书通知未配置，请在.env中设置 FEISHU_APP_ID/FEISHU_APP_SECRET/FEISHU_CHAT_ID（应用机器人）或 FEISHU_WEBHOOK_URL",
        )
    if notifier.app_mode and not notifier.chat_id:
        raise HTTPException(
            status_code=400,
            detail="飞书应用机器人未配置接收群，请在.env中设置 FEISHU_CHAT_ID（可运行 tools/feishu_discover_chats.py 查看机器人所在群）",
        )

    success = await notifier.send_daily_report(summary)
    if not success:
        raise HTTPException(status_code=500, detail="飞书消息发送失败")

    # 日报可视化大屏图片（失败不影响文本日报推送结果）
    image_ok = False
    if notifier.app_mode:
        try:
            from app.services.report_image import generate_and_send
            image_ok = await generate_and_send(notifier)
        except Exception as e:
            logger.error(f"日报大屏图片发送失败: {e}")

    return {
        "message": "日报已推送至飞书",
        "image_sent": image_ok,
        "summary": {
            "total_asins": summary["total_asins"],
            "immediate_count": summary["immediate_count"],
            "observe_count": summary["observe_count"],
            "pause_count": summary["pause_count"],
        },
    }


# ==================== 任务大厅（自定义任务） ====================

async def _run_multi_asin_task(levels: str, lifecycles: str | None, with_report: bool,
                               with_image: bool, progress: dict | None = None) -> dict:
    """任务大厅-多ASIN：使用数据库现有数据直接计算，可选生成并推送日报。"""
    if progress is not None:
        progress["stage"] = "计算"
    stats = await run_level_calculation(levels, progress=progress, lifecycles=lifecycles)
    result: dict = {
        "levels": levels,
        "lifecycles": lifecycles,
        "calc": {k: stats.get(k) for k in ("total", "success", "failed", "immediate", "observe", "pause")},
    }
    if not with_report:
        return result

    if progress is not None:
        progress["stage"] = "生成并推送日报"
    async with async_session_factory() as session:
        summary = await get_daily_summary(session, levels=levels, lifecycles=lifecycles)
        if ai_eval.ai_enabled():
            try:
                summary = await ai_eval.generate_daily_report_ai(summary, session)
            except Exception as e:  # noqa: BLE001
                logger.warning("AI 日报生成失败，使用规则日报推送: %s", e)
        whitelist = await config_service.get_param(session, "feishu_group_whitelist") or ""
    chat_ids = [c.strip() for c in str(whitelist).split(",") if c.strip()]
    notifier = FeishuNotifier(chat_ids=chat_ids or None)
    if not notifier.app_mode and not notifier.webhook_url:
        result["report"] = {"sent": False, "reason": "飞书通知未配置"}
        return result
    ok = await notifier.send_daily_report(summary)
    image_ok = False
    if ok and with_image and notifier.app_mode:
        try:
            from app.services.report_image import generate_and_send

            image_ok = await generate_and_send(notifier)
        except Exception as e:  # noqa: BLE001
            logger.error("日报大屏图片发送失败: %s", e)
    result["report"] = {
        "sent": ok,
        "image_sent": image_ok,
        "total_asins": summary.get("total_asins"),
        "immediate_count": summary.get("immediate_count"),
        "observe_count": summary.get("observe_count"),
        "pause_count": summary.get("pause_count"),
    }
    if progress is not None:
        progress["stage"] = None
    return result


@router.post("/task-hall/multi")
async def trigger_task_hall_multi(
    request: Request,
    levels: str = Query(..., description="产品等级，如 SA / S,A,B"),
    lifecycles: Optional[str] = Query(None, description="生命周期，逗号分隔，如 启动期,增长期,热卖期；不传=全部"),
    with_report: bool = Query(True, description="是否生成并推送日报到飞书"),
    with_image: bool = Query(False, description="是否附带推送日报大屏大图（需 with_report=true）"),
):
    """任务大厅-多ASIN任务：立即按「等级 + 生命周期」跑完整流程（计算 → 日报 → 推送）"""
    if not _normalize_levels(levels):
        raise HTTPException(status_code=400, detail=f"无效产品等级: {levels}，支持 S/A/B/C/D")
    progress = {"total": 0, "done": 0, "percent": 0, "current_asin": None, "stage": "计算"}
    job_id = _start_job(
        lambda: _run_multi_asin_task(levels, lifecycles, with_report, with_image, progress),
        progress=progress,
        kind="task-hall-multi",
        params={
            "levels": levels,
            "lifecycles": lifecycles,
            "with_report": with_report,
            "with_image": with_image,
        },
        created_by=current_login_name(request),
    )
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, job_id)
    return {
        "message": "多ASIN任务已提交，将直接使用现有数据计算",
        "job_id": job_id,
        "status": "running",
    }


@router.get("/task-hall/multi/latest")
async def latest_task_hall_multi():
    """任务大厅-多ASIN任务：返回最近一次任务，供页面刷新后恢复进度/结果"""
    jobs = [j for j in _jobs.values() if j.get("kind") == "task-hall-multi"]
    if not jobs:
        return {"job": None}
    return {"job": max(jobs, key=lambda j: j["started_at"])}


@router.get("/task-hall/jobs")
async def list_task_hall_jobs(limit: int = Query(200, ge=1, le=500)):
    """任务大厅统一列表：多 ASIN、单 ASIN 私发、成本表导入。"""
    kinds = ("task-hall-multi", "task-hall-single", "plan-analysis", "cost-import")
    rows = await job_store.list_jobs(kinds=kinds, limit=limit)
    items = {row["job_id"]: row for row in rows}

    # 运行中的内存任务状态优先，确保 30 秒刷新时能看到当前进度。
    for job_id, live in _jobs.items():
        if live.get("kind") not in kinds:
            continue
        started = live.get("started_at")
        finished = live.get("finished_at")
        base = items.get(job_id, {})
        base = {
            **base,
            "job_id": job_id,
            "kind": live.get("kind"),
            "status": live.get("status"),
            "operator": live.get("operator"),
            "created_by": live.get("created_by") or base.get("created_by"),
            "created_at": base.get("created_at") or (
                datetime.fromtimestamp(started).isoformat() if started else None
            ),
            "started_at": datetime.fromtimestamp(started).isoformat() if started else base.get("started_at"),
            "completed_at": datetime.fromtimestamp(finished).isoformat() if finished else base.get("completed_at"),
            "params": live.get("params") or base.get("params"),
            "progress": live.get("progress") or base.get("progress"),
            "result": live.get("stats") or base.get("result"),
            "error": live.get("error") or base.get("error"),
        }
        items[job_id] = base

    for task_id, live in _single_tasks.items():
        if task_id not in items:
            items[task_id] = {
                "job_id": task_id,
                "kind": "task-hall-single",
                "status": live.get("status"),
                "operator": live.get("operator"),
                "created_by": live.get("created_by"),
                "created_at": live.get("created_at"),
                "started_at": live.get("started_at"),
                "completed_at": live.get("finished_at"),
                "params": {
                    "asin": live.get("asin"),
                    "run_at": live.get("run_at"),
                    "product_operator": live.get("product_operator"),
                },
                "progress": live.get("progress"),
                "result": live.get("stats"),
                "error": live.get("error"),
            }
        else:
            items[task_id].update({
                "status": live.get("status"),
                "operator": live.get("operator"),
                "created_by": live.get("created_by"),
                "started_at": live.get("started_at"),
                "completed_at": live.get("finished_at"),
                "progress": live.get("progress"),
                "result": live.get("stats"),
                "error": live.get("error"),
            })

    type_labels = {
        "task-hall-multi": "多 ASIN 任务",
        "task-hall-single": "单 ASIN 报告私发",
        "plan-analysis": "方案分析任务",
        "cost-import": "成本表导入",
    }
    status_labels = {
        "pending": "等待中",
        "scheduled": "待执行",
        "running": "执行中",
        "done": "成功",
        "failed": "失败",
        "cancelled": "已取消",
        "interrupted": "已中断",
    }
    result = []
    for row in items.values():
        result.append({
            **row,
            "type_label": type_labels.get(row.get("kind"), row.get("kind") or "任务"),
            "status_label": status_labels.get(row.get("status"), row.get("status") or "-"),
        })
    result.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
    return {"items": result[:limit]}


# 任务大厅-单ASIN定时私发任务（内存登记；API 重启后待执行任务丢失，需重新创建）
_single_tasks: dict[str, dict] = {}


async def _run_single_notify_task(task: dict) -> None:
    """执行单 ASIN 报告私发任务：直接使用现有数据计算 → 私发负责人。"""
    # Phase 3 / B-03：外置调度器可能已注册但用户随后取消了任务 → 执行前复核，避免误发
    try:
        row = await job_store.fetch_job(task.get("id") or task.get("task_id"))
        if row and row.get("status") == "cancelled":
            logger.info("任务已取消，跳过执行 task_id=%s", task.get("id"))
            return
    except Exception as e:  # noqa: BLE001
        logger.warning("执行前复核任务状态失败（继续执行）: %s", e)
    task["status"] = "running"
    task["started_at"] = datetime.now().isoformat(timespec="seconds")
    task["progress"] = {
        "total": 2,
        "done": 0,
        "percent": 10,
        "current_asin": task["asin"],
        "stage": "计算分析",
    }
    await job_store.save_task_hall_single(task)   # Phase 3 / B-04：落库留痕

    async def _persist_progress() -> None:
        await job_store.save_task_hall_single(task)

    try:
        task["stats"] = await _calculate_and_notify_single(
            task["asin"],
            progress=task["progress"],
            on_progress=_persist_progress,
        )
        task["status"] = "done"
    except Exception as e:  # noqa: BLE001
        task["status"] = "failed"
        task["error"] = str(e)
        logger.error("任务大厅单ASIN任务执行失败 ASIN=%s: %s", task["asin"], e)
    finally:
        task["finished_at"] = datetime.now().isoformat(timespec="seconds")
        await job_store.save_task_hall_single(task)


@router.post("/task-hall/single")
async def create_task_hall_single(
    request: Request,
    asin: str = Query(..., description="ASIN"),
    operator: Optional[str] = Query(None, description="负责人姓名；填写时需与该ASIN产品负责人一致，防止发错人"),
    run_at: Optional[str] = Query(None, description="定时执行时间（ISO，如 2026-10-08T09:00）；不传=立即执行"),
    session: AsyncSession = Depends(get_session),
):
    """任务大厅-单ASIN报告私发任务：立即或定时私发某 ASIN 分析结果给负责人"""
    asin = (asin or "").strip()
    if not asin:
        raise HTTPException(status_code=400, detail="ASIN 不能为空")
    product = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail=f"未找到 ASIN {asin}")

    from app.services.operator_sync import clean_operator_name

    product_operator = clean_operator_name(product.primary_operator)
    op = (operator or "").strip()
    if op and op != product_operator:
        raise HTTPException(
            status_code=400,
            detail=f"负责人不匹配：ASIN {asin} 实际负责人为「{product_operator or '未配置'}」，与所选「{op}」不一致",
        )

    task_id = uuid.uuid4().hex[:12]
    task = {
        "id": task_id,
        "asin": asin,
        "operator": op or product_operator,
        "created_by": current_login_name(request),
        "product_operator": product_operator,
        "run_at": run_at,
        "status": "pending",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "started_at": None,
        "finished_at": None,
        "stats": None,
        "error": None,
        "progress": {
            "total": 2,
            "done": 0,
            "percent": 0,
            "current_asin": asin,
            "stage": "等待执行",
        },
    }

    if run_at:
        from apscheduler.triggers.date import DateTrigger

        from app.tasks.scheduler import get_scheduler

        scheduler = get_scheduler()
        try:
            run_dt = datetime.fromisoformat(run_at)
        except ValueError:
            raise HTTPException(status_code=400, detail="定时时间格式不正确（应为 ISO，如 2026-10-08T09:00）")
        if run_dt <= datetime.now():
            raise HTTPException(status_code=400, detail="定时时间需晚于当前时间")
        task["status"] = "scheduled"
        _single_tasks[task_id] = task
        await job_store.save_task_hall_single(task)   # B-04：定时任务落库（重启后可恢复）
        if scheduler is not None:
            scheduler.add_job(
                _run_single_notify_task,
                trigger=DateTrigger(run_date=run_dt),
                args=[task],
                id=f"task_hall_single_{task_id}",
                name=f"单ASIN私发 {asin}",
                replace_existing=True,
            )
            from app.services.audit_service import bind_job_to_request

            bind_job_to_request(request, task_id)
            return {"message": f"定时任务已创建，将于 {run_dt:%Y-%m-%d %H:%M} 执行", "task": task}
        # Phase 3 / B-03：调度器已外置为独立服务 → 由调度服务轮询 task_jobs 并注册执行
        from app.services.audit_service import bind_job_to_request

        bind_job_to_request(request, task_id)
        return {
            "message": f"定时任务已登记，将于 {run_dt:%Y-%m-%d %H:%M} 由调度服务执行",
            "task": task,
        }

    _single_tasks[task_id] = task
    await job_store.save_task_hall_single(task)       # B-04：立即任务落库
    asyncio.create_task(_run_single_notify_task(task))
    from app.services.audit_service import bind_job_to_request

    bind_job_to_request(request, task_id)
    return {"message": "任务已提交，正在直接计算并私发", "task": task}


@router.get("/task-hall/single")
async def list_task_hall_single():
    """任务大厅-单ASIN私发任务列表（内存实时态 + 数据库中 api 重启前的历史）

    Phase 3 / B-04：内存里没有的任务（例如 API 重启过）从 task_jobs 表补齐，
    这样"任务列表"不再因重启整片消失。
    """
    tasks = {t["id"]: t for t in _single_tasks.values()}
    try:
        for row in await job_store.list_jobs(kind="task-hall-single", limit=100):
            if row["job_id"] in tasks:
                continue
            params = row.get("params") or {}
            tasks[row["job_id"]] = {
                "id": row["job_id"],
                "asin": params.get("asin"),
                "operator": row.get("operator"),
                "created_by": row.get("created_by"),
                "run_at": params.get("run_at"),
                "status": row["status"],
                "created_at": row.get("created_at"),
                "started_at": row.get("started_at"),
                "finished_at": row.get("completed_at"),
                "progress": row.get("progress"),
                "stats": row.get("result"),
                "error": row.get("error"),
                "from_db": True,
            }
    except Exception as e:  # noqa: BLE001
        logger.warning("读取任务大厅历史失败: %s", e)
    return {"tasks": sorted(tasks.values(), key=lambda t: str(t.get("created_at") or ""), reverse=True)}


@router.delete("/task-hall/single/{task_id}")
async def cancel_task_hall_single(task_id: str):
    """取消（或删除）任务大厅-单ASIN私发任务"""
    task = _single_tasks.pop(task_id, None)
    await job_store.mark_cancelled(task_id)   # B-04：取消也留痕（含重启前的定时任务）
    if task is None:
        # 内存没有：可能是 API 重启前创建的任务，DB 里有记录就按"已取消"处理
        if await job_store.fetch_job(task_id) is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return {"message": "任务已取消（来自任务历史）"}
    from app.tasks.scheduler import get_scheduler

    scheduler = get_scheduler()
    if scheduler is not None:
        try:
            scheduler.remove_job(f"task_hall_single_{task_id}")
        except Exception:  # noqa: BLE001
            pass
    return {"message": "任务已取消"}


# ==================== 运行事实可解释（Phase 0 / G-06） ====================

@router.get("/skip-logs", summary="静默跳过记录（节日门禁等）")
async def list_skip_logs(
    calc_date: Optional[str] = Query(None, description="查询日期 YYYY-MM-DD，缺省今天"),
    gate: Optional[str] = Query(None, description="按闸门过滤，如 '节日门禁'"),
    limit: int = Query(200, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    """列出当日"静默跳过"的产品（不写 calculation_results，只写 calculation_skip_logs）。"""
    try:
        d = date.fromisoformat(calc_date.strip()) if calc_date else date.today()
    except ValueError:
        raise HTTPException(status_code=400, detail="calc_date 格式错误，应为 YYYY-MM-DD")

    q = select(CalculationSkipLog).where(CalculationSkipLog.calc_date == d)
    if gate:
        q = q.where(CalculationSkipLog.gate == gate.strip())
    rows = (await session.execute(q.order_by(CalculationSkipLog.id.desc()).limit(limit))).scalars().all()

    return {
        "calc_date": d.isoformat(),
        "count": len(rows),
        "items": [
            {
                "asin": r.asin,
                "gate": r.gate,
                "festival": r.festival,
                "festival_name": r.festival_name,
                "next_festival_date": r.next_festival_date.isoformat() if r.next_festival_date else None,
                "days_until": r.days_until,
                "reason": r.reason,
            }
            for r in rows
        ],
    }


@router.get("/run-summary", summary="当日计算漏斗：到期 / 过滤 / 实际计算 / 跳过原因")
async def calculation_run_summary(
    calc_date: Optional[str] = Query(None, description="查询日期 YYYY-MM-DD，缺省今天"),
    session: AsyncSession = Depends(get_session),
):
    """回答"今天为什么只算了 N 个"：把到期数、生命周期过滤配置、实际计算数、跳过原因并列。"""
    try:
        d = date.fromisoformat(calc_date.strip()) if calc_date else date.today()
    except ValueError:
        raise HTTPException(status_code=400, detail="calc_date 格式错误，应为 YYYY-MM-DD")

    due = await get_due_calculation_stats(session)
    allowed_lifecycles = sorted(await _load_report_lifecycles(session))

    computed = (await session.execute(
        select(func.count()).select_from(CalculationResult).where(CalculationResult.calc_date == d)
    )).scalar() or 0

    skip_rows = (await session.execute(
        select(CalculationSkipLog.gate, func.count())
        .where(CalculationSkipLog.calc_date == d)
        .group_by(CalculationSkipLog.gate)
    )).all()

    return {
        "date": d.isoformat(),
        "enabled_products": due.get("total"),
        "due": due.get("due"),
        "due_by_level": due.get("by_level"),
        "allowed_lifecycles": allowed_lifecycles or None,
        "computed": computed,
        "skipped_by_gate": {g: c for g, c in skip_rows},
        "notes": [
            "到期中若无等级/无生命周期，会在「基础数据校验」被跳过且不写任何记录（G-1）",
            "节日日期超过 180 天的产品会被「节日门禁」静默跳过并写入 skip-logs（G-2）",
            "allowed_lifecycles 非空时，只有这些生命周期的到期产品会进入计算",
            "computed 为当日实际写入 calculation_results 的条数",
        ],
    }
