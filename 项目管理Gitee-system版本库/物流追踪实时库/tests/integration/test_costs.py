"""飞书成本表：原字段落库、动态字段筛选和查询 API。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.bootstrap import Container
from app.models.entities import BitableField, BitableRecord
from tests.conftest import AUTH_HEADERS


def _seed_costs(container: Container) -> None:
    fields = [
        BitableField(field_name="SKU", field_type=1, ui_type="Text", field_order=0),
        BitableField(field_name="品名", field_type=1, ui_type="Text", field_order=1),
        BitableField(field_name="采购总成本", field_type=1, ui_type="Text", field_order=2),
        BitableField(
            field_name="是否更新",
            field_type=3,
            ui_type="SingleSelect",
            property={"options": [{"name": "已更新"}, {"name": "未更新"}]},
            field_order=3,
        ),
        BitableField(field_name="负责人", field_type=11, ui_type="User", field_order=4),
        BitableField(field_name="空字段", field_type=1, ui_type="Text", field_order=5),
        BitableField(field_name="序号", field_type=1005, ui_type="AutoNumber", field_order=6),
        BitableField(field_name="包装规格长", field_type=2, ui_type="Number", field_order=7),
        BitableField(field_name="包装规格宽", field_type=2, ui_type="Number", field_order=8),
        BitableField(field_name="包装规格高", field_type=2, ui_type="Number", field_order=9),
        BitableField(field_name="单箱重量", field_type=2, ui_type="Number", field_order=10),
        BitableField(
            field_name="单箱重量单位",
            field_type=1,
            ui_type="Text",
            field_order=11,
        ),
        BitableField(
            field_name="单箱数量(pcs)",
            field_type=2,
            ui_type="Number",
            field_order=12,
        ),
    ]
    records = [
        BitableRecord(
            record_id="rec-cost-1",
            fields={
                "SKU": "Halloween-Skeleton-kitchen-set",
                "品名": "骷髅跳舞厨房地垫毛巾套装",
                "采购总成本": "49.486",
                "是否更新": "已更新",
                "负责人": [{"id": "ou_1", "name": "采购负责人"}],
                "序号": "2",
                "包装规格长": 52.5,
                "包装规格宽": 40,
                "包装规格高": 30,
                "单箱重量": 12.8,
                "单箱重量单位": "kg",
                "单箱数量(pcs)": 24,
            },
            raw={"record_id": "rec-cost-1"},
        ),
        BitableRecord(
            record_id="rec-cost-2",
            fields={
                "SKU": "Christmas-Gift-Bag",
                "品名": "圣诞礼物袋",
                "采购总成本": "18.20",
                "是否更新": "未更新",
                "负责人": [{"id": "ou_2", "name": "运营负责人"}],
                "序号": "1",
                "包装规格长": 45,
                "包装规格宽": 35,
                "包装规格高": 25,
                "单箱重量": 9.6,
                "单箱重量单位": "kg",
                "单箱数量(pcs)": 12,
            },
            raw={"record_id": "rec-cost-2"},
        ),
    ]
    container.repository.sync_cost_snapshot(
        fields, records, trigger_type="test", run_id="cost-seed"
    )


def test_cost_api_returns_all_original_fields(
    client: TestClient, container: Container
) -> None:
    _seed_costs(container)

    response = client.get(
        "/api/v1/costs/by-sku",
        params={"sku": "skeleton"},
        headers=AUTH_HEADERS,
    )
    assert response.status_code == 200
    payload = response.json()["data"]
    assert payload["total"] == 1
    item = payload["items"][0]
    assert item["record_id"] == "rec-cost-1"
    assert item["fields"] == {
        "SKU": "Halloween-Skeleton-kitchen-set",
        "品名": "骷髅跳舞厨房地垫毛巾套装",
        "采购总成本": "49.486",
        "是否更新": "已更新",
        "负责人": [{"id": "ou_1", "name": "采购负责人"}],
        "空字段": None,
        "序号": "2",
        "包装规格长": 52.5,
        "包装规格宽": 40,
        "包装规格高": 30,
        "单箱重量": 12.8,
        "单箱重量单位": "kg",
        "单箱数量(pcs)": 24,
    }
    assert item["normalized_fields"] == {
        "采购成本": "49.486",
        "包装规格长": 52.5,
        "包装规格宽": 40,
        "包装规格高": 30,
        "单箱重量": 12.8,
        "单箱计重单位": "kg",
        "单箱数量": 24,
    }


def test_cost_api_by_product_and_requires_value(
    client: TestClient, container: Container
) -> None:
    _seed_costs(container)
    found = client.get(
        "/api/v1/costs/by-product",
        params={"product_name": "厨房"},
        headers=AUTH_HEADERS,
    )
    assert found.status_code == 200
    assert found.json()["data"]["total"] == 1
    missing = client.get("/api/v1/costs/by-product", headers=AUTH_HEADERS)
    assert missing.status_code == 400
    assert missing.json()["error_code"] == "INVALID_INPUT"


def test_cost_api_recognizes_prefixed_sku_field(
    client: TestClient, container: Container
) -> None:
    fields = [
        BitableField(field_name="×SKU", field_type=1, ui_type="Text", field_order=0),
        BitableField(field_name="品名", field_type=1, ui_type="Text", field_order=1),
    ]
    records = [
        BitableRecord(
            record_id="rec-prefixed-sku",
            fields={"×SKU": "SKU-PREFIXED-001", "品名": "前缀 SKU 商品"},
            raw={"record_id": "rec-prefixed-sku"},
        )
    ]
    container.repository.sync_cost_snapshot(
        fields, records, trigger_type="test", run_id="prefixed-sku"
    )

    response = client.get(
        "/api/v1/costs/by-sku",
        params={"sku": "PREFIXED"},
        headers=AUTH_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1


def test_cost_api_combines_any_field_filters(client: TestClient, container: Container) -> None:
    _seed_costs(container)
    response = client.get(
        "/api/v1/costs",
        params={
            "fields": '{"是否更新":"已更新","采购总成本":"49"}',
            "match_mode": "contains",
            "page_size": 10,
        },
        headers=AUTH_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1

    exact = client.get(
        "/api/v1/costs",
        params={"fields": '{"采购总成本":"18.2"}', "match_mode": "exact"},
        headers=AUTH_HEADERS,
    )
    assert exact.json()["data"]["total"] == 0


def test_cost_api_supports_post_on_all_query_paths(
    client: TestClient, container: Container
) -> None:
    _seed_costs(container)

    generic = client.post(
        "/api/v1/costs",
        json={
            "fields": {"是否更新": "已更新"},
            "filters": {"采购总成本": "49"},
            "match_mode": "contains",
        },
        headers=AUTH_HEADERS,
    )
    assert generic.status_code == 200
    assert generic.json()["data"]["total"] == 1
    assert generic.json()["data"]["items"][0]["record_id"] == "rec-cost-1"

    by_product = client.post(
        "/api/v1/costs/by-product",
        json={"product_name": "厨房", "page_size": 10},
        headers=AUTH_HEADERS,
    )
    assert by_product.status_code == 200
    assert by_product.json()["data"]["total"] == 1

    by_sku = client.post(
        "/api/v1/costs/by-sku",
        json={"sku": "skeleton", "page_size": 10},
        headers=AUTH_HEADERS,
    )
    assert by_sku.status_code == 200
    assert by_sku.json()["data"]["total"] == 1
    item = by_sku.json()["data"]["items"][0]
    assert len(item["fields"]) == 13
    assert item["normalized_fields"]["包装规格长"] == 52.5
    assert item["normalized_fields"]["单箱计重单位"] == "kg"
    assert item["normalized_fields"]["单箱数量"] == 24

    missing = client.post(
        "/api/v1/costs/by-sku", json={}, headers=AUTH_HEADERS
    )
    assert missing.status_code == 400


def test_cost_meta_and_ui_page(client: TestClient, container: Container) -> None:
    _seed_costs(container)
    meta = client.get("/api/ui/costs/meta", headers=AUTH_HEADERS).json()["data"]
    assert meta["total_records"] == 2
    assert [field["field_name"] for field in meta["fields"]][:3] == [
        "SKU",
        "品名",
        "采购总成本",
    ]
    assert meta["last_sync"]["run_id"] == "cost-seed"

    page = client.get("/api/ui/costs?page=1&page_size=1", headers=AUTH_HEADERS).json()
    assert page["data"]["total"] == 2
    assert len(page["data"]["items"]) == 1
    assert page["data"]["items"][0]["record_id"] == "rec-cost-2"

    html = client.get("/costs")
    assert html.status_code == 200
    assert "飞书成本数据实时查询" in html.text


def test_cost_endpoints_require_token(client: TestClient) -> None:
    for path in ("/api/v1/costs", "/api/v1/costs/by-sku", "/api/ui/costs/meta"):
        assert client.get(path).status_code == 401
    for path in (
        "/api/v1/costs",
        "/api/v1/costs/by-product",
        "/api/v1/costs/by-sku",
    ):
        assert client.post(path, json={}).status_code == 401
