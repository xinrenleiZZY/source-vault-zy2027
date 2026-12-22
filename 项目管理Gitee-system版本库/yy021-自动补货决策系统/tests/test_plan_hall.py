"""方案大厅核心口径的确定性单测。"""

from app.models.product import Product
from app.services.plan_hall import _summary_for_plan, json_dump, json_load_list, normalize_mode


def _product(asin: str, name: str) -> Product:
    return Product(asin=asin, product_name=name, status=True, primary_operator="运营A")


def test_plan_json_helpers_and_mode_normalization():
    assert normalize_mode("SINGLE") == "single"
    assert normalize_mode("invalid") == "all"
    assert json_load_list(json_dump(["S", "A", "S"])) == ["S", "A"]


def test_plan_summary_keeps_asins_without_current_result_and_recomputes_counts():
    products = [_product("B000000001", "产品1"), _product("B000000002", "产品2")]
    base = {
        "data_date": "2026-11-03",
        "results": [
            {
                "asin": "B000000001",
                "product_name": "产品1",
                "purchase_level": "立即采购",
                "purchase_score": 88,
                "inventory_days": 5,
                "replenishment_cycle": 12,
                "purchase_trigger": "库存不足",
            }
        ],
        "top_alerts": [],
    }

    summary = _summary_for_plan(base, products)

    assert summary["total_asins"] == 2
    assert summary["result_count"] == 1
    assert summary["immediate_count"] == 1
    assert summary["stockout_count"] == 1
    assert len(summary["results"]) == 2
    missing = next(row for row in summary["results"] if row["asin"] == "B000000002")
    assert missing["purchase_level"] == "暂无结果"
