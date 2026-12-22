"""利润率在分析报告/AI 报告中的展示口径回归测试。"""

from app.api.v1.calculation import _format_private_report, _format_private_report_card
from app.services.ai_eval import _fmt_percent


def test_fmt_percent_keeps_one_decimal():
    assert _fmt_percent(0.328) == "32.8%"
    assert _fmt_percent(-0.0512) == "-5.1%"
    assert _fmt_percent(None) is None
    assert _fmt_percent("bad") is None


def test_private_report_contains_base_profit_rate():
    """私发分析报告：基础信息利润率必须按一位小数出现，AI 段也带同一口径。"""
    text = _format_private_report({
        "asin": "B0TEST0001",
        "product_name": "测试产品",
        "calc_date": "2026-10-20",
        "life_cycle": "热卖期",
        "profit_rate": 0.328,
        "purchase_trigger": "需要采购",
        "purchase_level": "立即采购",
        "purchase_score": 88,
        "suggested_qty": 120,
        "available_stock": 30,
        "forecast_total": 300,
        "inventory_days": 12,
        "replenishment_cycle": 30,
        "urgency_score": 90,
        "score_detail": {},
        "ai_analysis": {
            "conclusion": "建议采购",
            "suggested_qty": 120,
            "factors": {"利润率": "基础信息利润率32.8%"},
            "reason": "基础信息利润率32.8%，库存覆盖不足，建议采购。",
        },
    })

    assert "基础信息利润率: 32.8%" in text
    assert "32.8%" in text


def test_private_card_contains_advance_add_section():
    card = _format_private_report_card({
        "asin": "B0ADV0001",
        "product_name": "提前加订产品",
        "calc_date": "2026-12-02",
        "life_cycle": "启动期",
        "profit_rate": 0.2,
        "purchase_trigger": "需要采购",
        "purchase_level": "立即采购",
        "purchase_score": 88,
        "suggested_qty": 120,
        "available_stock": 30,
        "forecast_total": 300,
        "inventory_days": 12,
        "replenishment_cycle": 30,
        "urgency_score": 90,
        "score_detail": {},
        "old_product_advance_add": {
            "decision": {"key": "purchase", "label": "建议采购", "visible": True},
            "festival_name": "情人节",
            "listing_date": "2027-01-20",
            "days_until_listing": 49,
            "history": {"sales": 300, "profit_rate": 0.22, "acos": 0.18},
            "inventory": {"current_inventory": 80, "in_transit_total": 40},
            "quantity": {
                "base_add_qty": 300,
                "first_add_qty": 300,
                "final_add_qty": 220,
                "box_quantity": 50,
            },
            "data_issues": [],
            "ai": {"analysis": "利润率超过15%，建议采购。"},
        },
    })

    flat = str(card)
    assert card["header"]["template"] == "orange"
    assert "老品提前加订" in flat
    assert "建议采购" in flat
    assert "最终 220" in flat
    assert "利润率超过15%" in flat
