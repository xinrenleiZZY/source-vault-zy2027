"""老品销售时间轴与运输利润联合判定回归测试。"""

from datetime import date
from types import SimpleNamespace

from app.services import new_product_policy
from app.services import time_axis as ta
from app.services.calc import inventory as inv_mod
from app.services.calc.flow import _stockout_transport_status
from app.services.calc.score import _calc_score


def _window(*, sea: bool, air: bool, express: bool) -> dict:
    def option(label: str, can_arrive: bool) -> dict:
        return {
            "label": label,
            "latest_purchase_date": "2026-11-09" if can_arrive else "2026-10-12",
            "days_remaining": 20 if can_arrive else -8,
            "can_arrive": can_arrive,
            "note": "",
        }

    return {
        "can_purchase": True,
        "recommended_transport": "空派",
        "latest_purchase_date": "2026-11-09",
        "days_remaining": 20,
        "reason": "海运来不及，空派可赶上",
        "transport_options": {
            "sea": option("海运", sea),
            "air": option("空派", air),
            "express": option("快递", express),
        },
    }


def _cost_table(sea: float, air: float, express: float) -> dict:
    channels = {}
    for mode, label, profit in (
        ("sea", "海运", sea),
        ("air", "空派", air),
        ("express", "快递", express),
    ):
        channels[mode] = {
            "label": label,
            "profit": profit,
            "margin": profit / 19.99,
            "profitable": profit > 0,
        }
    return {
        "channels": channels,
        "profitable_modes": [m for m, c in channels.items() if c["profitable"]],
        "all_profitable": any(c["profitable"] for c in channels.values()),
    }


def _enrich(monkeypatch, window: dict, *, sea: float, air: float, express: float) -> dict:
    monkeypatch.setattr(
        new_product_policy,
        "calc_cost_table",
        lambda _product: _cost_table(sea, air, express),
    )
    return ta.enrich_purchase_window_with_profit(SimpleNamespace(asin="B0TESTOLD"), window)


def test_transport_must_arrive_before_inventory_runs_out():
    """海运能赶节日但晚于库存耗尽，不得作为补货方式。"""
    out = _stockout_transport_status(37, {"sea": 57, "air": 29, "express": 23})
    assert out["可在库存耗尽前到货"] == ["空派(29天)", "快递(23天)"]
    assert out["到货仍会断货"] == ["海运(57天)"]


def test_reachable_loss_channels_have_zero_transport_score(monkeypatch):
    """海运盈利但来不及，空派/快递可达但亏损 → 无可执行渠道，运输项0分。"""
    out = _enrich(monkeypatch, _window(sea=False, air=True, express=True),
                  sea=1.06, air=-4.61, express=-6.85)

    assert out["profitable_modes"] == ["sea"]
    assert set(out["timely_modes"]) == {"air", "express"}
    assert out["executable_modes"] == []
    assert out["transport_score"] == 0
    assert out["has_profitable_timely_channel"] is False
    assert "可达渠道均亏损" in out["reason"]


def test_only_profitable_express_scores_60(monkeypatch):
    """仅快递同时满足时效和利润时，运输可达60分。"""
    out = _enrich(monkeypatch, _window(sea=False, air=False, express=True),
                  sea=1.06, air=-4.61, express=0.5)

    assert out["executable_modes"] == ["express"]
    assert out["executable_transport"] == "快递"
    assert out["transport_score"] == 60


def test_profitable_timely_sea_keeps_100(monkeypatch):
    """海运同时满足时效和利润时，运输可达100分。"""
    out = _enrich(monkeypatch, _window(sea=True, air=True, express=True),
                  sea=1.06, air=0.2, express=0.1)

    assert out["executable_modes"] == ["sea", "air", "express"]
    assert out["executable_transport"] == "海运"
    assert out["transport_score"] == 100


def test_transport_zero_forces_whole_old_product_score_to_zero():
    """老品运输项0分时，即使其他五项很高，整个采购评分也必须为0。"""
    result = _calc_score(
        forecast={"forecast_total": 247},
        inventory={
            "inventory_days": 66,
            "available_stock": 300,
            "thirty_volume": 4,
            "average_thirty_volume": 0.13,
            "recent_3_days_avg": 0.13,
        },
        life_cycle="增长期",
        trigger={"inventory_days": 66, "replenishment_cycle": 57},
        product=SimpleNamespace(profit_rate=0.328),
        purchase_window={
            "transport_score": 0,
            "profitable_modes": ["sea"],
            "timely_modes": ["air", "express"],
        },
        stage_end=date(2026, 12, 25),
        is_new_product=False,
    )

    assert result["purchase_score"] == 0
    assert result["score_detail"]["transport_score"]["value"] == 0
    assert result["score_detail"]["运输可达归零"]["final_score"] == 0
    assert result["score_detail"]["运输可达归零"]["weighted_score"] > 0


def test_all_three_channels_loss_is_direct_termination(monkeypatch):
    """三渠道单件Profit全为负时命中终止加订硬规则。"""
    monkeypatch.setattr(
        inv_mod.new_product_policy,
        "calc_cost_table",
        lambda _product: _cost_table(-1.0, -2.0, -3.0),
    )
    hit = inv_mod._check_hard_rules(
        SimpleNamespace(asin="B0TESTOLD", product_stage="老品"),
        {"inventory_days": 66},
    )

    assert hit is not None
    assert hit["rule"] == "成本表利润全负停止加购"
    assert "三渠道 Profit 均为负" in hit["detail"]
