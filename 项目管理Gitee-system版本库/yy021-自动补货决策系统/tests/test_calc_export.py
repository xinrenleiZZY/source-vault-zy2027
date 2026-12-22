"""计算结果导出接口测试（导出范围＝当前筛选数据结果；字段可选，含操作字段 反馈/采纳）"""

import csv
import io

from fastapi.testclient import TestClient

from app.main import app


def _rows(resp) -> list[list[str]]:
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))


def test_export_results_csv_default_fields():
    """默认导出：表头与列表默认可见字段一致，且不含操作字段"""
    with TestClient(app) as client:
        resp = client.get("/api/v1/calculation/results/export")
        assert resp.status_code == 200, resp.text
        assert resp.headers["content-type"].startswith("text/csv")
        rows = _rows(resp)
        assert rows[0] == [
            "ASIN", "品名", "新老品", "主运营负责人", "评分",
            "原始分", "级别", "建议数量", "库存天数", "触发",
        ]
        assert len(rows) >= 2


def test_export_results_optional_action_fields():
    """字段可选：请求顺序不同也按列表顺序输出，操作字段（反馈/采纳）可额外勾选"""
    with TestClient(app) as client:
        resp = client.get(
            "/api/v1/calculation/results/export",
            params={"fields": "adopted,asin,user_feedback,not_a_field", "limit": 5},
        )
        assert resp.status_code == 200, resp.text
        rows = _rows(resp)
        assert rows[0] == ["ASIN", "反馈", "采纳"]  # 无效字段忽略，顺序按定义
        for row in rows[1:]:
            assert len(row) == 3
            assert row[2] in ("", "已采纳", "未采纳")


def test_export_results_scope_is_filtered_result():
    """导出条数＝当前筛选结果总数（全量，不受列表分页影响）"""
    with TestClient(app) as client:
        params = {"purchase_level": "立即采购"}
        overview = client.get(
            "/api/v1/calculation/results/overview", params={**params, "limit": 1}
        ).json()
        resp = client.get(
            "/api/v1/calculation/results/export",
            params={**params, "fields": "asin,purchase_level"},
        )
        assert resp.status_code == 200, resp.text
        rows = _rows(resp)
        assert rows[0] == ["ASIN", "级别"]
        assert len(rows) - 1 == overview["total"]
        for row in rows[1:]:
            assert row[1] == "立即采购"


def test_export_products_csv_select_fields():
    """产品列表导出：字段可选，表头随所选字段变化"""
    with TestClient(app) as client:
        resp = client.get(
            "/api/v1/products/export-asins",
            params={"status": True, "fields": "asin,product_name,product_level"},
        )
        assert resp.status_code == 200, resp.text
        rows = _rows(resp)
        assert rows[0] == ["ASIN", "产品名称", "等级"]
