"""批量经营利润结果的确定性汇总（不依赖模型心算）。"""
from __future__ import annotations


def aggregate(items: list[dict]) -> dict:
    gross = 0.0
    sales = 0.0
    units = 0
    asins = set()
    months = set()
    for item in items:
        try:
            gross += float(item.get("gross_profit") or 0)
        except (TypeError, ValueError):
            pass
        try:
            sales += float(item.get("sales_amount") or 0)
        except (TypeError, ValueError):
            pass
        try:
            units += int(item.get("units") or 0)
        except (TypeError, ValueError):
            pass
        if item.get("asin"):
            asins.add(str(item["asin"]).upper())
        if item.get("month"):
            months.add(str(item["month"]))
    margin_pct = round(gross / sales * 100, 2) if sales else None
    return {
        "gross_profit": round(gross, 2),
        "sales_amount": round(sales, 2),
        "units": units,
        "blended_margin_pct": margin_pct,
        "asins_with_data": len(asins),
        "months": sorted(months),
    }


def format_batch(
    asins_requested: list[str],
    items: list[dict],
    errors: list[str],
    start_date: str,
    end_date: str,
    currency: str,
    monthly: bool,
) -> tuple[str, dict]:
    """先输出汇总（保证不被明细截断），再输出明细和缺失项。"""
    agg = aggregate(items)
    requested = len(dict.fromkeys(a.upper() for a in asins_requested))
    margin = (
        f"{agg['blended_margin_pct']:.2f}%"
        if agg["blended_margin_pct"] is not None
        else "—（无销售额）"
    )
    lines = [
        (
            f"【批量毛利汇总】请求 {requested} 个 ASIN，"
            f"{start_date} 至 {end_date}，{currency}"
            + ("，按月" if monthly else "")
        ),
        (
            f"有数据 ASIN {agg['asins_with_data']} 个；"
            f"无数据/失败 {max(0, requested - agg['asins_with_data'])} 个"
        ),
        (
            f"合计毛利润 {agg['gross_profit']:.2f}；"
            f"合计销售额 {agg['sales_amount']:.2f}；"
            f"合计销量 {agg['units']}；"
            f"综合毛利率 {margin}"
        ),
        "综合毛利率 = 合计毛利润 ÷ 合计销售额，不是各行毛利率的简单平均",
    ]
    if agg["months"]:
        lines.append("覆盖月份：" + "、".join(agg["months"]))
    if errors:
        lines.append("【缺失/失败】")
        for err in errors[:30]:
            lines.append(f"- {err}")
    return "\n".join(lines), agg
