"""
销售时间轴管理模块

功能：
1. get_festival_info - 获取节日日期、热卖期等完整信息
2. get_sales_phase - 判断产品当前所处的销售阶段（备货期/增长期/峰值/下降/禁止采购）
3. check_purchase_window - 判断当前是否还能赶上旺季采购
4. get_recommended_transport - 根据时间紧迫度推荐运输方式
"""

import logging
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.festival_calendar import FestivalCalendar
from app.models.product import Product
from app.models.category_leadtime import CategoryLeadtime
from app.config import settings
from app.services.semantic_classify import buffer_days, get_semantic_classification

logger = logging.getLogger(__name__)

# 销售阶段
PHASE_PREP = "备货期"
PHASE_GROWTH = "增长期"
PHASE_PEAK = "峰值"
PHASE_DECLINE = "下降"
PHASE_BANNED = "禁止采购"
PHASE_NORMAL = "正常销售"  # 非节日产品
PHASE_UNKNOWN = "未知"

# 季节类（整季销售、没有单一节日峰值）：名称以「类」结尾，如 冬季类/夏季类/春季类/秋季类。
# 备注：若将来 festival_calendar 增加显式字段（如 festival_kind='季节类'），在此优先读取该字段。
SEASON_FESTIVAL_SUFFIX = "类"


def is_season_festival(festival: str | None, festival_info: dict | None = None,
                       record=None) -> bool:
    """是否为「季节类」节日（整季销售）

    判定顺序：① festival_calendar 显式标记字段（festival_kind/kind == "季节类"）；
             ② 节日名称以「类」结尾（冬季类/夏季类/春季类/秋季类）。
    季节类与普通节日的差异：没有单一节日峰值，整季都可销售 →
      · 采购门禁不做「已进入销售时间段即不可采购」的短路，改用「季末 − 缓冲」的最晚采购日判断；
      · 阶段判定按热卖月份/季末距离给 备货期/增长期/峰值，而不是一律「峰值」。
    """
    kind = None
    if record is not None:
        kind = getattr(record, "festival_kind", None) or getattr(record, "kind", None)
    if not kind and festival_info:
        kind = festival_info.get("festival_kind") or festival_info.get("kind")
    if kind and str(kind).strip() == "季节类":
        return True
    name = (festival or (festival_info or {}).get("festival") or "").strip()
    return bool(name) and name.endswith(SEASON_FESTIVAL_SUFFIX)


def effective_transport_days(today: date | None = None) -> dict[str, int]:
    """当前物流淡旺季下三种运输方式的唯一时效口径。"""
    today = today or date.today()
    is_peak = 8 <= today.month <= 12
    return {
        "sea": settings.SEA_PEAK_DAYS if is_peak else settings.SEA_SLOW_DAYS,
        "air": settings.AIR_PEAK_DAYS if is_peak else settings.AIR_SLOW_DAYS,
        "express": settings.EXPRESS_PEAK_DAYS if is_peak else settings.EXPRESS_SLOW_DAYS,
    }


def transport_basis_text(semantic: str | None, today: date | None = None) -> str:
    """门禁运输时效口径说明（写入分析过程，避免运营误判）

    运输时效统一按当前月份（8-12 月旺季，其余淡季），
    与补货周期、评分和批次规划使用同一套时效。
    品类只影响销售截止前的缓冲天数（装饰品 14 天 / 非装饰品 3 天）。
    """
    today = today or date.today()
    is_dec = (semantic or "").strip() == "装饰品"
    days = effective_transport_days(today)
    buffer = buffer_days(semantic)
    purchase_buffer = int(getattr(settings, "PURCHASE_BUFFER_DAYS", 3) or 0)
    season = "旺季" if 8 <= today.month <= 12 else "淡季"
    return (f"统一运输时效口径（当前{season}）：{'装饰品' if is_dec else '非装饰品'}"
            f" → 缓冲{buffer}天、海运{days['sea']}天；空派{days['air']}天、"
            f"快递{days['express']}天；采购缓冲{purchase_buffer}天")


def timeline_judge_source(product, window: dict | None = None,
                          phase_info: dict | None = None) -> str:
    """本次「销售时间轴判断」的结论来源口径（写入分析过程）"""
    reason = str((window or {}).get("reason") or "")
    festival = (getattr(product, "festival", None) or "").strip()
    if (
        getattr(product, "analysis_mode", None) == "long_term"
        or (getattr(product, "product_type", "") or "").strip() == "长期产品"
    ):
        return "长期产品：全年销售不过季，无时间限制"
    if not festival:
        return "非节日产品：无时间限制"
    if "未配置季末时间" in reason:
        return "季节类：未配置季末时间，按无时间限制处理"
    if "本季已于" in reason:
        return "季节类：季末已过 → 过季不可采购"
    if "销售时间段已开始或已结束" in reason:
        return "普通节日：销售时间段判定（已进入 / 已过全部时段 → 不可采购）"
    if is_season_festival(festival):
        return "季节类：需求基准日=季末 − 缓冲 → 最晚采购日公式"
    if "最晚采购日" in reason or "仅快递" in reason or "任何运输方式" in reason:
        return "普通节日：需求基准日=节日日期 − 缓冲 → 最晚采购日公式"
    return "其他：按节日日期/销售时间段信息判定"


async def get_festival_info(festival: str, session: AsyncSession) -> Optional[dict]:
    """获取节日完整信息

    Args:
        festival: 节日名称
        session: 数据库会话

    Returns:
        dict: {
            "festival": str,
            "listing_start": date,       # 上架开卖时间
            "festival_date": date,        # 节日日期
            "festival_end": date,         # 结束时间
            "hot_start_month": int,       # 热卖开始月份
            "hot_end_month": int,         # 热卖结束月份
            "hot_period": str,            # 热卖期描述
        } 或 None
    """
    # 名称可能不匹配（产品"基督教主题" vs 表"Christian基督教主题"），先做名称匹配
    from app.services.festival_lifecycle import match_festival_name

    name = await match_festival_name(festival, session)
    if not name:
        logger.warning(f"未找到节日信息: {festival}")
        return None
    stmt = select(FestivalCalendar).where(
        FestivalCalendar.festival == name,
        FestivalCalendar.festival_year == date.today().year,
    )
    result = await session.execute(stmt)
    records = result.scalars().all()

    if not records:
        logger.warning(f"未找到节日信息: {festival}")
        return None

    from app.services.festival_lifecycle import (
        pick_nearest_festival_record,
        resolve_festival_cycle,
    )

    record = pick_nearest_festival_record(list(records), date.today())
    cycle = resolve_festival_cycle(record, date.today())
    if cycle.periods_adjusted:
        logger.warning(
            "节日时间段年份已自动对齐: festival=%s anchor=%s periods=%s",
            record.festival,
            cycle.anchor_date,
            len(cycle.periods),
        )
    if cycle.issues:
        logger.warning("节日周期配置异常: festival=%s issues=%s", record.festival, cycle.issues)

    return {
        "festival": record.festival,
        "festival_kind": getattr(record, "festival_kind", None),
        "listing_start": cycle.record.listing_start.date() if cycle.record.listing_start else None,
        "festival_date": cycle.anchor_date,
        "festival_end": (
            cycle.record.festival_end.date()
            if cycle.record.festival_end
            else cycle.anchor_date
        ),
        "hot_start_month": record.hot_start_month,
        "hot_end_month": record.hot_end_month,
        "hot_period": record.hot_period,
        "festival_periods": [
            {"start": period.start, "end": period.end, "label": period.label}
            for period in cycle.periods
        ],
        "cycle_anchor": cycle.anchor_date,
        "period_years_adjusted": cycle.periods_adjusted,
        "cycle_issues": list(cycle.issues),
    }


def _parse_periods(raw: str | None) -> list:
    """解析 festival_periods JSON → [{start: date, end: date, label: str}]"""
    from app.services.festival_lifecycle import parse_festival_periods

    return [
        {"start": period.start, "end": period.end, "label": period.label}
        for period in parse_festival_periods(raw)
    ]


def _target_festival_date(festival_info: dict, today: date):
    """返回 (目标节日日期, 是否正处于时间段内)

    有多个时间段时取最近的未开始时间段起点；全部已结束时取最后一段结束日；
    无时间段则回退 festival_date。
    """
    periods = festival_info.get("festival_periods") or []
    if not periods:
        return festival_info.get("festival_date"), False
    in_period = any(p["start"] <= today <= p["end"] for p in periods)
    upcoming = [p["start"] for p in periods if p["start"] >= today]
    if upcoming:
        return min(upcoming), in_period
    return max(p["end"] for p in periods), in_period


async def get_sales_phase(product: Product, session: AsyncSession) -> dict:
    """判断产品当前所处的销售阶段

    针对节日产品判断所处的销售周期阶段，非节日产品返回"正常销售"。

    Args:
        product: 产品对象
        session: 数据库会话

    Returns:
        dict: {
            "phase": str,               # 销售阶段
            "festival_info": dict,       # 节日信息
            "days_to_festival": int,     # 距离节日天数
            "is_in_season": bool,        # 是否在销售季节内
            "reason": str,               # 判断理由
        }

    长期产品（product_type=长期产品）全年销售不过季 → 直接"正常销售"。
    """
    if (
        getattr(product, "analysis_mode", None) == "long_term"
        or (getattr(product, "product_type", "") or "") == "长期产品"
    ):
        return {
            "phase": PHASE_NORMAL,
            "festival_info": None,
            "days_to_festival": None,
            "is_in_season": True,
            "reason": "长期产品，全年销售不过季",
        }
    if not product.festival:
        return {
            "phase": PHASE_NORMAL,
            "festival_info": None,
            "days_to_festival": None,
            "is_in_season": True,
            "reason": "非节日产品，正常销售",
        }

    festival_info = await get_festival_info(product.festival, session)
    if not festival_info:
        return {
            "phase": PHASE_UNKNOWN,
            "festival_info": None,
            "days_to_festival": None,
            "is_in_season": True,
            "reason": f"未找到节日 {product.festival} 的信息",
        }
    if festival_info.get("cycle_issues"):
        return {
            "phase": PHASE_UNKNOWN,
            "festival_info": festival_info,
            "days_to_festival": None,
            "is_in_season": False,
            "reason": f"节日 {product.festival} 周期配置异常：{'；'.join(festival_info['cycle_issues'])}",
        }

    today = date.today()
    periods = festival_info.get("festival_periods") or []
    festival_date, in_period = _target_festival_date(festival_info, today)
    listing_start = festival_info.get("listing_start")

    if not festival_date:
        return {
            "phase": PHASE_NORMAL,
            "festival_info": festival_info,
            "days_to_festival": None,
            "is_in_season": True,
            "reason": f"节日 {product.festival} 无具体日期，按正常销售处理",
        }

    # ── 季节类（整季销售）：按「热卖月份 / 距季末天数」给阶段，不做"进段即峰值" ──
    #    必须放在 in_period 早返回之前，否则季节类会被"正处于销售时间段内 → 峰值"截走。
    if is_season_festival(product.festival, festival_info):
        season_end = festival_info.get("festival_end") or festival_date
        hot_start = festival_info.get("hot_start_month")
        hot_end = festival_info.get("hot_end_month")
        month = today.month
        if hot_start and hot_end:
            in_hot = (hot_start <= month <= hot_end) if hot_start <= hot_end \
                else (month >= hot_start or month <= hot_end)
        else:
            in_hot = False
        if season_end and season_end >= today:
            remain = (season_end - today).days
            if in_hot:
                phase, reason = PHASE_PEAK, (f"正处于 {product.festival} 热卖期"
                                             f"（季末 {season_end}，剩余 {remain} 天）")
            elif remain <= 30:
                phase, reason = PHASE_GROWTH, (f"距 {product.festival} 季末仅 {remain} 天，"
                                               f"旺季前置备货期")
            else:
                phase, reason = PHASE_PREP, f"距 {product.festival} 季末 {remain} 天，备货期"
        else:
            phase, reason = PHASE_BANNED, f"{product.festival} 本季已于 {season_end} 结束，禁止采购"
        return {
            "phase": phase,
            "festival_info": festival_info,
            "days_to_festival": (season_end - today).days if season_end else None,
            "is_in_season": phase in (PHASE_PREP, PHASE_GROWTH, PHASE_PEAK, PHASE_DECLINE),
            "reason": reason,
        }

    # 正处于某销售时间段内 → 峰值
    if in_period:
        return {
            "phase": PHASE_PEAK,
            "festival_info": festival_info,
            "days_to_festival": 0,
            "is_in_season": True,
            "reason": f"正处于 {product.festival} 销售时间段内，销售峰值",
        }

    days_to_festival = (festival_date - today).days
    current_month = today.month

    # 判断是否在热卖月份内
    hot_start = festival_info.get("hot_start_month")
    hot_end = festival_info.get("hot_end_month")
    is_in_hot_period = False
    if hot_start and hot_end:
        if hot_start <= hot_end:
            is_in_hot_period = hot_start <= current_month <= hot_end
        else:
            # 跨年热卖期，如 10-1月
            is_in_hot_period = current_month >= hot_start or current_month <= hot_end

    if listing_start:
        days_since_listing = (today - listing_start).days
    else:
        days_since_listing = None

    # 判断销售阶段
    if days_to_festival < 0:
        # 节后
        if days_to_festival > -30:
            phase = PHASE_DECLINE
            reason = f"节日已过{days_to_festival}天，尾期销售中"
        else:
            phase = PHASE_BANNED
            reason = "节日已结束超过30天，禁止采购"
    elif days_to_festival <= 7:
        phase = PHASE_PEAK
        reason = f"距离节日仅{days_to_festival}天，销售峰值期"
    elif days_to_festival <= 30:
        if is_in_hot_period:
            phase = PHASE_PEAK
            reason = f"距离节日{days_to_festival}天且在热卖期内，销售峰值期"
        else:
            phase = PHASE_GROWTH
            reason = f"距离节日{days_to_festival}天，仍在增长期"
    elif days_to_festival <= 60:
        phase = PHASE_GROWTH if is_in_hot_period else PHASE_PREP
        reason = f"距离节日{days_to_festival}天，备货/增长期"
    elif days_to_festival <= 120:
        phase = PHASE_PREP
        reason = f"距离节日{days_to_festival}天，备货期"
    else:
        phase = PHASE_BANNED
        reason = f"距离节日还有{days_to_festival}天，远未到采购窗口"

    is_in_season = phase in (PHASE_PREP, PHASE_GROWTH, PHASE_PEAK, PHASE_DECLINE)

    return {
        "phase": phase,
        "festival_info": festival_info,
        "days_to_festival": days_to_festival,
        "is_in_season": is_in_season,
        "reason": reason,
    }


def _row_mid(row) -> int:
    """分类工期记录 → 中间值（天）；无效记录返回 None"""
    lo, hi = row.lead_time_min, row.lead_time_max
    if lo and hi:
        return (lo + hi) // 2
    if lo:
        return lo
    if hi:
        return hi
    return None


_TRANSPORT_LABELS = {"sea": "海运", "air": "空派", "express": "快递"}


def _channel_timing(label: str, latest_purchase_date=None, days_remaining=None,
                    *, can_arrive: bool | None = None, note: str = "",
                    cycle_days: int | None = None, arrival_date_if_ordered_today: date | None = None) -> dict:
    """销售时间轴里的单渠道时效状态（不含利润）。"""
    if can_arrive is None:
        can_arrive = latest_purchase_date is not None and (days_remaining or 0) >= 0
    return {
        "label": label,
        "latest_purchase_date": str(latest_purchase_date) if latest_purchase_date else None,
        "days_remaining": days_remaining,
        "can_arrive": bool(can_arrive),
        "cycle_days": cycle_days,
        "arrival_date_if_ordered_today": (
            str(arrival_date_if_ordered_today) if arrival_date_if_ordered_today else None
        ),
        "note": note,
    }


def _unrestricted_transport_options(note: str = "无明确销售截止限制") -> dict:
    return {
        mode: _channel_timing(label, can_arrive=True, note=note)
        for mode, label in _TRANSPORT_LABELS.items()
    }


def _closed_transport_options(note: str) -> dict:
    return {
        mode: _channel_timing(label, can_arrive=False, note=note)
        for mode, label in _TRANSPORT_LABELS.items()
    }


def enrich_purchase_window_with_profit(product: Product, window: dict) -> dict:
    """给销售时间轴补充成本表利润，并计算可执行运输方式。

    老品运输可达规则：
      - 渠道必须同时满足「能赶上销售截止」和「单件 Profit > 0」；
      - 海运可执行 100 分，空派可执行 80 分，仅快递可执行 60 分；
      - 没有任何可执行的盈利渠道时，运输项为 0 分。

    返回增强后的窗口副本，不修改原 dict。利润计算异常时保留时间轴原结论，
    并把 profit_check_status 标为 unavailable，避免异常被误判成亏损。
    """
    out = dict(window or {})
    try:
        from app.services import new_product_policy

        table = new_product_policy.calc_cost_table(product)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[%s] 销售时间轴利润校验失败: %s", getattr(product, "asin", ""), exc)
        out["profit_check_status"] = "unavailable"
        out["profit_check_reason"] = str(exc)
        return out

    channels = table.get("channels") or {}
    timing = out.get("transport_options")
    if not timing:
        # 非节日/长期产品没有销售截止日；其他分支未提供时效明细时按无截止处理。
        timing = (
            _unrestricted_transport_options()
            if out.get("can_purchase") and out.get("latest_purchase_date") is None
            else {}
        )

    channel_status: dict[str, dict] = {}
    timely_modes: list[str] = []
    profitable_modes: list[str] = []
    executable_modes: list[str] = []
    for mode, label in _TRANSPORT_LABELS.items():
        cost = channels.get(mode) or {}
        time_info = timing.get(mode) or {}
        profitable = cost.get("profit") is not None and float(cost.get("profit") or 0) > 0
        can_arrive = bool(time_info.get("can_arrive"))
        if profitable:
            profitable_modes.append(mode)
        if can_arrive:
            timely_modes.append(mode)
        if profitable and can_arrive:
            executable_modes.append(mode)
        channel_status[mode] = {
            "label": label,
            "profit": cost.get("profit"),
            "margin": cost.get("margin"),
            "profitable": profitable,
            "latest_purchase_date": time_info.get("latest_purchase_date"),
            "days_remaining": time_info.get("days_remaining"),
            "can_arrive": can_arrive,
            "cycle_days": time_info.get("cycle_days"),
            "arrival_date_if_ordered_today": time_info.get("arrival_date_if_ordered_today"),
            "executable": profitable and can_arrive,
            "note": time_info.get("note") or "",
        }

    score_by_mode = {"sea": 100, "air": 80, "express": 60}
    transport_score = 0
    executable_mode = None
    for mode in ("sea", "air", "express"):
        if mode in executable_modes:
            executable_mode = mode
            transport_score = score_by_mode[mode]
            break

    out["channel_status"] = channel_status
    out["profitable_modes"] = profitable_modes
    out["timely_modes"] = timely_modes
    out["executable_modes"] = executable_modes
    out["executable_transport"] = _TRANSPORT_LABELS.get(executable_mode)
    out["transport_score"] = transport_score
    out["has_profitable_timely_channel"] = bool(executable_modes)
    out["all_channels_loss"] = not profitable_modes
    out["profit_check_status"] = "ok"

    profit_text = "、".join(
        f"{item['label']}{float(item['profit']):+.2f}美元"
        f"({float(item['margin']):+.1%})"
        for item in channel_status.values()
        if item.get("profit") is not None and item.get("margin") is not None
    )
    if executable_mode:
        suffix = (
            f"利润校验：{profit_text}；可执行渠道{_TRANSPORT_LABELS[executable_mode]}，"
            f"运输项{transport_score}分"
        )
    elif not profitable_modes:
        suffix = f"利润校验：{profit_text}；三渠道全亏，直接终止"
    elif not timely_modes:
        suffix = f"利润校验：{profit_text}；虽有盈利渠道，但均赶不上销售窗口，运输项0分"
    else:
        suffix = (
            f"利润校验：{profit_text}；可达渠道均亏损，"
            "无可执行盈利渠道，运输项0分"
        )
    out["reason"] = f"{out.get('reason', '')} | {suffix}".strip(" |")
    return out


async def resolve_lead_time(product: Product, session: AsyncSession) -> int:
    """解析大货工期：优先产品实际填写，否则按分类工期表(category_leadtimes)匹配，兜底30天

    匹配规则：
      0. products.lead_time 优先；
      1. products.sub_category 与分类工期表二级分类(level2_category)精确匹配（优先"一级+二级"联合）→ 取该行工期中间值；
      2. products.category 精确匹配二级分类(level2_category) → 取该行工期中间值；
      3. products.category 精确匹配一级分类(level1_category)：
         - 一级分类下有二级明细（分类挂在大类上）→ 按各二级最长工期（max 天数最大）取；
         - 一级分类为独立行（level2 为空）→ 用该行工期；
      4. 兜底 30 天。
    """
    if product.lead_time:
        return int(product.lead_time)

    # ── 0) 优先用二级分类(sub_category)精确匹配工期 ──
    #       - 优先"一级+二级"联合匹配，避免同名二级跨大类误配；
    #       - 匹配不到时再仅按二级分类匹配。
    sub_category = (product.sub_category or "").strip()
    if sub_category:
        _base = select(CategoryLeadtime).where(CategoryLeadtime.level2_category == sub_category)
        _cat = (product.category or "").strip()
        _row = None
        if _cat:
            _row = (await session.execute(_base.where(CategoryLeadtime.level1_category == _cat))).scalar_one_or_none()
        if _row is None:
            _row = (await session.execute(_base)).scalar_one_or_none()
        if _row is not None:
            _mid = _row_mid(_row)
            return _mid if _mid is not None else 30

    category = (product.category or "").strip()
    if not category:
        return 30

    # 1) 二级分类精确匹配（如 磁贴/硅胶类/纸质挂饰类）
    row = (await session.execute(
        select(CategoryLeadtime).where(CategoryLeadtime.level2_category == category)
    )).scalar_one_or_none()
    if row is not None:
        mid = _row_mid(row)
        return mid if mid is not None else 30

    # 2) 一级分类匹配
    rows = (await session.execute(
        select(CategoryLeadtime).where(CategoryLeadtime.level1_category == category)
    )).scalars().all()
    if not rows:
        return 30
    if any(r.level2_category for r in rows):
        # 分类挂在一级大类上 → 按最长工期（各二级 max 天数的最大值）
        ends = [r.lead_time_max or r.lead_time_min for r in rows
                if (r.lead_time_max or r.lead_time_min) is not None]
        return max(ends) if ends else 30
    # 一级独立行
    mid = _row_mid(rows[0])
    return mid if mid is not None else 30


async def check_purchase_window(product: Product, session: AsyncSession) -> dict:
    """判断当前是否还能赶上旺季采购

    考虑因素：
    - 产品工期（lead_time）
    - 运输时间（海运/空派/快递）
    - 距离节日的天数
    - 装饰品vs非装饰品（售卖截止日不同）

    Args:
        product: 产品对象
        session: 数据库会话

    Returns:
        dict: {
            "can_purchase": bool,              # 是否能采购
            "recommended_transport": str,      # 推荐运输方式
            "latest_purchase_date": date,      # 最晚采购日期
            "days_remaining": int,             # 剩余天数
            "transport_options": dict,         # 三渠道各自最晚采购日/是否可赶上
            "reason": str,
        }

    采购主流程会再调用 enrich_purchase_window_with_profit，把成本表渠道利润并入
    channel_status、executable_modes 与 transport_score；时间可达本身不等于可执行。

    长期产品（product_type=长期产品）全年销售不过季 → 无时间限制可采购。
    """
    if (
        getattr(product, "analysis_mode", None) == "long_term"
        or (getattr(product, "product_type", "") or "") == "长期产品"
    ):
        return {
            "can_purchase": True,
            "recommended_transport": "海运",
            "latest_purchase_date": None,
            "days_remaining": 365,
            "reason": "长期产品，全年销售不过季，无时间限制",
            "transport_options": _unrestricted_transport_options("长期产品无销售截止限制"),
        }
    if not product.festival:
        return {
            "can_purchase": True,
            "recommended_transport": "海运",
            "latest_purchase_date": None,
            "days_remaining": 365,
            "reason": "非节日产品，无时间限制",
            "transport_options": _unrestricted_transport_options("非节日产品无销售截止限制"),
        }

    festival_info = await get_festival_info(product.festival, session)
    if not festival_info or not festival_info.get("festival_date"):
        return {
            "can_purchase": True,
            "recommended_transport": "海运",
            "latest_purchase_date": None,
            "days_remaining": 365,
            "reason": f"节日 {product.festival} 信息不全，无时间限制",
            "transport_options": _unrestricted_transport_options("节日信息不全，按无截止限制"),
        }
    if festival_info.get("cycle_issues"):
        return {
            "can_purchase": False,
            "recommended_transport": "无法判断",
            "latest_purchase_date": None,
            "days_remaining": None,
            "reason": (
                f"节日 {product.festival} 周期配置异常："
                f"{'；'.join(festival_info['cycle_issues'])}"
            ),
            "transport_options": _closed_transport_options("节日周期配置异常"),
        }

    today = date.today()
    periods = festival_info.get("festival_periods") or []
    festival_date, in_period = _target_festival_date(festival_info, today)
    if not festival_date:
        return {
            "can_purchase": True,
            "recommended_transport": "海运",
            "latest_purchase_date": None,
            "days_remaining": 365,
            "reason": f"节日 {product.festival} 信息不全，无时间限制",
            "transport_options": _unrestricted_transport_options("节日信息不全，按无截止限制"),
        }
    if is_season_festival(product.festival, festival_info):
        # ── 季节类（整季销售）：不做"已进入销售时间段即不可采购"的短路 ──
        #    需求基准日改为「季末」；季末已过 → 过季；季内 → 按最晚采购日公式判断能否赶上。
        season_end = festival_info.get("festival_end")
        if not season_end:
            return {
                "can_purchase": True,
                "recommended_transport": "海运",
                "latest_purchase_date": None,
                "days_remaining": 365,
                "reason": f"{product.festival} 未配置季末时间，按无时间限制处理",
                "transport_options": _unrestricted_transport_options("未配置季末时间"),
            }
        if season_end < today:
            return {
                "can_purchase": False,
                "recommended_transport": "无法赶上",
                "latest_purchase_date": None,
                "days_remaining": 0,
                "reason": f"{product.festival} 本季已于 {season_end} 结束，无法赶上采购窗口",
                "transport_options": _closed_transport_options("季末已过"),
            }
        festival_date = season_end   # 需求基准日 = 季末
    else:
        # 普通节日：已进入或已过全部销售时间段 → 无法赶上（保持不变）
        if in_period or (periods and not any(p["start"] >= today for p in periods)):
            return {
                "can_purchase": False,
                "recommended_transport": "无法赶上",
                "latest_purchase_date": None,
                "days_remaining": 0,
                "reason": f"{product.festival} 销售时间段已开始或已结束，无法赶上采购窗口",
                "transport_options": _closed_transport_options("销售时间段已开始或已结束"),
            }
    lead_time = await resolve_lead_time(product, session)

    # 判断产品类型以确定售卖截止日（语义分类：装饰品/非装饰品，取自 semantic_classifications 表）
    semantic = await get_semantic_classification(session, product.asin)
    is_decoration = (semantic or "").strip() == "装饰品"

    # 运输时间：与补货周期、评分和批次规划共用同一淡旺季口径。
    transport_days = effective_transport_days(today)
    sea_days = transport_days["sea"]
    air_days = transport_days["air"]
    express_days = transport_days["express"]
    sea_cycle = lead_time + sea_days
    air_cycle = lead_time + air_days
    express_cycle = lead_time + express_days

    # 缓存天数判定：装饰品=14，非装饰品=3
    selling_end_days_before = buffer_days(semantic)
    selling_end_date = festival_date - timedelta(days=selling_end_days_before)

    # 计算各运输方式的最晚采购日期（结果统一再提前 PURCHASE_BUFFER_DAYS 天作为缓冲）
    # 采购缓冲：参数化（purchase_buffer_days，默认 3 天）
    PURCHASE_BUFFER_DAYS = int(getattr(settings, "PURCHASE_BUFFER_DAYS", 3) or 0)
    latest_sea = selling_end_date - timedelta(days=lead_time + sea_days + PURCHASE_BUFFER_DAYS)
    latest_air = selling_end_date - timedelta(days=lead_time + air_days + PURCHASE_BUFFER_DAYS)
    latest_express = selling_end_date - timedelta(days=lead_time + express_days + PURCHASE_BUFFER_DAYS)

    days_to_sea = (latest_sea - today).days
    days_to_air = (latest_air - today).days
    days_to_express = (latest_express - today).days
    transport_options = {
        "sea": _channel_timing(
            "海运", latest_sea, days_to_sea,
            cycle_days=sea_cycle, arrival_date_if_ordered_today=today + timedelta(days=sea_cycle),
        ),
        "air": _channel_timing(
            "空派", latest_air, days_to_air,
            cycle_days=air_cycle, arrival_date_if_ordered_today=today + timedelta(days=air_cycle),
        ),
        "express": _channel_timing(
            "快递", latest_express, days_to_express,
            cycle_days=express_cycle,
            arrival_date_if_ordered_today=today + timedelta(days=express_cycle),
        ),
    }

    if days_to_sea >= 0:
        return {
            "can_purchase": True,
            "recommended_transport": "海运",
            "latest_purchase_date": latest_sea,
            "days_remaining": days_to_sea,
            "reason": (f"海运可赶上销售截止，最晚采购日{latest_sea}，剩余{days_to_sea}天；"
                       f"今天下单预计{today + timedelta(days=sea_cycle)}到仓（工期{lead_time}+海运{sea_days}）"),
            "transport_options": transport_options,
            "transport_days": transport_days,
            "transport_cycles": {"sea": sea_cycle, "air": air_cycle, "express": express_cycle},
        }
    elif days_to_air >= 0:
        return {
            "can_purchase": True,
            "recommended_transport": "空派",
            "latest_purchase_date": latest_air,
            "days_remaining": days_to_air,
            "reason": (f"海运来不及，空派可赶上，最晚采购日{latest_air}，剩余{days_to_air}天；"
                       f"今天下单预计{today + timedelta(days=air_cycle)}到仓（工期{lead_time}+空派{air_days}）"),
            "transport_options": transport_options,
            "transport_days": transport_days,
            "transport_cycles": {"sea": sea_cycle, "air": air_cycle, "express": express_cycle},
        }
    elif days_to_express >= 0:
        # 仅快递可赶上 = 备货窗口已近关闭，采购过急且快递运费过高 → 视为过季/无法从容备货，不采购
        return {
            "can_purchase": False,
            "recommended_transport": "仅快递",
            "latest_purchase_date": latest_express,
            "days_remaining": days_to_express,
            "reason": (f"仅快递可赶上（最晚{latest_express}，剩余{days_to_express}天），"
                       "海运/空运均来不及，备货过急运费过高，视为过季不采购"),
            "transport_options": transport_options,
            "transport_days": transport_days,
            "transport_cycles": {"sea": sea_cycle, "air": air_cycle, "express": express_cycle},
        }
    else:
        return {
            "can_purchase": False,
            "recommended_transport": "无法赶上",
            "latest_purchase_date": latest_express,
            "days_remaining": days_to_express,
            "reason": f"任何运输方式均无法赶上销售窗口，最晚已过{abs(days_to_express)}天",
            "transport_options": transport_options,
            "transport_days": transport_days,
            "transport_cycles": {"sea": sea_cycle, "air": air_cycle, "express": express_cycle},
        }


async def get_recommended_transport(
    product: Product,
    session: AsyncSession,
    preferred_mode: str = "sea",
) -> dict:
    """根据时间紧迫度推荐运输方式

    Args:
        product: 产品对象
        session: 数据库会话
        preferred_mode: 首选运输方式（sea/air/express）

    Returns:
        dict: {"mode": str, "days": int, "reason": str}
    """
    window = await check_purchase_window(product, session)

    transport_modes = {"海运": settings.SEA_PEAK_DAYS, "空派": settings.AIR_PEAK_DAYS, "快递": settings.EXPRESS_PEAK_DAYS}
    mode_cn = {"sea": "海运", "air": "空派", "express": "快递"}

    preferred_cn = mode_cn.get(preferred_mode, "海运")
    preferred_days = transport_modes.get(preferred_cn, 30)

    if window["can_purchase"]:
        return {
            "mode": window["recommended_transport"],
            "days": transport_modes.get(window["recommended_transport"], 30),
            "reason": window["reason"],
        }
    else:
        return {
            "mode": "无法采购",
            "days": 999,
            "reason": window["reason"],
        }
