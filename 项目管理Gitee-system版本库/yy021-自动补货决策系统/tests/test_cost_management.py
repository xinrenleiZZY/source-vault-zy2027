"""产品成本管理：列表、模板/数据导出和排队导入核验。"""

import io
import json
import time

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.main import app


def test_cost_template_headers_round_trip_to_import_fields():
    from app.api.v1.product_costs import (
        COST_TEMPLATE_HEADER_MAP,
        COST_TEMPLATE_FIELDS,
        _extract_cost_updates,
        _read_cost_excel,
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.append([COST_TEMPLATE_HEADER_MAP[key] for key in COST_TEMPLATE_FIELDS])
    values = {
        "asin": "B0ABCDEFGH",
        "price": 29.99,
        "cost_cny": 45.5,
        "weight_kg": 0.25,
        "length_cm": 12,
        "width_cm": 8,
        "height_cm": 3,
        "notes": "模板回填",
    }
    sheet.append([values.get(key) for key in COST_TEMPLATE_FIELDS])
    buffer = io.BytesIO()
    workbook.save(buffer)

    updates, skipped = _extract_cost_updates(_read_cost_excel(buffer.getvalue()))
    assert skipped == 0
    assert updates[0]["asin"] == "B0ABCDEFGH"
    assert updates[0]["fields"]["price"] == 29.99
    assert updates[0]["fields"]["weight_kg"] == 0.25
    assert updates[0]["fields"]["notes"] == "模板回填"


def _wait_export(client: TestClient, job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    body = {}
    while time.time() < deadline:
        response = client.get(f"/api/v1/export-center/jobs/{job_id}")
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.2)
    return body


def _wait_task(client: TestClient, task_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    body = {}
    while time.time() < deadline:
        response = client.get("/api/v1/calculation/task-hall/jobs")
        assert response.status_code == 200, response.text
        body = next((item for item in response.json()["items"] if item["job_id"] == task_id), {})
        if body.get("status") in ("done", "failed"):
            return body
        time.sleep(0.2)
    return body


def test_cost_management_list_and_exports():
    with TestClient(app) as client:
        response = client.get("/api/v1/products/cost/list", params={"limit": 2})
        assert response.status_code == 200, response.text
        page = response.json()
        assert page["total"] >= 0
        assert len(page["items"]) <= 2
        if page["items"]:
            item = page["items"][0]
            assert {"asin", "price", "table", "sea_profit", "air_profit", "express_profit"} <= set(item)
            assert {"sea", "air", "express"} <= set(item["table"]["channels"])

        data_job = client.post("/api/v1/export-center/jobs", json={
            "source": "product_costs",
            "params": {"mode": "data"},
            "summary": "成本表全字段数据",
        }).json()
        data_detail = _wait_export(client, data_job["job_id"])
        assert data_detail["status"] == "done", data_detail["error_message"]
        assert data_detail["file_name"].endswith(".xlsx")
        download = client.get(f"/api/v1/export-center/jobs/{data_job['job_id']}/download")
        assert download.status_code == 200
        workbook = load_workbook(io.BytesIO(download.content), read_only=True)
        sheet = workbook.active
        headers = [cell.value for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
        assert "海运单件利润($)" in headers
        assert "空派单件利润($)" in headers
        assert "快递单件利润($)" in headers
        assert data_detail["total_rows"] == page["total"]

        template_job = client.post("/api/v1/export-center/jobs", json={
            "source": "product_costs",
            "params": {"mode": "template"},
            "summary": "成本表导入模板",
        }).json()
        template_detail = _wait_export(client, template_job["job_id"])
        assert template_detail["status"] == "done", template_detail["error_message"]
        assert template_detail["total_rows"] == 0
        download = client.get(f"/api/v1/export-center/jobs/{template_job['job_id']}/download")
        workbook = load_workbook(io.BytesIO(download.content), read_only=True)
        headers = [cell.value for cell in next(workbook.active.iter_rows(min_row=1, max_row=1))]
        assert headers[:4] == ["ASIN", "售价($)", "采购总成本(¥)", "汇率"]
        assert "包装长(cm)" in headers and "备注" in headers


def test_cost_management_computed_field_filter_applies_to_export():
    with TestClient(app) as client:
        sample_items = client.get("/api/v1/products/cost/list", params={"limit": 1}).json()["items"]
        if not sample_items:
            return
        sample = sample_items[0]
        sea_profit = sample["sea_profit"]
        assert sea_profit is not None
        filters = json.dumps([{
            "field": "sea_profit",
            "op": "range",
            "min": sea_profit,
            "max": sea_profit,
        }])

        page = client.get(
            "/api/v1/products/cost/list",
            params={"limit": 200, "filters": filters},
        ).json()
        assert page["total"] >= 1
        assert all(item["sea_profit"] == sea_profit for item in page["items"])

        data_job = client.post("/api/v1/export-center/jobs", json={
            "source": "product_costs",
            "params": {"mode": "data", "filters": filters},
            "summary": "成本表筛选导出",
        }).json()
        detail = _wait_export(client, data_job["job_id"])
        assert detail["status"] == "done", detail["error_message"]
        assert detail["total_rows"] == page["total"]


def test_cost_import_enters_task_hall_and_verifies_database():
    with TestClient(app) as client:
        page = client.get("/api/v1/products/cost/list", params={"limit": 1}).json()
        if not page["items"]:
            return
        asin = page["items"][0]["asin"]
        before = client.get(f"/api/v1/products/{asin}/cost").json()["overrides"]
        marker = f"成本导入核验-{time.time_ns()}"

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["ASIN", "备注"])
        sheet.append([asin, marker])
        buffer = io.BytesIO()
        workbook.save(buffer)

        response = client.post(
            "/api/v1/products/cost/import-task",
            files={"file": ("cost.xlsx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert response.status_code == 200, response.text
        task_id = response.json()["task_id"]
        task = _wait_task(client, task_id)
        assert task["status"] == "done", task.get("error")
        assert task["kind"] == "cost-import"
        assert task["result"]["verified"] == 1

        after = client.get(f"/api/v1/products/{asin}/cost").json()["overrides"]
        assert after["notes"] == marker

        # 恢复测试前备注，避免污染产品成本管理数据。
        client.put(f"/api/v1/products/{asin}/cost", json={"notes": before.get("notes")})
