"""产品多节日候选同步与当前节日周期解析。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.festival_calendar import FestivalCalendar
from app.models.product import Product, ProductFestivalCandidate
from app.services.festival_lifecycle import (
    FESTIVAL_ALIASES,
    lifecycle_date_range_for_record,
    lifecycle_stage_for_record,
    record_has_lifecycle_stage,
    shift_date_years,
)
from app.services.sales_fallback import sum_daily_sales_dual
from app.services.tag_festival import ProductClassificationResult

VALID_PRODUCT_TYPES = {
    "节日产品",
    "长期产品",
    "单节日+长期产品",
    "多节日+长期产品",
    "多节日分类异常",
    "未分类",
}
LONG_ANALYSIS_TYPES = {"长期产品", "单节日+长期产品", "多节日+长期产品"}


class ProductCycleError(Exception):
    """节日周期解析基类。"""

    code = "PRODUCT_CYCLE_ERROR"


class MultiFestivalWithoutLongProductError(ProductCycleError):
    code = "MULTI_FESTIVAL_WITHOUT_LONG"


class MultiFestivalPeriodOverlapError(ProductCycleError):
    code = "MULTI_FESTIVAL_PERIOD_OVERLAP"


class FestivalCalendarResolutionError(ProductCycleError):
    code = "FESTIVAL_CALENDAR_RESOLUTION_ERROR"


@dataclass
class ProductCycleContext:
    analysis_mode: str
    active_festival: str | None
    life_cycle: str | None
    cycle_status: str
    candidates: list[str] = field(default_factory=list)
    error: str | None = None

    def raise_if_invalid(self) -> None:
        if self.cycle_status == "overlap":
            raise MultiFestivalPeriodOverlapError(self.error or "多个节日周期重叠")
        if self.cycle_status == "calendar_error":
            raise FestivalCalendarResolutionError(self.error or "节日日历数据异常")
        if self.analysis_mode == "invalid":
            raise ProductCycleError(self.error or "产品节日周期无法解析")


def normalize_festival_name(name: str, calendar_names: set[str]) -> str:
    """把标签映射的节日值规范到 festival_calendar 名称。"""
    value = (name or "").strip()
    if not value or value in calendar_names:
        return value
    alias = FESTIVAL_ALIASES.get(value)
    if alias and alias in calendar_names:
        return alias
    for candidate in calendar_names:
        if value in candidate or candidate in value:
            return candidate
    return value


def _nearest_calendar_record(records: list[FestivalCalendar], today: date) -> FestivalCalendar:
    def distance(record: FestivalCalendar) -> int:
        anchor = (
            getattr(record, "festival_date", None)
            or getattr(record, "festival_end", None)
            or getattr(record, "listing_start", None)
        )
        if anchor is None:
            return 10**9
        value = anchor.date() if hasattr(anchor, "date") else anchor
        return abs((value - today).days)

    return min(records, key=distance)


async def _previous_cycle_sales(
    session: AsyncSession,
    asin: str,
    record: FestivalCalendar,
    today: date,
) -> int:
    full_range = lifecycle_date_range_for_record(record)
    if full_range is None:
        return 0
    start = shift_date_years(full_range[0], -1)
    end = shift_date_years(full_range[1], -1)
    if end < start:
        end = shift_date_years(end, 1)
    return int(await sum_daily_sales_dual(asin, start, end, session) or 0)


async def replace_product_festival_candidates(
    session: AsyncSession,
    product: Product,
    classification: ProductClassificationResult,
    calendar_names: set[str],
    *,
    write: bool = True,
) -> list[str]:
    """事务内重建一个产品的候选节日关系。"""
    normalized: dict[str, list[str]] = {}
    priorities: dict[str, int] = {}
    for priority, raw_name in enumerate(classification.festivals):
        name = normalize_festival_name(raw_name, calendar_names)
        normalized.setdefault(name, [])
        for tag in classification.source_tags.get(raw_name, []):
            if tag not in normalized[name]:
                normalized[name].append(tag)
        priorities[name] = min(priority, priorities.get(name, priority))

    product.product_type = classification.product_type
    product.classification_error = classification.error
    if not write:
        return list(normalized)

    await session.execute(
        delete(ProductFestivalCandidate).where(ProductFestivalCandidate.asin == product.asin)
    )
    for name, tags in normalized.items():
        session.add(
            ProductFestivalCandidate(
                asin=product.asin,
                festival=name,
                source_tags=tags,
                priority=priorities[name],
            )
        )
    return list(normalized)


def _apply_context(
    product: Product,
    context: ProductCycleContext,
    *,
    persist: bool,
) -> ProductCycleContext:
    if not persist:
        return context
    product.analysis_mode = context.analysis_mode
    product.active_festival = context.active_festival
    product.festival = context.active_festival
    product.cycle_resolution_status = context.cycle_status
    product.cycle_resolved_at = datetime.now()
    product.cycle_resolution_error = context.error
    if context.life_cycle:
        product.life_cycle = context.life_cycle
    return context


async def resolve_product_cycle_context(
    session: AsyncSession,
    product: Product,
    today: date | None = None,
    *,
    persist: bool = True,
) -> ProductCycleContext:
    """根据候选节日和完整生命周期解析本次分析模式。"""
    today = today or date.today()
    rows = (await session.execute(
        select(ProductFestivalCandidate)
        .where(ProductFestivalCandidate.asin == product.asin)
        .order_by(ProductFestivalCandidate.priority, ProductFestivalCandidate.id)
    )).scalars().all()
    candidates = [row.festival for row in rows]
    legacy_first_festival = product.product_type == "多节日分类异常"
    if not candidates and product.festival:
        candidates = [product.festival]

    if not candidates:
        if product.product_type == "长期产品":
            return _apply_context(
                product,
                ProductCycleContext(
                    analysis_mode="long_term",
                    active_festival=None,
                    life_cycle="热卖期",
                    cycle_status="no_active_festival",
                ),
                persist=persist,
            )
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="invalid",
                active_festival=None,
                life_cycle=product.life_cycle,
                cycle_status="no_active_festival",
                error="产品没有候选节日，不能进入节日或无长期兜底分析",
            ),
            persist=persist,
        )

    calendar_rows = (await session.execute(
        select(FestivalCalendar).where(
            FestivalCalendar.festival.in_(candidates),
            FestivalCalendar.festival_year == today.year,
        )
    )).scalars().all()
    by_name: dict[str, list[FestivalCalendar]] = {}
    for row in calendar_rows:
        by_name.setdefault(row.festival, []).append(row)

    errors: list[str] = []
    for candidate in candidates:
        records = by_name.get(candidate, [])
        if not records:
            errors.append(f"{candidate} 在今年 festival_calendar 中不存在")
            continue
        if not any(record_has_lifecycle_stage(record) for record in records):
            errors.append(f"{candidate} 的启动期/增长期/热卖期/成熟期/下降期均无法解析")

    if errors:
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="invalid",
                active_festival=None,
                life_cycle=product.life_cycle,
                cycle_status="calendar_error",
                candidates=candidates,
                error="；".join(errors),
            ),
            persist=persist,
        )

    if legacy_first_festival and len(candidates) > 1:
        sales_scores: dict[str, int] = {}
        for candidate in candidates:
            record = _nearest_calendar_record(by_name[candidate], today)
            sales_scores[candidate] = await _previous_cycle_sales(
                session,
                product.asin,
                record,
                today,
            )
        selected = max(candidates, key=lambda name: sales_scores[name])
        detail = "，".join(
            f"{name}={sales_scores[name]}" for name in candidates
        )
        base_error = product.classification_error or "多节日但没有长期产品标签"
        base_error = base_error.split("；按上一周期销量选择", 1)[0]
        product.classification_error = (
            f"{base_error}"
            f"；按上一周期销量选择「{selected}」（{detail}）"
        )
        candidates = [selected]

    active: list[tuple[str, str]] = []
    for candidate in candidates:
        matched = []
        for record in by_name[candidate]:
            stage = lifecycle_stage_for_record(record, today)
            if stage:
                matched.append(stage)
        if len(matched) > 1:
            errors.append(f"{candidate} 在同一年度有多条周期同时命中")
        elif matched:
            active.append((candidate, matched[0]))

    if errors:
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="invalid",
                active_festival=None,
                life_cycle=product.life_cycle,
                cycle_status="calendar_error",
                candidates=candidates,
                error="；".join(errors),
            ),
            persist=persist,
        )
    if len(active) > 1:
        names = "、".join(name for name, _stage in active)
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="invalid",
                active_festival=None,
                life_cycle=product.life_cycle,
                cycle_status="overlap",
                candidates=candidates,
                error=f"当前日期同时命中多个节日周期：{names}",
            ),
            persist=persist,
        )
    if len(active) == 1:
        name, stage = active[0]
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="festival",
                active_festival=name,
                life_cycle=stage,
                cycle_status="normal",
                candidates=candidates,
            ),
            persist=persist,
        )
    if product.product_type in LONG_ANALYSIS_TYPES:
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="long_term",
                active_festival=None,
                life_cycle="热卖期",
                cycle_status="outside_all_festivals",
                candidates=candidates,
            ),
            persist=persist,
        )
    if product.product_type == "节日产品" or legacy_first_festival:
        return _apply_context(
            product,
            ProductCycleContext(
                analysis_mode="festival",
                active_festival=candidates[0],
                life_cycle="下降期",
                cycle_status="outside_all_festivals",
                candidates=candidates,
            ),
            persist=persist,
        )
    return _apply_context(
        product,
        ProductCycleContext(
            analysis_mode="invalid",
            active_festival=None,
            life_cycle=product.life_cycle,
            cycle_status="outside_all_festivals",
            candidates=candidates,
            error="产品分类不支持当前节日周期",
        ),
        persist=persist,
    )


def is_long_term_analysis(product: Product) -> bool:
    return product.analysis_mode == "long_term" or product.product_type == "长期产品"
