"""节日日历 API：列表 / 增删改查 / 模板下载 / 表格导入 / 按节日时间点重算生命周期"""

import io
import logging
import re
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models.festival_calendar import FestivalCalendar
from app.models.product import Product
from app.schemas.reference import FestivalCalendarCreate, FestivalCalendarResponse, FestivalCalendarUpdate
from app.services.tag_festival import upsert_tag_map
from app.services.festival_lifecycle import synchronize_festival_periods
from app.services.festival_calendar_years import sync_festival_year_window

logger = logging.getLogger(__name__)
router = APIRouter()

TEMPLATE_HEADERS = [
    "节日/主题", "亚马逊预计上架开售时间", "节日/主题时间", "预计节日/主题结束时间",
    "启动期", "增长期", "热卖期", "成熟期", "下降期", "备注", "series_key",
]


def _to_dt(value):
    """转 datetime：支持 datetime/date/数字序列号/常见字符串"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        try:
            return datetime(1899, 12, 30) + timedelta(days=int(value))
        except Exception:
            return None
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        if s.isdigit():
            try:
                return datetime(1899, 12, 30) + timedelta(days=int(s))
            except Exception:
                return None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y年%m月%d日"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
    return None


def parse_hot_period(period_str) -> tuple:
    """解析热卖期字符串（如 '11月-12月'、'6月'、'10-1月'）→ (start_month, end_month) 或 (None, None)"""
    if not period_str:
        return None, None
    s = str(period_str).strip().replace(" ", "")
    if not s or s in ("-", "None"):
        return None, None
    m = re.match(r"(\d{1,2})\s*[-—–]\s*(\d{1,2})月", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.match(r"(\d{1,2})月", s)
    if m:
        return int(m.group(1)), int(m.group(1))
    return None, None


def _parse_import_rows(rows: list) -> list:
    """解析导入行 → FestivalCalendar 记录字段列表"""
    records = []
    for row in rows:
        if not row or not row[0] or not str(row[0]).strip():
            continue
        festival = str(row[0]).strip()
        hot_start, hot_end = parse_hot_period(row[6] if len(row) > 6 else None)
        records.append({
            "festival": festival,
            "listing_start": _to_dt(row[1] if len(row) > 1 else None),
            "festival_date": _to_dt(row[2] if len(row) > 2 else None),
            "festival_end": _to_dt(row[3] if len(row) > 3 else None),
            "launch_stage": str(row[4]).strip() if len(row) > 4 and row[4] else None,
            "growth_stage": str(row[5]).strip() if len(row) > 5 and row[5] else None,
            "hot_period": str(row[6]).strip() if len(row) > 6 and row[6] else None,
            "hot_start_month": hot_start,
            "hot_end_month": hot_end,
            "mature_stage": str(row[7]).strip() if len(row) > 7 and row[7] else None,
            "decline_stage": str(row[8]).strip() if len(row) > 8 and row[8] else None,
            "notes": str(row[9]).strip() if len(row) > 9 and row[9] else None,
        })
    return records


def _normalize_header(value) -> str:
    return str(value or "").replace("\ufeff", "").strip()


def _read_series_key_workbook(content: bytes) -> list[tuple]:
    """读取当前年度导入表，强制要求 series_key 列并统一为 11 列。"""
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content), data_only=True)
    sheet = workbook.active
    raw_headers = [
        _normalize_header(cell.value)
        for cell in next(sheet.iter_rows(min_row=1, max_row=1))
    ]
    if "series_key" not in raw_headers:
        raise HTTPException(
            status_code=400,
            detail="不兼容旧 Excel：当前年度导入必须包含 series_key 列，请先重新导出或下载新模板",
        )
    required_headers = TEMPLATE_HEADERS[:-1]
    missing = [header for header in required_headers if header not in raw_headers]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"导入表缺少列：{', '.join(missing)}",
        )
    index = {header: raw_headers.index(header) for header in TEMPLATE_HEADERS}
    normalized_rows = []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        values = list(row or ())
        festival = values[index["节日/主题"]] if index["节日/主题"] < len(values) else None
        if not festival or not str(festival).strip():
            continue
        normalized_rows.append(
            tuple(
                values[col] if col < len(values) else None
                for col in (
                    index[header]
                    for header in TEMPLATE_HEADERS
                )
            )
        )
    return normalized_rows


@router.get("", response_model=List[FestivalCalendarResponse])
async def list_festival_calendar(
    skip: int = Query(0, ge=0),
    limit: int = Query(500, ge=1, le=2000),
    year: int | None = Query(None, ge=2000, le=2200),
    session: AsyncSession = Depends(get_session),
):
    """获取指定周期年份的节日日历；未传年份时只返回今年。"""
    target_year = int(year or date.today().year)
    await sync_festival_year_window(session, target_year, commit=True)
    result = await session.execute(
        select(FestivalCalendar)
        .where(FestivalCalendar.festival_year == target_year)
        .order_by(FestivalCalendar.festival, FestivalCalendar.id)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/years")
async def list_festival_calendar_years(
    center_year: int | None = Query(None, ge=2000, le=2200),
    session: AsyncSession = Depends(get_session),
):
    """返回去年、今年、下年三个独立年度表。"""
    center = int(center_year or date.today().year)
    await sync_festival_year_window(session, center, commit=True)
    records = (await session.execute(
        select(FestivalCalendar)
        .where(FestivalCalendar.festival_year.in_([center - 1, center, center + 1]))
        .order_by(FestivalCalendar.festival_year, FestivalCalendar.festival, FestivalCalendar.id)
    )).scalars().all()
    labels = {center - 1: "去年", center: "今年", center + 1: "下年"}
    years = []
    for target_year in (center - 1, center, center + 1):
        years.append(
            {
                "year": target_year,
                "label": labels[target_year],
                "rows": [row for row in records if row.festival_year == target_year],
            }
        )
    return {"center_year": center, "years": years}


@router.post("", response_model=FestivalCalendarResponse)
async def create_festival_record(
    payload: FestivalCalendarCreate,
    session: AsyncSession = Depends(get_session),
):
    """新增指定年份记录，并自动补齐相邻两个年度。"""
    data = payload.model_dump()
    target_year = int(data.pop("festival_year", None) or date.today().year)
    rec = FestivalCalendar(
        **data,
        festival_year=target_year,
        series_key=uuid.uuid4().hex,
        is_manual=True,
    )
    synchronize_festival_periods(rec)
    session.add(rec)
    await upsert_tag_map(session, rec.festival, rec.festival)
    await session.flush()
    await sync_festival_year_window(session, date.today().year, update_auto=False)
    await session.commit()
    await session.refresh(rec)
    return rec


@router.put("/{record_id}", response_model=FestivalCalendarResponse)
async def update_festival_record(
    record_id: int,
    payload: FestivalCalendarUpdate,
    session: AsyncSession = Depends(get_session),
):
    """更新一条节日时间点记录（节日名变更时自动写入同名标签映射）"""
    rec = (await session.execute(
        select(FestivalCalendar).where(FestivalCalendar.id == record_id)
    )).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail=f"节日记录 {record_id} 不存在")
    payload_data = payload.model_dump(exclude_unset=True)
    for k, v in payload_data.items():
        setattr(rec, k, v)
    rec.is_manual = True
    synchronize_festival_periods(rec)
    if "festival" in payload_data:
        await upsert_tag_map(session, rec.festival, rec.festival)
    await session.flush()
    await sync_festival_year_window(
        session,
        date.today().year,
        update_auto=True,
    )
    await session.commit()
    await session.refresh(rec)
    return rec


@router.delete("/{record_id}")
async def delete_festival_record(record_id: int, session: AsyncSession = Depends(get_session)):
    """删除同一节日系列的三个年度记录，避免自动同步再次补回。"""
    rec = (await session.execute(
        select(FestivalCalendar).where(FestivalCalendar.id == record_id)
    )).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail=f"节日记录 {record_id} 不存在")
    deleted = await session.execute(
        delete(FestivalCalendar).where(FestivalCalendar.series_key == rec.series_key)
    )
    await session.commit()
    return {"deleted": record_id, "deleted_rows": int(deleted.rowcount or 0)}


@router.get("/template")
async def download_template():
    """下载节日时间点导入模板（xlsx）"""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "节日生命周期时间点"
    ws.append(TEMPLATE_HEADERS)
    ws.append(["万圣节", "2026-07-25", "2026-10-31", "2026-10-31", "7月", "8月-9月上旬", "9月中旬-10月上旬", "10月中旬", "10月下旬", "示例行", ""])
    for col, w in zip("ABCDEFGHIJK", [14, 20, 16, 20, 12, 16, 18, 12, 12, 30, 36]):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="festival_lifecycle_template.xlsx"'},
    )


@router.get("/export")
async def export_festival_year(
    year: int | None = Query(None, ge=2000, le=2200),
    session: AsyncSession = Depends(get_session),
):
    """按当前表原始字段导出指定周期年份，不改变日期或文本。"""
    from openpyxl import Workbook

    target_year = int(year or date.today().year)
    records = (await session.execute(
        select(FestivalCalendar)
        .where(FestivalCalendar.festival_year == target_year)
        .order_by(FestivalCalendar.festival, FestivalCalendar.id)
    )).scalars().all()
    wb = Workbook()
    ws = wb.active
    ws.title = f"{target_year}节日生命周期"
    ws.append(TEMPLATE_HEADERS)
    for rec in records:
        ws.append(
            [
                rec.festival,
                rec.listing_start.strftime("%Y-%m-%d") if rec.listing_start else None,
                rec.festival_date.strftime("%Y-%m-%d") if rec.festival_date else None,
                rec.festival_end.strftime("%Y-%m-%d") if rec.festival_end else None,
                rec.launch_stage,
                rec.growth_stage,
                rec.hot_period,
                rec.mature_stage,
                rec.decline_stage,
                rec.notes,
                rec.series_key,
            ]
        )
    for col, width in zip("ABCDEFGHIJK", [20, 20, 18, 20, 14, 18, 18, 14, 14, 32, 36]):
        ws.column_dimensions[col].width = width
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f'attachment; filename="festival_lifecycle_{target_year}.xlsx"'
            )
        },
    )


@router.post("/import")
async def import_festival_file(
    file: UploadFile,
    year: int | None = Query(None, ge=2000, le=2200),
    confirm_series_rename: bool = Query(False),
    confirm_empty_series_key: bool = Query(False),
    session: AsyncSession = Depends(get_session),
):
    """按 series_key 导入；键相同但节日名不同时需二次确认。"""
    try:
        content = await file.read()
        rows = _read_series_key_workbook(content)
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=f"xlsx 解析失败: {e}") from e

    from app.services.festival_import import (
        EmptySeriesKeyConfirmationRequired,
        FestivalSeriesNameConflict,
        import_festival_rows,
    )

    target_year = int(year or date.today().year)
    try:
        result = await import_festival_rows(
            session,
            rows,
            use_ai=True,
            festival_year=target_year,
            is_manual=True,
            confirm_series_rename=confirm_series_rename,
            confirm_empty_series_key=confirm_empty_series_key,
        )
    except EmptySeriesKeyConfirmationRequired as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FestivalSeriesNameConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result["imported"] == 0:
        raise HTTPException(status_code=400, detail="未解析到有效数据行（需含 节日/主题 列）")
    # 导入的节日自动写入同名标签映射（已存在不覆盖）
    for name in result["festivals"]:
        await upsert_tag_map(session, name, name)
    await sync_festival_year_window(
        session,
        date.today().year,
        update_auto=target_year == date.today().year,
    )
    await session.commit()
    return result


@router.post("/import/validate")
async def validate_festival_import(
    file: UploadFile,
    year: int | None = Query(None, ge=2000, le=2200),
    session: AsyncSession = Depends(get_session),
):
    """上传后只检验，不修改数据库。"""
    from app.services.festival_import import validate_import_rows

    try:
        content = await file.read()
        rows = _read_series_key_workbook(content)
    except Exception as e:
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=f"xlsx 解析失败: {e}") from e
    target_year = int(year or date.today().year)
    return await validate_import_rows(session, rows, target_year)


@router.post("/apply-lifecycle")
async def apply_festival_lifecycle(
    grades: str = Query("S,A", description="要重算的产品等级，逗号分隔"),
    session: AsyncSession = Depends(get_session),
):
    """按「节日时间点表+当前时间」重算指定等级产品的生命周期，写回 products.life_cycle；
    无节日/无匹配阶段区间的产品跳过（保持原值）"""
    from app.services.festival_lifecycle import lifecycle_by_festival, resolve_festival

    grade_list = [g.strip().upper() for g in grades.split(",") if g.strip()]
    products = (await session.execute(
        select(Product).where(Product.status == True, Product.product_level.in_(grade_list))  # noqa: E712
    )).scalars().all()
    dist: Counter = Counter()
    updated = skipped = 0
    fallback = []
    for p in products:
        fc = await lifecycle_by_festival(p, session)
        if fc:
            dist[fc] += 1
            if p.life_cycle != fc:
                p.life_cycle = fc
                updated += 1
            resolved = await resolve_festival(p, session)
            if resolved and not (p.festival or "").strip():
                p.festival = resolved
        else:
            skipped += 1
            fallback.append(p.asin)
    await session.commit()
    return {
        "total": len(products),
        "matched": len(products) - skipped,
        "updated": updated,
        "fallback": skipped,
        "fallback_asins": fallback,
        "by_lifecycle": dict(dist),
    }


@router.get("/lifecycle-distribution")
async def lifecycle_distribution(
    grades: str = Query("S,A", description="产品等级，逗号分隔"),
    session: AsyncSession = Depends(get_session),
):
    """按节日时间点表实时计算指定等级产品的生命周期分布（不落库）"""
    from app.services.festival_lifecycle import lifecycle_by_festival

    grade_list = [g.strip().upper() for g in grades.split(",") if g.strip()]
    products = (await session.execute(
        select(Product).where(Product.status == True, Product.product_level.in_(grade_list))  # noqa: E712
    )).scalars().all()
    dist: Counter = Counter()
    fallback = 0
    for p in products:
        fc = await lifecycle_by_festival(p, session)
        if fc:
            dist[fc] += 1
        else:
            fallback += 1
    return {
        "total": len(products),
        "by_lifecycle": dict(dist),
        "fallback": fallback,
    }
