"""普通分析建议采购数量的口径测试。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.services.calc.suggest import _calc_suggested_qty_v2


def _festival_inventory(remaining):
    return {
        "available_stock": 1530,
        "recent_3_days_avg": 39.5,
        "average_thirty_volume": 26.9,
        "thirty_volume": 807,
        "replenishment_cycle": 60,
        "festival_window": {
            "window_estimate": 1583,
            "remaining": remaining,
        },
    }


def _festival_product():
    return SimpleNamespace(
        asin="B075RPYNJF",
        festival="冬季类",
        box_quantity=75,
        min_order_qty=None,
    )


@pytest.mark.asyncio
async def test_festival_window_is_authoritative_for_suggested_qty():
    """节日窗口剩余53件应按箱规得到75，不能串入周期需求得到900。"""
    inventory = _festival_inventory(53)
    forecast = {
        "forecast_total": 1583,
        "forecast_months": [
            {"month": "2026-12", "forecast_qty": 732},
            {"month": "2027-01", "forecast_qty": 851},
        ],
    }

    qty, note = await _calc_suggested_qty_v2(
        forecast, inventory, _festival_product(), 20, "增长期", AsyncMock()
    )

    assert qty == 75
    assert "采用节日窗口口径" in note
    assert "剩余需求53" in note
    assert inventory["quantity_basis"] == "festival_window"
    assert inventory["festival_window_suggested_qty"] == 75


@pytest.mark.asyncio
async def test_covered_festival_window_suggests_zero():
    """窗口已由可用库存覆盖时，建议量归零。"""
    inventory = _festival_inventory(0)

    qty, note = await _calc_suggested_qty_v2(
        {"forecast_total": 1583, "forecast_months": []},
        inventory,
        _festival_product(),
        20,
        "增长期",
        AsyncMock(),
    )

    assert qty == 0
    assert "已由可用库存覆盖" in note
    assert inventory["quantity_basis"] == "festival_window"
