"""DeepSeek AI 评估服务（直接调用官方 API，OpenAI 兼容格式）

用途：
  - evaluate_purchase: 对单个ASIN给出采购决策综合评估（未来销量/建议数量/原因/风险）
  - generate_daily_report_ai: 生成采购日报整体总结 + 每条重点提醒的全面分析
  - generate_old_product_advance_add_ai: 解释独立的老品季节性提前加订规则结果

设计原则：
  - AI 只做“解释/校验/建议”，规则计算结果始终兜底
  - 失败/超时/未配置时回退规则原因，不影响主流程
  - 每次评估落库 ai_evaluations，可追溯
"""

import json
import logging
import time
from datetime import date, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.ai_evaluation import AiEvaluation
from app.models.calculation import CalculationResult, CalculationStepResult
from app.models.inventory import InventorySnapshot
from app.models.product import Product
from app.models.profit_report_stat import ProfitReportStat
from app.models.sales import SalesData
from app.models.sales_statistics import SalesStatisticsReport
from app.services import new_product_policy
from app.services.sales_fallback import (
    get_daily_sales_dual,
    sum_daily_sales_dual,
)

logger = logging.getLogger(__name__)


def ai_enabled() -> bool:
    return bool(settings.DEEPSEEK_AI_EVAL_ENABLED and settings.DEEPSEEK_API_KEY)


async def chat_completion(
    messages: list,
    temperature: float = 0.3,
    max_tokens: int = 2000,
    json_mode: bool = True,
    timeout: float | None = None,
) -> str:
    """调用 DeepSeek Chat Completions（OpenAI 兼容，支持 JSON mode）"""
    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY")
    url = f"{settings.DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions"
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=timeout or settings.DEEPSEEK_TIMEOUT) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    choice = data["choices"][0]
    content = (choice["message"].get("content") or "").strip()
    if not content:
        raise RuntimeError(
            f"AI 返回空正文：finish_reason={choice.get('finish_reason')}，usage={data.get('usage')}"
        )
    return content


def _parse_json_text(text: str) -> dict:
    """解析模型输出（容忍 markdown 代码块）"""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return json.loads(text)


def _fmt_percent(value) -> str | None:
    """小数比率 → 一位小数百分比（0.328 → 32.8%）；缺失/非法返回 None。"""
    try:
        if value is None or value == "":
            return None
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return None


def _fmt_acos_percent(value) -> str | None:
    """ACOS 小数 → 四位百分比（0.497603 → 49.7603%）；保持接口精度。"""
    try:
        if value is None or value == "":
            return None
        return f"{float(value) * 100:.4f}%"
    except (TypeError, ValueError):
        return None


def _ad_metrics_for_ai(product) -> dict:
    """AI 广告维度输入：花费与唯一 ACOS 口径必须一起提供。"""
    acos = getattr(product, "acos_30d", None)
    return {
        "广告花费(7/30天)": [
            getattr(product, "seven_spend", None),
            getattr(product, "thirty_spend", None),
        ],
        "广告ACOS": _fmt_acos_percent(acos),
        "广告ACOS原始值": acos,
    }


async def _save_evaluation(
    session: AsyncSession,
    asin: str,
    eval_type: str,
    input_data: dict,
    output_data: dict,
    model: str,
    status: str,
    latency_ms: int,
    error_message: str | None = None,
    calculation_id: int | None = None,
    calc_date: date | None = None,
    commit: bool = True,
) -> int | None:
    row = AiEvaluation(
        asin=asin,
        calc_date=calc_date or date.today(),
        calculation_id=calculation_id,
        eval_type=eval_type,
        input_data=json.dumps(input_data, ensure_ascii=False, default=str),
        output_data=json.dumps(output_data, ensure_ascii=False, default=str),
        model=model,
        status=status,
        latency_ms=latency_ms,
        error_message=error_message,
    )
    session.add(row)
    if commit:
        await session.commit()
    else:
        await session.flush()
    return row.id


def _fallback_reason(result, cost_table=None) -> str:
    """规则兜底原因"""
    trigger = result.purchase_trigger or ""
    qty = result.suggested_qty or 0
    days = result.inventory_days
    cycle = result.replenishment_cycle
    parts = []
    if trigger:
        parts.append(f"触发判断：{trigger}")
    if days is not None and cycle is not None:
        parts.append(f"库存可售{days}天 vs 补货周期{cycle}天")
    if qty > 0:
        parts.append(f"建议采购{qty}件")
    if cost_table and cost_table.get("channels"):
        profits = {m: c["profit"] for m, c in cost_table["channels"].items()}
        parts.append(f"成本表利润：{profits}")
    return "；".join(parts) if parts else "无历史数据"


async def _fetch_last_year_30d(asin: str, session: AsyncSession, start: date, end: date):
    """去年近30天销量：匹配"近30天日销量"窗口的去年同日区间。

    优先读 sales_statistics_reports 缓存（领星 sales-statistics 按日区间实抓落库）；
    缓存缺失时调用领星网页API（filterDateType=day）实抓并幂等落库，再读取。
    返回 int（销量）或 None。
    """
    _row = (await session.execute(
        select(SalesStatisticsReport).where(
            SalesStatisticsReport.asin == asin,
            SalesStatisticsReport.stat_start_date == start.isoformat(),
            SalesStatisticsReport.stat_end_date == end.isoformat(),
        )
    )).scalar_one_or_none()
    if _row is not None and _row.total_value is not None:
        return int(float(_row.total_value))

    # 该窗口若已有任意记录（说明已同步过），本ASIN无记录即去年该窗口无销量，不重复同步
    _window_synced = (await session.execute(
        select(SalesStatisticsReport.id).where(
            SalesStatisticsReport.stat_start_date == start.isoformat(),
            SalesStatisticsReport.stat_end_date == end.isoformat(),
        ).limit(1)
    )).scalar_one_or_none()
    if _window_synced is not None:
        return None

    # 无缓存 → 调领星 sales-statistics 网页API 按日区间实抓并落库（幂等：同区间先删后写）
    try:
        from scripts.sync_sales_statistics import sync_sales_statistics as _sync

        await _sync(start=start.isoformat(), end=end.isoformat(),
                    query_type="volume", group_type="asin", filter_date_type="day")
        _row = (await session.execute(
            select(SalesStatisticsReport).where(
                SalesStatisticsReport.asin == asin,
                SalesStatisticsReport.stat_start_date == start.isoformat(),
                SalesStatisticsReport.stat_end_date == end.isoformat(),
            )
        )).scalar_one_or_none()
        if _row is not None and _row.total_value is not None:
            return int(float(_row.total_value))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[{asin}] 去年近30天({start}~{end})抓取失败: {e}")
    return None


# AI 上下文里的"当次实时结论"键（计算尚未落库，用于替代上一版结果的口径）
LIVE_KEY = "当次计算(实时,未落库)"


def build_live_hint(live: dict | None) -> str:
    """当传入当次实时结论时，给 AI 的优先级说明（纯函数，可单测）"""
    if not live:
        return ""
    return (
        f"【重要：当次口径优先】数据里的『{LIVE_KEY}』是本次计算刚刚得到、尚未落库的实时结论"
        "（销售时间轴/能否采购/推荐运输方式/最晚采购日/触发/库存天数/评分/建议量等）。"
        f"当它与『最新计算』（上一版已落库结果）冲突时，一律以『{LIVE_KEY}』为准；"
        "严禁把上一版的『无法赶上采购窗口 / 触发 / 建议量 / 库存天数』等结论当作当前事实复述。"
    )


def merge_live_context(snapshot: dict, live: dict | None) -> dict:
    """把当次实时结论并入 AI 输入快照（纯函数，可单测）"""
    if not live:
        return snapshot
    merged = dict(snapshot)
    merged[LIVE_KEY] = live
    return merged


def evaluation_live_matches(input_data: str | None, live: dict | None) -> bool:
    """判断已落库 AI 评估是否基于完全相同的当次计算输入。"""
    if not live:
        return False
    try:
        snapshot = json.loads(input_data or "{}")
        user = snapshot.get("user")
        payload = json.loads(user) if isinstance(user, str) else user
        cached_live = (payload or {}).get(LIVE_KEY)
        return json.dumps(cached_live, ensure_ascii=False, sort_keys=True, default=str) == (
            json.dumps(live, ensure_ascii=False, sort_keys=True, default=str)
        )
    except (json.JSONDecodeError, TypeError, AttributeError):
        return False


async def evaluate_purchase(asin: str, session: AsyncSession,
                            eval_type: str = "purchase_advice",
                            live: dict | None = None,
                            calculation_id: int | None = None,
                            bind_calculation: bool = True,
                            eval_ref: dict | None = None) -> dict:
    """对单个 ASIN 做 DeepSeek 采购决策评估

    live: 当次计算的实时结论（尚未落库），会以『当次计算(实时,未落库)』并入上下文并优先于
          『最新计算』（上一版落库结果），避免 AI 复述上一版口径（如"无法赶上采购窗口"）。
    calculation_id: 显式绑定到某条计算结果；不传且 bind_calculation=True 时绑定最新结果。
    bind_calculation: 计算主流程调用时传 False（当次结果尚未落库），落库后再由流程回填。
    eval_ref: 可选输出参数；保存后写入 {"id": AiEvaluation.id}，供主流程回填 calculation_id。
    """
    started = time.time()
    product = (await session.execute(
        select(Product).where(Product.asin == asin)
    )).scalar_one_or_none()
    if product is None:
        return {"asin": asin, "status": "failed", "error": "产品不存在"}

    latest = (await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date.desc())
        .limit(1)
    )).scalar_one_or_none()
    resolved_calculation_id = calculation_id
    if resolved_calculation_id is None and bind_calculation and latest is not None:
        resolved_calculation_id = latest.id

    history_rows = (await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin, CalculationResult.calc_date >= date.today() - timedelta(days=30))
        .order_by(CalculationResult.calc_date)
    )).scalars().all()
    history = [
        {
            "日期": r.calc_date.isoformat(),
            "级别": r.purchase_level,
            "建议数量": r.suggested_qty,
            "库存天数": r.inventory_days,
            "触发": r.purchase_trigger,
        }
        for r in history_rows[-14:]
    ]

    # 前三次分析结果 + 人工反馈（供 AI 评估预测时参考历史表现与纠偏意见）
    recent3 = (await session.execute(
        select(CalculationResult)
        .where(CalculationResult.asin == asin)
        .order_by(CalculationResult.calc_date.desc())
        .limit(3)
    )).scalars().all()
    last_three = []
    for r in reversed(recent3):  # 按日期升序展示
        score_detail = None
        if r.score_detail:
            try:
                score_detail = json.loads(r.score_detail)
            except (json.JSONDecodeError, TypeError):
                score_detail = r.score_detail
        last_three.append({
            "日期": r.calc_date.isoformat(),
            "预测总销量": r.forecast_total,
            "可用库存": r.available_stock,
            "库存天数": r.inventory_days,
            "触发": r.purchase_trigger,
            "建议数量": r.suggested_qty,
            "评分": r.purchase_score,
            "级别": r.purchase_level,
            "评分明细": score_detail,
            "人工反馈": r.user_feedback,
            "反馈时间": r.feedback_at.isoformat() if r.feedback_at else None,
        })

    # 公式预测系数（Step5 未来销量预测落库：趋势/市场/广告/Listing）
    formula_coeffs = None
    step5 = (await session.execute(
        select(CalculationStepResult)
        .where(CalculationStepResult.asin == asin, CalculationStepResult.step_no == 5)
        .order_by(CalculationStepResult.calc_date.desc(), CalculationStepResult.id.desc())
        .limit(1)
    )).scalar_one_or_none()
    if step5 and step5.output_data:
        try:
            step5_out = json.loads(step5.output_data)
            formula_coeffs = step5_out.get("forecast_coeffs")
        except (json.JSONDecodeError, TypeError):
            formula_coeffs = None

    cost_table = new_product_policy.calc_cost_table(product)

    # 近30天日销量（未来销量评估基础）
    _start30 = date.today() - timedelta(days=30)
    sales_rows = (await session.execute(
        select(SalesData.date, SalesData.sales_qty)
        .where(SalesData.asin == asin, SalesData.date >= _start30)
        .order_by(SalesData.date)
    )).all()
    # 双源优先：daily_sales_stats（逐日实抓）优先，缺时回退 sales_data
    if not sales_rows:
        _fb = await get_daily_sales_dual(asin, _start30, date.today(), session, use_zero=True)
        sales_rows = [(d, q) for d, q in sorted(_fb.items())]
        logger.info(f"[{asin}] 近30天销量双源优先 daily_sales_stats: {len(sales_rows)} 条")
    daily_sales = [{"日期": r[0].isoformat(), "销量": r[1]} for r in sales_rows]
    sales_total = sum(r[1] for r in sales_rows)
    sales_avg = round(sales_total / max(len(sales_rows), 1), 2)
    last7 = sum(r[1] for r in sales_rows[-7:])
    prev7 = sum(r[1] for r in sales_rows[-14:-7])
    trend = "上升" if last7 > prev7 * 1.1 else ("下降" if last7 < prev7 * 0.9 else "平稳")
    # 老品趋势：用系统同比涨跌%（该月 vs 去年同月）数值化；新品保留近7天 vs 前7天文字趋势
    if getattr(product, "product_stage", None) == "老品":
        trend = "数据不足"  # 无去年同月数据时占位，_yoy 计算后再覆盖

    # 库存快照（可用库存组成）
    snap = (await session.execute(
        select(InventorySnapshot)
        .where(InventorySnapshot.asin == asin)
        .order_by(InventorySnapshot.snapshot_date.desc())
        .limit(1)
    )).scalar_one_or_none()

    # 同比/环比：历史月度表（领星利润报表按月回填 + SIF 趋势）
    from app.models.historical_monthly import HistoricalMonthlyStats

    hist_rows = (await session.execute(
        select(HistoricalMonthlyStats).where(HistoricalMonthlyStats.asin == asin)
    )).scalars().all()
    hist = {(r.month, r.source): r for r in hist_rows}
    _today = date.today()
    _lm = _today.month - 1 or 12
    _ly = _today.year - (1 if _today.month == 1 else 0)
    _lm_key = f"{_ly}-{_lm:02d}"                     # 上月
    _lpm_key = f"{_today.year - 1}-{_lm:02d}"        # 去年上月（同比基准，完整月）
    _lpm = hist.get((_lpm_key, "lingxing"))
    _last_m = hist.get((_lm_key, "lingxing"))
    _yoy = None
    if _last_m and _lpm and (_lpm.sale_quantity or 0) > 0:
        _yoy = round(((_last_m.sale_quantity or 0) - _lpm.sale_quantity) / _lpm.sale_quantity * 100, 1)
    # 老品趋势：用同比涨跌%（该月 vs 去年同月）数值化，覆盖初始占位
    if getattr(product, "product_stage", None) == "老品":
        if _yoy is None:
            trend = "数据不足"
        elif _yoy > 0:
            trend = f"上升(+{_yoy}%)"
        elif _yoy < 0:
            trend = f"下降({_yoy}%)"
        else:
            trend = "平稳(0%)"

    # 去年近30天：与"近30天日销量"窗口对应的去年同日区间（领星 sales-statistics 按日区间实抓）
    if sales_rows:
        _cur_start, _cur_end = sales_rows[0][0], sales_rows[-1][0]
    else:
        _cur_start, _cur_end = _today - timedelta(days=29), _today
    _ly30_start = _cur_start.replace(year=_cur_start.year - 1)
    _ly30_end = _cur_end.replace(year=_cur_end.year - 1)
    _ly30_value = await _fetch_last_year_30d(asin, session, _ly30_start, _ly30_end)
    # 双源优先：daily_sales_stats（逐日实抓）读去年近30天销量，缺时回退原数据源
    if _ly30_value is None or _ly30_value == 0:
        _fb_ly30 = await sum_daily_sales_dual(asin, _ly30_start, _ly30_end, session)
        if _fb_ly30:
            _ly30_value = _fb_ly30
            logger.info(f"[{asin}] 去年近30天({_ly30_start}~{_ly30_end})兜底 daily_sales_stats: {_fb_ly30}")

    # ── 节日窗口口径：直接读系统最新计算结果（唯一口径：窗口各月占比逐月扣减），不再本地复算 ──
    festival_info = None
    if getattr(product, "festival", None):
        # Step 7 采购触发判断：系统已按「窗口各月预估 ÷ 该月天数 → 逐月扣减可用库存」算出库存天数
        _step7 = (await session.execute(
            select(CalculationStepResult)
            .where(CalculationStepResult.asin == asin, CalculationStepResult.step_no == 7)
            .order_by(CalculationStepResult.calc_date.desc(), CalculationStepResult.id.desc())
            .limit(1)
        )).scalar_one_or_none()
        _s7_out = {}
        if _step7 and _step7.output_data:
            try:
                _s7_out = json.loads(_step7.output_data)
            except (json.JSONDecodeError, TypeError):
                _s7_out = {}
        festival_info = {
            "节日": product.festival,
            "系统最新计算库存天数": latest.inventory_days if latest else None,
            "系统最新触发": latest.purchase_trigger if latest else None,
            "系统最新可用库存": latest.available_stock if latest else None,
            "系统最新补货周期": latest.replenishment_cycle if latest else None,
            "Step7库存天数": _s7_out.get("inventory_days"),
            "Step7补货周期": _s7_out.get("replenishment_cycle"),
            "Step7建议运输方式": _s7_out.get("recommended_transport"),
            "Step7判断依据": _step7.reason if _step7 else None,
        }

    input_data = {
        "asin": asin,
        "产品名": product.product_name,
        "生命周期": product.life_cycle,
        "产品阶段": product.product_stage,
        "产品类型": product.product_type,
        "基础信息": {
            "利润率": _fmt_percent(getattr(product, "profit_rate", None)),
            "利润率原始值": getattr(product, "profit_rate", None),
            "利润率来源": "经营利润报表（近30天汇总毛利率）",
        },
        "节日": product.festival,
        "核心销售月份": product.core_months,
        "季节占比": None,  # 季节曲线已停用
        "售价": product.price,
        "采购单价": new_product_policy.unit_cost(product),
        "单箱数量": product.box_quantity,
        "最低采购量": product.min_order_qty,
        **_ad_metrics_for_ai(product),
        "近30天日销量": daily_sales,
        "销量汇总": {"总销量": sales_total, "日均": sales_avg, "近7天": last7, "前7天": prev7, "趋势": trend},
        "同比环比": {
            "去年近30天": {
                "区间": f"{_ly30_start.isoformat()} ~ {_ly30_end.isoformat()}",
                "销量": _ly30_value,
                "数据来源": "领星(sales-statistics)按日区间实抓",
            },
            "上月": {"月份": _lm_key, "销量": _last_m.sale_quantity if _last_m else None},
            "同比涨跌%": _yoy,
        },
        "库存快照": {
            "FBA可售": snap.fba_available if snap else None,
            "FBA预留（总）": snap.fba_reserved if snap else None,
            "FBA在途": (
                (snap.fba_inbound or 0) + (snap.fba_inbound_shipped or 0)
                if snap else None
            ),
            "本地库存": snap.local_stock if snap else None,
            "采购待到货": snap.purchase_on_order if snap else None,
            "快照日期": snap.snapshot_date.isoformat() if snap else None,
        },
        "领星库存口径": {
            "FBA可售天数": snap.fba_available_days if snap else None,
            "预计售罄日": snap.stockout_date.isoformat() if snap and snap.stockout_date else None,
            "预估日销": snap.estimated_daily_sales if snap else None,
        },
        "成本表": cost_table,
        "最新计算": {
            "日期": latest.calc_date.isoformat() if latest else None,
            "预测总销量": latest.forecast_total if latest else None,
            "预测明细": json.loads(latest.forecast_months) if latest and latest.forecast_months else None,
            "可用库存": latest.available_stock if latest else None,
            "库存天数": latest.inventory_days if latest else None,
            "补货周期": latest.replenishment_cycle if latest else None,
            "触发": latest.purchase_trigger if latest else None,
            "建议数量": latest.suggested_qty if latest else None,
            "级别": latest.purchase_level if latest else None,
            "评分明细": latest.score_detail if latest else None,
            "人工反馈": latest.user_feedback if latest else None,
        },
        "公式预测系数(趋势/市场/广告/Listing)": formula_coeffs or "无落库记录",
        "前三次分析结果与反馈": last_three,
        "近30天历史": history,
        "节日窗口口径": festival_info or None,
    }

    system = (
        "你是亚马逊跨境电商资深补货顾问。基于系统给出的结构化数据（产品档案、成本表、"
        "最新计算结果、近30天日销量、库存快照、季节占比、公式预测系数、前三次分析结果与反馈、近30天历史），"
        "先结合【公式预测系数（趋势/市场/广告/Listing）+ 前三次分析结果与人工反馈 + 销量趋势】评估未来销量预测是否合理，"
        "再对采购决策做全面评估。"
        "重要要求：必须综合【销量趋势、库存健康、成本利润、广告、生命周期、节日/季节窗口、前三次分析反馈、上次补货效果】"
        "多个维度分析，不得只凭单一指标下结论；各因素相互矛盾时，要说明权衡逻辑。"
        "若产品类型为「长期产品」（全年销售不过季），节日/季节窗口维度不适用，"
        "禁止用旺季/淡季/过季等季节理由评估该产品，应按全年稳定需求判断。"
        "【禁止项】任何字段与文本中都严禁出现「生命周期系数」字样及其数值"
        "（如「生命周期:热卖期老品 生命周期系数1.3,」）：系统仅在预测新品销量时内部使用该系数，"
        "老品明确不叠加、整套规则中也无该系数参与，「生命周期」维度只允许描述产品当前所处的阶段"
        "（启动期/增长期/热卖期/成熟期/下降期）及其对需求的定性影响，"
        "不得写出任何系数数字，也不得声称对老品（或对本品）叠加了生命周期系数。"
        "若前三次分析中有运营人员的人工反馈（如纠偏、实际断货、市场变化），必须重点参考并说明采纳情况。"
        "【数字忠实性硬约束】上述任何字段的文本中出现的数字（可用库存、库存天数、补货周期、建议数量、预测销量、"
        "利润率、ACOS 等）必须逐字取自下方输入 JSON 的对应字段，禁止估算、改写、四舍五入、换算单位或换口径复述；"
        "严禁出现输入 JSON 中不存在的数字（例如自行推演的安全库存天数、冗余天数、缓冲天数）。"
        "【广告ACOS】必须原样引用输入中的『广告ACOS』或『广告ACOS原始值』，"
        "禁止用广告花费÷销售额、成本表毛利率或其他广告指标替代；字段为空时才写“无该数据”。"
        "【运输衔接】若输入含『当次计算(实时,未落库).运输衔接』，补货必须选择其中"
        "『可在库存耗尽前到货』的方式；不能仅因某方式能赶销售截止就推荐它。"
        "若某方式到货仍会先断货，必须明确说明断货区间，不得写成可及时补货。"
        "【基础信息利润率】【基础信息.利润率】是产品基础信息中的利润率（经营利润报表回填），"
        "必须在 factors 的“利润率”字段中原样写出，并在 reason 中明确提及；"
        "禁止用成本表任一渠道毛利率替代或改写该值；该字段缺失时写“无该数据”。"
        "本系统的库存、补货周期、触发线、建议数量公式均已精确落库并作为权威口径，AI 只负责如实汇报与多维评估，"
        "不得自行追加任何安全库存/冗余/缓冲天数，也不得用自行计算的数值替代【最新计算】中的落库结果；"
        "若某数据在输入中缺失，请直接说明「无该数据」，不得臆造。"
        "建议数量（suggested_qty）以【最新计算.建议数量】为基准校验：结合【库存可售天数、可用库存、补货周期、未来预测需求、利润率】"
        "判断该量是否合理，合理则直接沿用系统值；确实不合理时才可微调，并必须在 reason 中说明调整依据；"
        "库存覆盖天数充足或处于下降期/利润为负时少补或不补（可返回0）；"
        "不要随手给整数300，数量要与销量/库存数据匹配。"
        "请输出 JSON，格式："
        '{"forecast":{"assessment":"对规则预测的评估(80字内，结合公式系数、前三次分析反馈、近30天销量、趋势、季节占比、广告、去年同月)",'
        '"suggested_forecast_total":整数,"trend":"上升|平稳|下降"},'
        '"factors":{"销量趋势":"...","库存健康":"...","利润率":"必须原样引用基础信息.利润率",'
        '"成本/利润":"...","广告ACOS":"...",'
        '"生命周期":"仅描述阶段(启动/增长/热卖/成熟/下降)及需求影响，禁止出现任何系数",'
        '"节日/季节窗口":"...","前三次分析/反馈":"...","上次补货效果":"..."},'
        '"conclusion":"建议采购|观察|暂停|终止","suggested_qty":整数,'
        '"reason":"100-180字综合分析，必须覆盖上述多个维度、明确提及基础信息利润率，并给出权衡结论",'
        '"risks":["风险点数组"],"confidence":"高|中|低"}'
    )
    if festival_info:
        system += (
            "【重要：节日/季节性产品专用口径】本产品为节日产品，【最新计算.库存天数】与"
            "【节日窗口口径.系统最新计算库存天数】是系统按「节日窗口各月占比 → 每月÷该月天数 → "
            "逐月扣减可用库存」算出的权威库存覆盖天数（口径唯一，已落库），请直接采信，不要自行复算。"
            "禁止用近30天日均重新计算库存覆盖天数或据此判断断货——节日产品旺季需求集中，"
            "即使近30天日均显示库存充足，只要【节日窗口口径.Step7判断依据】显示窗口仍有缺口"
            "或库存天数不足，就必须提示需提前补货；请结合节日窗口口径数据说明，"
            "避免出现\"库存充足/无断货风险\"等与窗口口径矛盾的说法。"
            "若【系统最新计算库存天数】为空，表示去年同窗口无销量（无各月占比），"
            "库存天数按口径不计算，请勿臆造天数。"
        )
    # 当次实时结论优先：并入上下文并追加优先级说明（避免 AI 复述上一版口径）
    if live:
        input_data = merge_live_context(input_data, live)
        system += build_live_hint(live)
    user = json.dumps(input_data, ensure_ascii=False)

    input_snapshot = {"system": system, "user": user}
    try:
        content = await chat_completion([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ], max_tokens=100000, timeout=180)  # 推理模型的 reasoning_tokens 会吃光输出预算导致正文为空；上下文长的产品给足预算
        parsed = _parse_json_text(content)
        output = {
            "status": "success",
            "forecast": parsed.get("forecast"),
            "factors": parsed.get("factors", {}),
            "conclusion": parsed.get("conclusion"),
            "suggested_qty": parsed.get("suggested_qty"),
            "reason": parsed.get("reason"),
            "risks": parsed.get("risks", []),
            "confidence": parsed.get("confidence"),
        }
        evaluation_id = await _save_evaluation(
            session, asin, eval_type, input_snapshot, output,
            settings.DEEPSEEK_MODEL, "success", int((time.time() - started) * 1000),
            calculation_id=resolved_calculation_id,
        )
        if eval_ref is not None:
            eval_ref["id"] = evaluation_id
        output["asin"] = asin
        output["model"] = settings.DEEPSEEK_MODEL
        return output
    except Exception as e:
        logger.warning(f"[{asin}] DeepSeek 评估失败，回退规则原因: {e}")
        fallback = {
            "status": "fallback",
            "asin": asin,
            "forecast": None,
            "conclusion": latest.purchase_level if latest else None,
            "suggested_qty": latest.suggested_qty if latest else None,
            "reason": _fallback_reason(latest, cost_table) if latest else "无历史数据",
            "risks": [],
            "confidence": "低",
            "error": str(e),
        }
        evaluation_id = await _save_evaluation(
            session, asin, eval_type, input_snapshot, fallback,
            settings.DEEPSEEK_MODEL, "failed", int((time.time() - started) * 1000), str(e),
            calculation_id=resolved_calculation_id,
        )
        if eval_ref is not None:
            eval_ref["id"] = evaluation_id
        return fallback


async def generate_daily_report_ai(summary: dict, session: AsyncSession) -> dict:
    """生成采购日报 AI 总结：整体总结 + 每条重点提醒的全面分析"""
    started = time.time()
    alerts = [
        {
            "asin": a.get("asin"),
            "产品名": a.get("product_name"),
            "负责人": a.get("operator"),
            "级别": a.get("purchase_level"),
            "提醒类型": a.get("alert_type"),
            "提醒原因": a.get("alert_reason") or a.get("purchase_trigger"),
            "评分": a.get("purchase_score"),
            "建议数量": a.get("suggested_qty"),
            "库存天数": a.get("inventory_days"),
            "基础信息利润率": _fmt_percent(a.get("profit_rate")),
            "原因": a.get("ai_analysis") or a.get("purchase_trigger"),
        }
        for a in summary.get("top_alerts", [])[:10]
    ]
    # 断货风险明细（重点提醒中已识别的风险项，供 AI 写入总结）
    stockout_details = [
        {
            "asin": a.get("asin"),
            "产品名": a.get("product_name"),
            "负责人": a.get("operator"),
            "库存天数": a.get("inventory_days"),
            "提醒原因": a.get("alert_reason"),
        }
        for a in summary.get("top_alerts", [])
        if a.get("alert_type") == "断货风险"
    ]
    input_snapshot = {
        "日期": summary.get("calc_date"),
        "总产品数": summary.get("total_asins"),
        "立即采购": summary.get("immediate_count"),
        "观察": summary.get("observe_count"),
        "暂停": summary.get("pause_count"),
        "断货风险数量": summary.get("stockout_count", 0),
        "暂停产品中断货风险数量": summary.get("pause_stockout_count", 0),
        "老品季节性提前加订": summary.get("advance_add_summary", {}),
        "成本表三渠道盈利": {
            "海运盈利产品数": summary.get("cost_summary", {}).get("sea", 0),
            "空派盈利产品数": summary.get("cost_summary", {}).get("air", 0),
            "快递盈利产品数": summary.get("cost_summary", {}).get("express", 0),
            "三渠道全亏产品数": summary.get("cost_summary", {}).get("all_loss", 0),
        },
        "断货风险明细": stockout_details,
        "重点提醒": alerts,
    }
    system = (
        "你是亚马逊补货决策日报分析师。基于当天数据生成日报分析。"
        "注意：断货风险数量大于0时，总结中必须明确指出风险存在，绝不能写\"库存状况良好\"或\"未发现风险\"；"
        "要给出代表性 ASIN、库存覆盖天数与建议动作（立即补货/复核暂停产品）。"
        "输出 JSON：{\"summary\":\"150-300字整体总结。必须覆盖：①今日扫描产品总数与立即采购/观察/暂停数量，"
        "以及老品季节性提前加订的建议采购/建议观察/数据待核实数量；"
        "②断货风险数量、暂停产品中的风险数量、风险代表ASIN（含库存天数/补货周期）；"
        "③成本表三渠道盈利情况（海运/空派/快递盈利产品数、三渠道全亏产品数，全亏产品需提示终止加订风险）；"
        "④整体库存与销售趋势判断；⑤具体行动建议（哪些需立即补货、哪些暂停产品需复核、哪些需关注销量趋势）。"
        "若断货风险为0且无其他风险，才可写库存状况良好。\","
        "\"alerts\":[{\"asin\":\"B0XXX\",\"analysis\":\"50-100字全面分析（趋势/库存/基础信息利润率/风险）\"}]}"
        "若重点提醒含基础信息利润率，整体总结至少原样引用1个代表性产品的利润率。"
        "每条 analysis 若输入中含【基础信息利润率】，必须原样引用该百分比，不得用成本表毛利率替代。"
    )
    try:
        content = await chat_completion([
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(input_snapshot, ensure_ascii=False)},
        ], max_tokens=100000, timeout=180)  # 日报要覆盖全量+多条 alerts，给足预算避免 reasoning_tokens 吃光正文
        parsed = _parse_json_text(content)
        analysis_map = {a.get("asin"): a.get("analysis") for a in parsed.get("alerts", [])}
        enriched = dict(summary)
        enriched["ai_summary"] = parsed.get("summary", "")
        for alert in enriched.get("top_alerts", []):
            if alert.get("asin") in analysis_map:
                alert["ai_analysis"] = analysis_map[alert["asin"]]
        await _save_evaluation(session, "__daily__", "daily_report", input_snapshot, parsed,
                               settings.DEEPSEEK_MODEL, "success", int((time.time() - started) * 1000))
        # 每条重点提醒的分析按 ASIN 落库，供日报页/详情页读取
        for asin, analysis in analysis_map.items():
            if asin and analysis:
                session.add(AiEvaluation(
                    asin=asin,
                    calc_date=date.today(),
                    eval_type="daily_alert",
                    input_data=json.dumps({"source": "daily_report"}, ensure_ascii=False),
                    output_data=json.dumps({"reason": analysis}, ensure_ascii=False),
                    model=settings.DEEPSEEK_MODEL,
                    status="success",
                ))
        await session.commit()
        return enriched
    except Exception as e:
        logger.warning(f"DeepSeek 日报生成失败，回退规则日报: {e}")
        await _save_evaluation(session, "__daily__", "daily_report", input_snapshot, {"error": str(e)},
                               settings.DEEPSEEK_MODEL, "failed", int((time.time() - started) * 1000), str(e))
        return dict(summary)


async def generate_plan_report_ai(
    summary: dict,
    session: AsyncSession,
    *,
    plan_id: int,
    plan_name: str,
    adopted_history: list[dict] | None = None,
) -> dict:
    """生成方案分析的 AI 总结，并把历史已采纳报告的结论作为联合分析上下文。

    该入口不写全局日报 `__daily__`，避免自定义方案覆盖任务大厅的统一采购日报。
    """
    started = time.time()
    alerts = [
        {
            "asin": a.get("asin"),
            "产品名": a.get("product_name"),
            "负责人": a.get("primary_operator") or a.get("operator"),
            "级别": a.get("purchase_level"),
            "提醒类型": a.get("alert_type"),
            "提醒原因": a.get("alert_reason") or a.get("purchase_trigger"),
            "评分": a.get("purchase_score"),
            "建议数量": a.get("suggested_qty"),
            "库存天数": a.get("inventory_days"),
            "基础信息利润率": _fmt_percent(a.get("profit_rate")),
        }
        for a in summary.get("top_alerts", [])[:12]
    ]
    input_snapshot = {
        "方案": plan_name,
        "分析日期": summary.get("calc_date"),
        "方案ASIN数": summary.get("total_asins"),
        "已有结果数": summary.get("result_count"),
        "立即采购": summary.get("immediate_count"),
        "观察": summary.get("observe_count"),
        "暂停": summary.get("pause_count"),
        "断货风险": summary.get("stockout_count"),
        "库存积压": summary.get("overstock_count"),
        "重点提醒": alerts,
        "历史已采纳方案结论": adopted_history or [],
    }
    system = (
        "你是跨境电商补货方案联合分析师。请仅基于输入方案中的 ASIN 做总结，"
        "并显式参考『历史已采纳方案结论』：如果历史结论与本期数据一致，要说明延续了什么判断；"
        "如果不一致，要说明变化、风险与建议动作。不得把方案外的全局日报数据混入结论。"
        "输出 JSON：{\"summary\":\"200-350字，覆盖方案范围、采购分级、断货/积压风险、"
        "历史采纳结论的延续或修正、下一步行动\","
        "\"alerts\":[{\"asin\":\"B0XXX\",\"analysis\":\"50-100字，含库存/建议量/风险\"}]}。"
        "若断货风险大于 0，不得写库存状况良好。"
    )
    try:
        content = await chat_completion(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(input_snapshot, ensure_ascii=False)},
            ],
            max_tokens=12000,
            timeout=180,
        )
        parsed = _parse_json_text(content)
        enriched = dict(summary)
        enriched["ai_summary"] = str(parsed.get("summary") or "").strip()
        analysis_map = {
            str(a.get("asin") or ""): str(a.get("analysis") or "").strip()
            for a in parsed.get("alerts", [])
            if isinstance(a, dict)
        }
        for alert in enriched.get("top_alerts", []):
            analysis = analysis_map.get(str(alert.get("asin") or ""))
            if analysis:
                alert["ai_analysis"] = analysis
        await _save_evaluation(
            session,
            f"__plan_{plan_id}__",
            "plan_report",
            input_snapshot,
            parsed,
            settings.DEEPSEEK_MODEL,
            "success",
            int((time.time() - started) * 1000),
        )
        return enriched
    except Exception as e:  # noqa: BLE001
        logger.warning("方案 AI 总结生成失败，保留规则总结: %s", e)
        enriched = dict(summary)
        enriched["ai_summary"] = (
            f"方案共 {summary.get('total_asins', 0)} 个 ASIN，已生成 {summary.get('result_count', 0)} 条结果；"
            f"立即采购 {summary.get('immediate_count', 0)}、观察 {summary.get('observe_count', 0)}、"
            f"暂停 {summary.get('pause_count', 0)}，断货风险 {summary.get('stockout_count', 0)}。"
            "AI 总结本次生成失败，请结合重点提醒与全部 ASIN 明细复核。"
        )
        return enriched


_TRANSPORT_METHODS = {"空运", "空派", "海运", "快递"}


def _normalize_date(value, fallback: date) -> date:
    """把模型输出的日期字符串解析为 date，失败返回 fallback"""
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            pass
    return fallback


def _normalize_ai_batches(raw, total_qty: int, *, lead_time: int | None = None,
                          transport_days: dict | None = None) -> list:
    """清洗 AI 返回的批次：限制批次数、数量取整、日期规范化、数量之和对齐总量 X。

    批次数最多5批；丢弃数量≤0或格式非法的批次；下单日期不早于今天，
    到货日期不早于下单日期；各批数量之和与 X 不一致时，把差额补/减到数量最大的一批。
    """
    if not isinstance(raw, list):
        return []
    today = date.today()
    cleaned = []
    for b in raw[:5]:
        if not isinstance(b, dict):
            continue
        try:
            qty = int(b.get("qty") or 0)
        except (TypeError, ValueError):
            qty = 0
        if qty <= 0:
            continue
        order_date = _normalize_date(b.get("order_date"), today)
        if order_date < today:
            order_date = today
        arrival_date = _normalize_date(b.get("arrival_date"), order_date)
        if arrival_date < order_date:
            arrival_date = order_date
        method = (b.get("method") or "").strip()
        if method not in _TRANSPORT_METHODS:
            method = "海运"
        # 到货日必须由系统统一公式覆盖：下单日 + 大货工期 + 运输时效。
        if lead_time is not None and transport_days and method in transport_days:
            try:
                arrival_date = order_date + timedelta(
                    days=int(lead_time) + int(transport_days[method])
                )
            except (TypeError, ValueError):
                pass
        cleaned.append({
            "batch_no": len(cleaned) + 1,
            "qty": qty,
            "order_date": order_date.isoformat(),
            "arrival_date": arrival_date.isoformat(),
            "method": method,
            "reason": (b.get("reason") or "").strip()[:80],
        })
    if not cleaned:
        return []
    total = sum(b["qty"] for b in cleaned)
    if total != total_qty:
        delta = total_qty - total
        target = max(cleaned, key=lambda x: x["qty"])
        if target["qty"] + delta > 0:
            target["qty"] += delta
        else:
            # 差额过大无法微调 → 合并为单批，确保总量一致
            return [{
                "batch_no": 1,
                "qty": total_qty,
                "order_date": cleaned[0]["order_date"],
                "arrival_date": cleaned[0]["arrival_date"],
                "method": cleaned[0]["method"],
                "reason": cleaned[0]["reason"],
            }]
    return cleaned


async def plan_batches_ai(
    asin: str,
    suggested_qty: int,
    context: dict,
    session: AsyncSession,
) -> dict:
    """AI 分批补货规划：补货总量 X 确定后，基于多因素给出分批数量与下单/到货日期。

    context 由调用方组装（产品档案、库存、未来月度预测、运输时效、节日窗口、生命周期等）。
    返回 {"status","source","batches","total_qty","summary","confidence"}；
    status=success 且 batches 非空时调用方采用，否则回退规则版批次规划。
    """
    started = time.time()
    if suggested_qty <= 0:
        return {"status": "skipped", "source": "ai", "batches": [], "total_qty": 0}

    system = (
        "你是亚马逊跨境电商资深补货与供应链计划专家。系统已确定本次补货总量 X（件），"
        "请基于多因素把 X 拆分为若干批次，并为每批给出建议下单日期与预计到货日期。"
        "必须综合考虑：未来月度需求节奏、库存可售天数、补货周期、大货工期、各运输方式的时效与费用、"
        "节日/季节窗口、生命周期阶段、产品是否过季、箱规（各批数量须为箱规整数倍），"
        "以及资金占用与仓储成本。"
        "运输方式选择原则：若输入提供『可在库存耗尽前到货』，必须先从该清单选择；"
        "在该清单内再优先费用较低的方式。仅能赶销售截止但会先断货的方式不得用于补缺口，"
        "并须在 reason 中说明断货区间。"
        "拆批原则：在不造成断货的前提下尽量推迟下单，降低资金占用与仓储压力；"
        "确保每批到货时间能覆盖对应阶段需求，既避免断货，也避免一次性到货造成过度压货。"
        "所有日期必须为 YYYY-MM-DD 格式，下单日期不得早于今天；"
        "到货日期 = 下单日期 + 大货工期 + 该批运输时效，不得遗漏大货工期。"
        "各批次数量之和必须等于 X。批次数由你决定，最多5批。"
        "输出 JSON：{\"batches\":[{\"batch_no\":1,\"qty\":整数,\"order_date\":\"YYYY-MM-DD\","
        "\"arrival_date\":\"YYYY-MM-DD\",\"method\":\"海运|空派|快递\",\"reason\":\"该批拆批与日期依据(40字内)\"}],"
        "\"summary\":\"整体分批思路(80字内)\",\"confidence\":\"高|中|低\"}"
    )
    user = json.dumps(context, ensure_ascii=False, default=str)
    input_snapshot = {"system": system, "user": user, "suggested_qty": suggested_qty}
    try:
        content = await chat_completion([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ], max_tokens=100000, timeout=180)  # 拆批上下文长、推理量大，给足预算避免 reasoning_tokens 吃光正文
        parsed = _parse_json_text(content)
        mode_days = {
            str(m.get("方式")): m.get("时效(天)")
            for m in (context.get("运输方式可选") or [])
            if isinstance(m, dict) and m.get("方式")
        }
        # “空运”是历史别名，与“空派”共用同一天数。
        if "空派" in mode_days:
            mode_days["空运"] = mode_days["空派"]
        batches = _normalize_ai_batches(
            parsed.get("batches"),
            suggested_qty,
            lead_time=context.get("大货工期(天)"),
            transport_days=mode_days,
        )
        if not batches:
            raise ValueError("AI 未返回有效批次")
        output = {
            "status": "success",
            "source": "ai",
            "batches": batches,
            "total_qty": sum(b["qty"] for b in batches),
            "summary": parsed.get("summary"),
            "confidence": parsed.get("confidence"),
        }
        await _save_evaluation(session, asin, "batch_plan", input_snapshot, output,
                               settings.DEEPSEEK_MODEL, "success", int((time.time() - started) * 1000))
        return output
    except Exception as e:
        err = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        logger.warning(f"[{asin}] AI 分批补货规划失败，回退规则批次: {err}")
        fallback = {"status": "failed", "source": "ai", "batches": [], "error": err}
        await _save_evaluation(session, asin, "batch_plan", input_snapshot, fallback,
                               settings.DEEPSEEK_MODEL, "failed", int((time.time() - started) * 1000), err)
        return fallback


def _num(val):
    """安全转 float，失败/None 返回 None（保留"无该数据"语义）。"""
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


async def evaluate_new_product_profit_space(
    product: Product,
    session: AsyncSession,
    cost_table: dict | None = None,
    inventory_days: int | None = None,
) -> dict | None:
    """新品「利润空间」DeepSeek 综合评分（**已停用**：2026-10-10 起新品改用四维评分
    `calc_new_product_score_4d`，本函数保留仅供历史数据/手动排查，新流程不再调用）

    （历史口径）**替换**原 毛利率×100 线性口径，作为新品利润空间唯一分数

    参与评分的 5 个条件：
      C1 广告健康度（硬性 + 趋势）：整体 ACOS ≤ 55% 才通过（硬性指标）；趋势用 profit_report_stats
         近30天 ads_cost/sales_amount 逐日现算 ACOS 序列判断向好/持平/恶化。
      C2 Listing 质量：产品评分 stars、评论数 reviews_num。
      C3 毛利/毛利率：领星经营利润报表（gross_rate / gross_profit / roi）。
      C4 成本表 Profit（P0）：各运输渠道是否有盈利渠道。
      C5 剩余售卖天数（P1）：库存可售天数 inventory_days。
    分项合成权重：C1 30% / C2 15% / C3 20% / C4 25% / C5 10%。

    硬性否决（veto=true，profit_score 直接归 0）：
      · C1：整体 ACOS > 55%
      · C4：成本表无任何盈利渠道
      · C5：剩余售卖天数 ≤ 14 天

    返回 {"status","profit_score","veto","veto_reason","sub_scores","factors","reason","confidence"}；
    未启用 AI / 调用失败 → 返回 None（调用方按 0 计，不回退线性公式；函数内不做旧公式兜底）。
    """
    asin = getattr(product, "asin", "") or ""
    if not ai_enabled():
        logger.info(f"[{asin}] 新品利润空间 AI 评分跳过：未启用 DeepSeek")
        return None

    # ── C1 广告：整体 ACOS（产品档案）+ 近30天日 ACOS 序列（趋势） ──
    acos_30d = _num(getattr(product, "acos_30d", None))
    series: list[dict] = []
    try:
        rows = (await session.execute(
            select(ProfitReportStat.stat_date, ProfitReportStat.ads_cost, ProfitReportStat.sales_amount)
            .where(
                ProfitReportStat.asin == asin,
                ProfitReportStat.stat_date >= date.today() - timedelta(days=30),
            )
            .order_by(ProfitReportStat.stat_date)
        )).all()
        for d, ads, sales in rows:
            ads_v, sales_v = _num(ads), _num(sales)
            if ads_v is not None and sales_v and sales_v > 0:
                series.append({"日期": d.isoformat(), "ACOS": round(ads_v / sales_v, 4)})
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[{asin}] 新品利润空间评分：ACOS 趋势读取失败: {e}")

    # ── C3 毛利：经营利润报表最新一行 ──
    latest = None
    try:
        latest = (await session.execute(
            select(ProfitReportStat)
            .where(ProfitReportStat.asin == asin)
            .order_by(ProfitReportStat.stat_date.desc())
            .limit(1)
        )).scalar_one_or_none()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[{asin}] 新品利润空间评分：利润报表读取失败: {e}")

    # ── C4 成本表 Profit ──
    ct = cost_table or {}
    channels = ct.get("channels") or {}
    channel_profits = {m: (c or {}).get("profit") for m, c in channels.items()}
    profitable_modes = ct.get("profitable_modes") or [m for m, p in channel_profits.items() if (_num(p) or 0) > 0]

    input_data = {
        "asin": asin,
        "产品名": getattr(product, "product_name", None),
        "C1_广告": {"整体ACOS_30d": acos_30d, "近30天日ACOS序列": series},
        "C2_Listing": {"评分": _num(getattr(product, "stars", None)),
                       "评论数": getattr(product, "reviews_num", None)},
        "C3_毛利": {
            "毛利率": _num(getattr(latest, "gross_rate", None)) if latest else None,
            "毛利额": _num(getattr(latest, "gross_profit", None)) if latest else None,
            "ROI": _num(getattr(latest, "roi", None)) if latest else None,
            "销售额": _num(getattr(latest, "sales_amount", None)) if latest else None,
            "统计日期": latest.stat_date.isoformat() if latest and latest.stat_date else None,
        },
        "C4_成本表Profit": {"各渠道Profit": channel_profits, "有盈利渠道": profitable_modes},
        "C5_剩余售卖天数": {"inventory_days": inventory_days},
    }

    system = (
        "你是亚马逊跨境电商资深补货顾问，负责对【新品】的「利润空间」做综合评分（0~100）。"
        "【唯一任务】只输出新品的利润空间评分与分项依据，不做销量预测、不给补货数量。"
        "【评分条件】（必须全部覆盖，逐项给出依据）"
        "C1 广告健康度（硬性门槛 + 趋势）：硬性——整体ACOS ≤ 55% 才通过，> 55% 该项判 0 分并在 veto=true 标注“ACOS超55%硬性不达标”；"
        "缺 ACOS 数据时按“达标放行”处理并在 reason 注明“ACOS数据缺失”。"
        "趋势——用「近30天日ACOS序列」判断：连续下降=向好(同档 +10)，平稳=中性，连续上升=恶化(同档 -10)，封顶[0,100]。"
        "取值档位（通过硬性门槛后）：ACOS ≤20%→100；≤30%→85；≤40%→70；≤55%→50；>55%→0。"
        "C2 Listing质量：结合「评分」与「评论数」。规则参考：评分≥4.3 且 评论数≥100→90~100；4.0~4.3→60~85；"
        "3.5~4.0 或 评论数<20→30~60；<3.5→0~30。"
        "C3 毛利/毛利率：以「毛利率」为主，「毛利额」「ROI」为辅。规则参考：≥30%→100；≥25%→85；≥20%→70；"
        "≥15%→50；≥10%→30；(0,10%)→15；≤0→0。"
        "C4 成本表Profit（P0）：以「各渠道Profit」为准，判断是否存在至少一个有利润渠道。"
        "有盈利渠道→≥60（按盈利幅度给分）；全部渠道 Profit ≤ 0 → 0 分并 veto=true 标注“成本表P0无盈利渠道”。"
        "C5 剩余售卖天数（P1）：≤14 天→0 分并 veto=true 标注“剩余售卖天数不足14天，终止加订”；"
        "14~30 天→30~50；30~60 天→50~75；>60 天→75~100。"
        "【重要常识】新品在“加订”阶段通常还不赚钱（C3 毛利率偏低甚至为负）是正常现象，不得因此直接判死；"
        "应以 C4 成本表是否有盈利渠道、C1 广告是否在改善、C5 剩余售卖天数是否足够为主判断，C3 只作“盈利潜力”参考。"
        "【合成权重】C1 30% / C2 15% / C3 20% / C4 25% / C5 10%，加权求和得 profit_score(0~100 整数)。"
        "【否决优先】C1/C4/C5 任一触发否决时，veto=true 且 profit_score=0（即使其他项很高）。"
        "【数字忠实性硬约束】文本中出现的数字必须逐字取自输入 JSON 对应字段，禁止估算/换算/臆造；缺失写“无该数据”。"
        "请输出 JSON，格式："
        '{"profit_score":0~100整数,"veto":true/false,"veto_reason":"触发否决的原因(无则 null)",'
        '"sub_scores":{"C1_广告":整数,"C2_Listing":整数,"C3_毛利":整数,"C4_成本表":整数,"C5_剩余售卖天数":整数},'
        '"factors":{"广告ACOS":"...","Listing":"...","毛利/成本":"...","剩余售卖天数":"..."},'
        '"reason":"100-180字综合分析，说明各条件权衡与最终评分依据","confidence":"高|中|低"}'
    )
    user = json.dumps(input_data, ensure_ascii=False, default=str)
    input_snapshot = {"system": system, "user": user}
    started = time.time()
    try:
        content = await chat_completion([
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ], max_tokens=4000, timeout=120)
        parsed = _parse_json_text(content)
        score = _num(parsed.get("profit_score"))
        if score is None:
            raise ValueError(f"AI 返回的 profit_score 非法: {parsed.get('profit_score')!r}")
        score = min(100, max(0, int(round(score))))
        veto = bool(parsed.get("veto"))
        if veto:
            score = 0
        output = {
            "status": "success",
            "profit_score": score,
            "veto": veto,
            "veto_reason": parsed.get("veto_reason"),
            "sub_scores": parsed.get("sub_scores") or {},
            "factors": parsed.get("factors") or {},
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
        }
        await _save_evaluation(session, asin, "new_product_profit_space", input_snapshot, output,
                               settings.DEEPSEEK_MODEL, "success", int((time.time() - started) * 1000))
        return output
    except Exception as e:
        err = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        logger.warning(f"[{asin}] 新品利润空间 AI 评分失败（不回退线性公式，按0计）: {err}")
        await _save_evaluation(session, asin, "new_product_profit_space", input_snapshot,
                               {"status": "failed", "error": err},
                               settings.DEEPSEEK_MODEL, "failed", int((time.time() - started) * 1000), err)
        return None


def _advance_add_fallback_analysis(payload: dict) -> str:
    decision = payload.get("decision") or {}
    history = payload.get("history") or {}
    inventory = payload.get("inventory") or {}
    quantity = payload.get("quantity") or {}
    title = decision.get("title") or "老品季节性提前加订"
    profit = _fmt_percent(history.get("profit_rate")) or "无数据"
    sales = history.get("sales")
    acos = _fmt_percent(history.get("acos")) or "无数据"
    current_inventory = inventory.get("current_inventory")
    final_qty = quantity.get("final_add_qty")
    first_batch_completed = quantity.get("first_batch_completed_by_in_transit")
    if decision.get("key") == "purchase":
        if first_batch_completed:
            qty_text = (
                f"其中在途已有{inventory.get('in_transit_total')}套，代表首批加订已经发生，"
                "最终建议量按0套处理。"
            )
        else:
            qty_text = (
                f"扣除当前可用库存后的最终建议数量为{final_qty}套。"
                if final_qty is not None
                else "关键库存或箱规数据不足，暂不输出最终采购数量。"
            )
        return (
            f"{title}：上一个周期总销量{sales if sales is not None else '无数据'}，"
            f"总利润率{profit}，严格大于15%。广告ACOS为{acos}。"
            f"当前可用库存（FBA可售+FBA预留+FBA在途+待调仓+本地库存+采购待到货）为"
            f"{current_inventory if current_inventory is not None else '无数据'}。"
            f"{qty_text}在途库存已计入当前可用库存，不重复扣减。"
        )
    transit_text = (
        f"其中在途已有{inventory.get('in_transit_total')}套，首批加订已完成，最终建议量按0套处理。"
        if first_batch_completed
        else ""
    )
    return (
        f"{title}：上一个周期总销量{sales if sales is not None else '无数据'}，"
        f"总利润率{profit}，处于0%至15%区间，不满足自动加订条件。"
        f"广告ACOS为{acos}。当前可用库存（FBA可售+FBA预留+FBA在途+待调仓+本地库存+采购待到货）为"
        f"{current_inventory if current_inventory is not None else '无数据'}。"
        f"{transit_text}"
        "建议运营结合后续广告表现、Listing质量和实际备货计划谨慎评估。"
    )


async def generate_old_product_advance_add_ai(
    asin: str,
    payload: dict,
    session: AsyncSession,
    evaluation_date: date | None = None,
    commit: bool = True,
) -> dict:
    """为独立的老品提前加订结果生成解释，不得修改规则结论和数量。"""
    started = time.time()
    evaluation_date = evaluation_date or date.today()
    decision = payload.get("decision") or {}
    history = payload.get("history") or {}
    inventory = payload.get("inventory") or {}
    quantity = payload.get("quantity") or {}
    data_issues = payload.get("data_issues") or []
    source_details = payload.get("source_details") or {}
    title = decision.get("title") or ""
    input_data = {
        "规则结论": {
            "栏目名称": title,
            "决策键": decision.get("key"),
            "是否展示": decision.get("visible"),
            "禁止修改": True,
        },
        "产品": {
            "ASIN": asin,
            "品名": payload.get("product_name"),
            "预计开售日期": payload.get("listing_date"),
            "距开售天数": payload.get("days_until_listing"),
            "节日": payload.get("festival_name"),
        },
        "上一个周期经营数据": {
            "开始日期": history.get("period_start"),
            "结束日期": history.get("period_end"),
            "总销量": history.get("sales"),
            "总利润率": history.get("profit_rate"),
            "广告总花费": history.get("ad_spend"),
            "广告归因销售额": history.get("ad_sales"),
            "总ACOS": history.get("acos"),
            "覆盖月份": history.get("month_keys"),
        },
        "当前Listing": {"评分": payload.get("listing_rating")},
        "库存": {
            "FBA可售": inventory.get("fba_available"),
            "FBA预留": inventory.get("fba_reserved"),
            "FBA在途": inventory.get("fba_inbound"),
            "待调仓": inventory.get("fba_fc_transfers"),
            "本地仓库": inventory.get("local_stock"),
            "公式扣减库存": inventory.get("current_inventory"),
            "采购待到货": inventory.get("purchase_on_order"),
            "其中在途合计": inventory.get("in_transit_total"),
        },
        "加订数量": {
            "单箱数量": quantity.get("box_quantity"),
            "基础加订量": quantity.get("base_add_qty"),
            "首批建议加订数量": quantity.get("first_add_qty"),
            "最终建议第一批采购数量": quantity.get("final_add_qty"),
            "首批是否已由在途完成": quantity.get("first_batch_completed_by_in_transit"),
        },
        "数据问题": data_issues,
        "数据来源": source_details,
    }
    system = (
        "你是亚马逊跨境电商资深补货顾问，只解释系统已经完成的“老品季节性提前加订”规则结果。"
        f"本次栏目名称固定为「{title}」，系统决策键固定为「{decision.get('key')}」，"
        "建议数量固定为输入JSON中的数值。"
        "严禁把“建议观察”改成“建议采购”，严禁建议负利润产品加订，"
        "严禁修改首批建议加订量或最终建议第一批采购数量。"
        "唯一分类标准是输入中的上一完整生命周期总利润率：>15%为建议采购，0%至15%为建议观察。"
        "广告ACOS只用于解释，不得据此改变分类；Listing评分低于4.3只提示优化，不得改变分类。"
        "当前可用库存已包含FBA在途和采购待到货，不得在最终数量中重复扣减。"
        "其中在途大于0代表首批加订已经发生，最终建议量固定为0，不得改动。"
        "数据缺失时明确说明缺失项，不得臆造数字。"
        "输出JSON："
        '{"analysis":"100-220字中文解释，覆盖利润门槛、广告、Listing、库存、数量和风险",'
        '"risks":["0-5条具体风险或人工复核项"],"confidence":"高|中|低"}'
    )
    input_snapshot = {"system": system, "user": json.dumps(input_data, ensure_ascii=False, default=str)}
    if not ai_enabled():
        output = {
            "status": "fallback",
            "analysis": _advance_add_fallback_analysis(payload),
            "risks": data_issues,
            "confidence": "高",
            "model": None,
        }
        evaluation_id = await _save_evaluation(
            session, asin, "old_product_advance_add", input_snapshot, output,
            "", "failed", 0, "AI未启用",
            calc_date=evaluation_date,
            commit=commit,
        )
        output["evaluation_id"] = evaluation_id
        return output

    try:
        content = await chat_completion([
            {"role": "system", "content": system},
            {"role": "user", "content": input_snapshot["user"]},
        ], temperature=0.2, max_tokens=2500, timeout=120)
        parsed = _parse_json_text(content)
        analysis = str(parsed.get("analysis") or "").strip()
        if not analysis:
            raise ValueError("AI未返回analysis")
        risks = parsed.get("risks")
        output = {
            "status": "success",
            "analysis": analysis,
            "risks": [str(item)[:300] for item in (risks or []) if item][:5],
            "confidence": str(parsed.get("confidence") or "中")[:10],
            "model": settings.DEEPSEEK_MODEL,
        }
        evaluation_id = await _save_evaluation(
            session, asin, "old_product_advance_add", input_snapshot, output,
            settings.DEEPSEEK_MODEL, "success", int((time.time() - started) * 1000),
            calc_date=evaluation_date,
            commit=commit,
        )
        output["evaluation_id"] = evaluation_id
        return output
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        logger.warning("[%s] 老品提前加订AI分析失败，使用规则说明: %s", asin, err)
        output = {
            "status": "fallback",
            "analysis": _advance_add_fallback_analysis(payload),
            "risks": data_issues,
            "confidence": "高",
            "model": settings.DEEPSEEK_MODEL,
            "error": err,
        }
        evaluation_id = await _save_evaluation(
            session, asin, "old_product_advance_add", input_snapshot, output,
            settings.DEEPSEEK_MODEL, "failed", int((time.time() - started) * 1000), err,
            calc_date=evaluation_date,
            commit=commit,
        )
        output["evaluation_id"] = evaluation_id
        return output
