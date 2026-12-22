"""运输可达渠道毛利率低于 8% 的硬门槛回归测试。"""

from datetime import date
from types import SimpleNamespace

from app.services import new_product_policy as np
from app.services.special_order_rules import (
    apply_reachable_margin_gate,
    check_reachable_margin_gate,
    reachable_transport_mode,
)


def _cost_table(*, sea: float, air: float, express: float) -> dict:
    channels = {}
    for mode, label, margin in (
        ("sea", "海运", sea),
        ("air", "空派", air),
        ("express", "快递", express),
    ):
        channels[mode] = {
            "label": label,
            "profit": round(margin * 20, 2),
            "margin": margin,
            "profitable": margin > 0,
        }
    return {
        "price": 20,
        "unit_cost": 2,
        "fba_fee": 1,
        "referral_fee": 3,
        "channels": channels,
        "profitable_modes": [m for m, c in channels.items() if c["profitable"]],
        "all_profitable": any(c["profitable"] for c in channels.values()),
    }


class _P:
    asin = "B0MARGIN"
    price = "20"
    listing_price = "20"
    cost_price = "8"
    box_quantity = 1
    fba_fee = "1"
    referral_fee = "3"
    product_type = "长期产品"
    festival = None
    profit_rate = None


def test_recommended_reachable_channel_is_used():
    window = {
        "can_purchase": True,
        "recommended_transport": "空派",
        "channel_status": {
            "sea": {"can_arrive": False},
            "air": {"can_arrive": True},
            "express": {"can_arrive": True},
        },
    }
    assert reachable_transport_mode(window) == "air"


def test_channel_that_arrives_after_stockout_is_not_used_for_margin_gate():
    """海运能赶上节日但57天晚于37天库存，硬门槛必须按可衔接的空派判断。"""
    window = {
        "can_purchase": True,
        "recommended_transport": "海运",
        "channel_status": {
            "sea": {"can_arrive": True, "cycle_days": 57},
            "air": {"can_arrive": True, "cycle_days": 29},
            "express": {"can_arrive": True, "cycle_days": 23},
        },
    }
    assert reachable_transport_mode(window, inventory_days=37) == "air"


def test_air_margin_below_8pct_forces_score_zero_and_termination():
    table = _cost_table(sea=0.164, air=0.068, express=0.043)
    scoring = {
        "purchase_score": 92,
        "purchase_level": "立即采购",
        "score_detail": {"transport_score": {"value": 60}},
    }

    gate = apply_reachable_margin_gate(scoring, table, "空派")

    assert gate is not None
    assert gate["margin"] == 0.068
    assert scoring["calculated_purchase_score"] == 92
    assert scoring["purchase_score"] == 0
    assert scoring["purchase_level"] == "终止"
    assert scoring["score_detail"]["运输可达毛利率闸门"]["final_score"] == 0


def test_exactly_8pct_passes_and_missing_margin_is_not_false_blocked():
    table = _cost_table(sea=0.08, air=0.068, express=0.043)
    assert check_reachable_margin_gate(table, "海运") is None
    assert check_reachable_margin_gate({}, "空派") is None
    assert check_reachable_margin_gate(table, None) is None


def test_new_product_decision_returns_zero_total_and_zero_qty(monkeypatch):
    table = _cost_table(sea=0.079, air=0.06, express=0.04)
    monkeypatch.setattr(np, "calc_cost_table", lambda product, cfg=None: table)

    decision = np.new_product_decision(
        _P(),
        [6, 7, 8],
        0.30,
        100,
        1.0,
        "热卖期",
        None,
        False,
        12,
        current_date=date(2026, 10, 22),
        gross_rate=0.12,
    )

    assert decision["level"] == "终止"
    assert decision["suggested_qty"] == 0
    assert decision["score_4d"]["total"] == 0
    assert decision["score_4d"]["calculated_total"] > 0
    assert decision["score_4d"]["gate"]["transport_mode"] == "sea"
    assert "毛利率=7.9% < 8%" in decision["reason"]
