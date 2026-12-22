"""计算结果数据版本与过期标记的回归测试。"""

import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.v1.calculation import _calculation_version_flags


def _row(**overrides):
    values = {
        "asin": "B075RPYNJF",
        "data_version": 446,
        "input_captured_at": datetime(2026, 12, 9, 17, 42, 43, 992300),
        "inventory_snapshot_at": datetime(2026, 12, 9, 17, 42, 44, 61120),
        "input_snapshot_json": json.dumps({
            "product_type": "节日产品",
            "festival": "冬季类",
            "analysis_mode": "festival",
            "active_festival": "冬季类",
            "product_stage": "老品",
            "product_level": "A",
            "life_cycle": "增长期",
            "inventory": {
                "fba_available": 261,
                "fba_reserved": 82,
                "fba_inbound": 450,
                "fc_transfers": 343,
                "local_stock": 0,
                "purchase_on_order": 450,
            },
        }),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _session(revision=446):
    session = AsyncMock()
    session.get.return_value = SimpleNamespace(revision=revision)
    return session


def _product():
    return SimpleNamespace(
        updated_at=datetime(2026, 12, 9, 17, 42, 44, 61120),
        product_type="节日产品",
        festival="冬季类",
        analysis_mode="festival",
        active_festival="冬季类",
        product_stage="老品",
        product_level="A",
        life_cycle="增长期",
        afn_fulfillable_quantity=261,
        afn_reserved_quantity=82,
        afn_inbound_shipped_quantity=450,
        reserved_fc_transfers=343,
        quantity=0,
        purchase_on_order=450,
    )


@pytest.mark.asyncio
async def test_product_update_during_calculation_is_not_false_stale():
    """派生字段在库存读取后写回，不应把刚完成的结果标为过期。"""
    flags = await _calculation_version_flags(_session(), _row(), _product())

    assert flags == {
        "current_data_version": 446,
        "is_stale": False,
        "stale_reason": None,
    }


@pytest.mark.asyncio
async def test_product_input_change_marks_result_stale():
    """计算输入完成后 FBA 预留发生变化，结果应标为过期。"""
    row = _row()
    product = _product()
    product.afn_reserved_quantity = 79
    product.updated_at = row.inventory_snapshot_at + timedelta(seconds=1)

    flags = await _calculation_version_flags(_session(), row, product)

    assert flags["is_stale"] is True
    assert "FBA预留" in flags["stale_reason"]


@pytest.mark.asyncio
async def test_timestamp_only_update_with_same_inventory_is_not_stale():
    """同步只刷新了产品时间戳但库存输入未变时，不应告警。"""
    row = _row()
    product = _product()
    product.updated_at = row.inventory_snapshot_at + timedelta(days=1)

    flags = await _calculation_version_flags(_session(460), row, product)

    assert flags["is_stale"] is False
    assert flags["stale_reason"] is None


@pytest.mark.asyncio
async def test_newer_global_revision_with_same_product_input_is_not_stale():
    """全局版本前进但该产品输入值未变时，不应制造过期告警。"""
    flags = await _calculation_version_flags(_session(447), _row(), _product())

    assert flags["current_data_version"] == 447
    assert flags["is_stale"] is False
    assert flags["stale_reason"] is None


@pytest.mark.asyncio
async def test_legacy_result_without_snapshot_uses_revision_fallback():
    """历史结果没有输入快照时，仍提示其未记录数据版本。"""
    row = _row(data_version=None, input_snapshot_json=None)

    flags = await _calculation_version_flags(_session(), row, _product())

    assert flags["is_stale"] is True
    assert flags["stale_reason"] == "历史结果未记录数据版本"
