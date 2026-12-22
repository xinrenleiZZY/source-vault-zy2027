"""节日日历年份自更新

三年度视图建立后，滚动只推进周期中心和缺失的下一年记录；
已有的人工编辑记录永不覆盖，自动记录的相邻年份才可同步。

- 定时触发：scheduler 每年 12-31 23:59 执行 roll_festival_years(+1)
- 启动兜底：应用启动时 ensure_festival_year_current 比对基准年份，补齐漏跑
基准年份记录在配置参数 festival_year_base（= 当前数据所对齐的年份）。
"""

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.festival_calendar import FestivalCalendar
from app.services.festival_lifecycle import (
    parse_festival_periods,
    shift_festival_periods,
)
from app.services.festival_calendar_years import sync_festival_year_window

logger = logging.getLogger(__name__)

FESTIVAL_DATE_FIELDS = ("listing_start", "festival_date", "festival_end")
BASE_YEAR_PARAM = "festival_year_base"


def _shift_years(dt, years: int):
    """日期整体平移 years 年（2-29 落非闰年时取 2-28）"""
    if dt is None or not years:
        return dt
    try:
        return dt.replace(year=dt.year + years)
    except ValueError:
        return dt.replace(year=dt.year + years, day=28)


async def roll_festival_years(session: AsyncSession, years: int = 1) -> dict:
    """推进节日周期中心年份，并保留手工编辑的年度记录。"""
    rows = (await session.execute(select(FestivalCalendar))).scalars().all()
    versioned = rows and all(getattr(row, "festival_year", None) is not None for row in rows)
    if versioned:
        from app.services.config_service import get_param, set_param

        base = int(await get_param(session, BASE_YEAR_PARAM) or date.today().year)
        target_year = base + int(years)
        window = await sync_festival_year_window(
            session,
            target_year,
            update_auto=False,
        )
        await set_param(session, BASE_YEAR_PARAM, target_year)
        await session.commit()
        result = {
            "rows": len(rows),
            "fields": 0,
            "period_rows": 0,
            "period_errors": [],
            "years": int(years),
            "base_year": target_year,
            **window,
        }
        logger.info("节日日历三年度视图滚动完成：%s", result)
        return result

    # 兼容无年度字段的历史脚本/旧数据：保留原原地平移行为。
    fields = 0
    period_rows = 0
    period_errors: list[str] = []
    for row in rows:
        for name in FESTIVAL_DATE_FIELDS:
            value = getattr(row, name)
            if value is None:
                continue
            setattr(row, name, _shift_years(value, years))
            fields += 1
        raw_periods = row.festival_periods
        if raw_periods and str(raw_periods).strip() not in ("[]", "null"):
            parsed = parse_festival_periods(raw_periods)
            if not parsed:
                period_errors.append(f"{row.festival}(id={row.id}): 时间段 JSON 无效")
                continue
            shifted, count = shift_festival_periods(raw_periods, years)
            if count:
                row.festival_periods = shifted
                period_rows += 1
    await session.commit()
    if period_errors:
        logger.warning("节日日历年份滚动存在无效时间段：%s", "；".join(period_errors))
    logger.info(
        "节日日历年份滚动完成：%s 行 / %s 个日期字段 / %s 条时间段 / +%s 年",
        len(rows),
        fields,
        period_rows,
        years,
    )
    return {
        "rows": len(rows),
        "fields": fields,
        "period_rows": period_rows,
        "period_errors": period_errors,
        "years": years,
    }


async def ensure_festival_year_current(session: AsyncSession) -> dict:
    """启动兜底：基准年份落后于当前年份时补齐滚动（定时任务漏跑场景）"""
    from app.services.config_service import get_param, set_param

    today_year = date.today().year
    base = int(await get_param(session, BASE_YEAR_PARAM) or 0)
    if base <= 0:
        await set_param(session, BASE_YEAR_PARAM, today_year)
        window = await sync_festival_year_window(
            session,
            today_year,
            update_auto=False,
            commit=True,
        )
        logger.info("节日日历年份基准初始化：%s", today_year)
        return {"base": today_year, "rolled": 0, **window}
    if base >= today_year:
        window = await sync_festival_year_window(
            session,
            today_year,
            update_auto=False,
            commit=True,
        )
        return {"base": base, "rolled": 0, **window}
    diff = today_year - base
    stats = await roll_festival_years(session, diff)
    await set_param(session, BASE_YEAR_PARAM, today_year)
    logger.info("节日日历年份补滚动：基准 %s → %s（+%s 年）", base, today_year, diff)
    return {"base": today_year, "rolled": diff, **stats}
