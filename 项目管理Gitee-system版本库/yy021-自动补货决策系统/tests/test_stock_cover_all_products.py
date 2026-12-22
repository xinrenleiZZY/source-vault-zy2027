# -*- coding: utf-8 -*-
"""全产品库存充足拦截：预测未来销量 ≤ 可用库存时不采购。"""

from types import SimpleNamespace

import pytest

from app.services.calc.inventory import _check_long_term_stock_cover, _check_stock_cover


@pytest.mark.parametrize("product_type", ["长期产品", "节日产品", "主题产品", ""])
def test_stock_cover_applies_to_all_product_types(product_type):
    product = SimpleNamespace(product_type=product_type)
    result = _check_stock_cover(
        {"forecast_total": 667},
        {"available_stock": 872},
        product,
    )

    assert result is not None
    assert result["rule"] == "未来销量未超过可用库存，不采购"
    assert result["product_type"] == (product_type or None)
    assert result["forecast_total"] == 667
    assert result["available_stock"] == 872


def test_stock_cover_blocks_when_forecast_equals_stock():
    result = _check_stock_cover(
        {"forecast_total": 872},
        {"available_stock": 872},
        SimpleNamespace(product_type="节日产品"),
    )
    assert result is not None


def test_stock_cover_allows_purchase_when_forecast_exceeds_stock():
    result = _check_stock_cover(
        {"forecast_total": 873},
        {"available_stock": 872},
        SimpleNamespace(product_type="节日产品"),
    )
    assert result is None


def test_stock_cover_falls_back_to_forecast_months():
    result = _check_stock_cover(
        {
            "forecast_total": None,
            "forecast_months": [
                {"forecast_qty": 300},
                {"forecast_qty": 367},
            ],
        },
        {"available_stock": 872},
        SimpleNamespace(product_type="节日产品"),
    )
    assert result is not None
    assert result["forecast_total"] == 667


def test_legacy_function_name_remains_compatible():
    result = _check_long_term_stock_cover(
        {"forecast_total": 667},
        {"available_stock": 872},
        SimpleNamespace(product_type="节日产品"),
    )
    assert result is not None
