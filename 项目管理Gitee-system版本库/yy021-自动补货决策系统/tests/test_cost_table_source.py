"""采购成本表品名匹配与产品采购成本刷新测试。"""

import asyncio
from decimal import Decimal
from types import SimpleNamespace

from app.services import cost_table_source


def test_build_cost_name_index_uses_unique_normalized_product_names():
    items = [
        {"fields": {"品名": "Jollylife-测试 套装", "采购总成本": "25.635"}},
        {"fields": {"品名": "另一款产品", "采购总成本": "¥18.50"}},
        {"fields": {"品名": "无成本产品", "采购总成本": ""}},
    ]

    cost_map, stats = cost_table_source.build_cost_name_index(items)

    assert cost_map["jollylife测试套装"] == Decimal("25.635")
    assert cost_map["另一款产品"] == Decimal("18.50")
    assert "无成本产品" not in cost_map
    assert stats["source_records"] == 3
    assert stats["conflict_names"] == 0


def test_build_cost_name_index_skips_conflicting_duplicate_names():
    items = [
        {"fields": {"品名": "重复产品", "采购总成本": "20"}},
        {"fields": {"品名": "重复产品", "采购总成本": "21"}},
        {"fields": {"品名": "一致产品", "采购总成本": "22"}},
        {"fields": {"品名": "一致产品", "采购总成本": "22.0"}},
    ]

    cost_map, stats = cost_table_source.build_cost_name_index(items)

    assert "重复产品" not in cost_map
    assert cost_map["一致产品"] == Decimal("22")
    assert stats["conflict_names"] == 1


def test_fetch_cost_table_paginates_and_sends_api_token(monkeypatch):
    calls: list[dict] = []

    class _Response:
        status_code = 200

        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class _Client:
        def __init__(self, **kwargs):
            calls.append({"timeout": kwargs.get("timeout")})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, params=None, headers=None):
            calls.append({"url": url, "params": params, "headers": headers})
            page = int(params["page"])
            items = [{"fields": {"品名": f"产品{page}", "采购总成本": str(page)}}]
            return _Response({
                "code": 0,
                "data": {"items": items, "total": 2, "page": page, "page_size": 500},
            })

    monkeypatch.setattr(cost_table_source.httpx, "AsyncClient", _Client)
    monkeypatch.setattr(cost_table_source, "collect_raw", lambda *a, **k: None)
    monkeypatch.setattr(cost_table_source.settings, "LOGISTICS_API_URL", "http://costs.test")
    monkeypatch.setattr(cost_table_source.settings, "LOGISTICS_API_TOKEN", "test-token")

    items, stats = asyncio.run(cost_table_source.fetch_cost_table_items())

    assert len(items) == 2
    assert stats == {"total": 2, "reported_total": 2, "pages": 2}
    assert calls[0]["timeout"] == cost_table_source.settings.LOGISTICS_API_TIMEOUT
    assert calls[1]["url"] == "http://costs.test/api/v1/costs"
    assert calls[1]["headers"]["X-API-Token"] == "test-token"
    assert calls[1]["params"] == {"page": 1, "page_size": 500}
    assert calls[2]["params"] == {"page": 2, "page_size": 500}


def test_refresh_product_costs_prefers_cost_table_and_keeps_fallback(monkeypatch):
    products = [
        SimpleNamespace(product_name="测试套装", cost_price="20.0000"),
        SimpleNamespace(product_name="没有成本表的产品", cost_price="18.0000"),
    ]

    class _Result:
        def scalars(self):
            return self

        def all(self):
            return products

    class _Session:
        committed = False

        async def execute(self, _query):
            return _Result()

        async def commit(self):
            self.committed = True

    async def fake_fetch():
        return (
            [{"fields": {"品名": "测试套装", "采购总成本": "25.635"}}],
            {"total": 1, "reported_total": 1, "pages": 1},
        )

    monkeypatch.setattr(cost_table_source, "fetch_cost_table_items", fake_fetch)
    session = _Session()

    stats = asyncio.run(cost_table_source.refresh_product_costs_from_cost_table(session))

    assert products[0].cost_price == "25.635"
    assert products[1].cost_price == "18.0000"
    assert stats["matched"] == 1
    assert stats["updated"] == 1
    assert stats["fallback_no_match"] == 1
    assert session.committed is True


def test_cost_table_packaging_parameters_and_units_are_normalized():
    items = [
        {
            "fields": {"品名": "测试包装产品", "×SKU": "PACK-001"},
            "normalized_fields": {
                "采购成本": None,
                "包装规格长": "26.5",
                "包装规格宽": "18.5",
                "包装规格高": "1.2",
                "单箱重量": "15500",
                "单箱计重单位": "g",
                "单箱数量": "50",
            },
        }
    ]

    name_index, sku_index, stats = cost_table_source.build_cost_attribute_indexes(items)

    expected = {
        "dims": (26.5, 18.5, 1.2),
        "weight_kg": 0.31,
        "box_weight_kg": 15.5,
        "box_quantity": 50,
    }
    assert name_index["测试包装产品"] == expected
    assert sku_index["pack-001"] == expected
    assert stats["records_with_sku"] == 1
    assert stats["conflict_names"] == 0


def test_conflicting_packaging_field_is_skipped_without_blocking_unique_fields():
    items = [
        {
            "fields": {"品名": "冲突包装产品", "×SKU": "PACK-002"},
            "normalized_fields": {
                "包装规格长": "20",
                "包装规格宽": "10",
                "包装规格高": "2",
                "单箱重量": "12",
                "单箱计重单位": "kg",
                "单箱数量": "20",
            },
        },
        {
            "fields": {"品名": "冲突包装产品", "×SKU": "PACK-002"},
            "normalized_fields": {
                "包装规格长": "21",
                "包装规格宽": "10",
                "包装规格高": "2",
                "单箱重量": "12",
                "单箱计重单位": "kg",
                "单箱数量": "20",
            },
        },
    ]

    name_index, _sku_index, stats = cost_table_source.build_cost_attribute_indexes(items)

    assert "dims" not in name_index["冲突包装产品"]
    assert name_index["冲突包装产品"]["weight_kg"] == 0.6
    assert name_index["冲突包装产品"]["box_quantity"] == 20
    assert stats["conflict_names"] == 1


def test_refresh_product_specs_prefers_cost_table_and_uses_sku_match(monkeypatch):
    products = [
        SimpleNamespace(
            product_name="产品名可以不同",
            msku="PACK-003",
            cost_price="18.0000",
            length_cm=None,
            width_cm=None,
            height_cm=None,
            weight_kg=None,
            lingxing_gross_weight_kg=None,
            cost_table_weight_kg=None,
            lingxing_box_weight_kg=None,
            box_quantity=None,
        )
    ]

    class _Result:
        def scalars(self):
            return self

        def all(self):
            return products

    class _Session:
        committed = False

        async def execute(self, _query):
            return _Result()

        async def commit(self):
            self.committed = True

    async def fake_fetch():
        return (
            [{
                "fields": {"品名": "成本表品名", "×SKU": "PACK-003"},
                "normalized_fields": {
                    "采购成本": None,
                    "包装规格长": "26.5",
                    "包装规格宽": "18.5",
                    "包装规格高": "1.2",
                    "单箱重量": "15.5",
                    "单箱计重单位": "kg",
                    "单箱数量": "50",
                },
            }],
            {"total": 1, "reported_total": 1, "pages": 1},
        )

    monkeypatch.setattr(cost_table_source, "fetch_cost_table_items", fake_fetch)
    session = _Session()

    stats = asyncio.run(cost_table_source.refresh_product_costs_from_cost_table(session))

    product = products[0]
    assert product.cost_price == "18.0000"
    assert (product.length_cm, product.width_cm, product.height_cm) == (26.5, 18.5, 1.2)
    assert product.cost_table_weight_kg == 0.31
    assert product.weight_kg is None
    assert product.box_quantity == 50
    assert stats["matched_by_sku"] == 1
    assert stats["specs_updated"] == 1
    assert stats["cost_table_weight_updated"] == 1
    assert stats["box_quantity_updated"] == 1
    assert session.committed is True
