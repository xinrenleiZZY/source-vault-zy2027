"""导出中心 API 测试：提交工单 → 后台生成 → 列表/详情 → 下载 → 删除"""

import csv
import io
import time

from fastapi.testclient import TestClient

from app.main import app

API = "/api/v1/export-center/jobs"


def _wait_done(client: TestClient, job_id: str, timeout: float = 60.0) -> dict:
    """轮询工单直到完成/失败/超时"""
    deadline = time.time() + timeout
    detail = {}
    while time.time() < deadline:
        resp = client.get(f"{API}/{job_id}")
        assert resp.status_code == 200, resp.text
        detail = resp.json()
        if detail["status"] in ("done", "failed"):
            return detail
        time.sleep(0.3)
    return detail


def _rows(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_export_job_calculation_with_action_fields():
    """计算结果工单：来源/筛选摘要入库，可含操作字段（反馈/采纳），完成后可下载"""
    with TestClient(app) as client:
        resp = client.post(API, json={
            "source": "calculation",
            "params": {"purchase_level": "立即采购"},
            "fields": ["asin", "purchase_level", "user_feedback", "adopted"],
            "summary": "级别 立即采购",
            "source_path": "/calculation",
        })
        assert resp.status_code == 200, resp.text
        job = resp.json()
        assert job["job_id"] and job["status"] in ("pending", "running")
        assert job["source_label"] == "计算结果"
        assert job["params_summary"] == "级别 立即采购"
        assert job["field_count"] == 4

        detail = _wait_done(client, job["job_id"])
        assert detail["status"] == "done", detail["error_message"]
        assert detail["progress"] == 100
        assert detail["downloadable"] is True
        assert detail["total_rows"] >= 0 and detail["file_size"] > 0

        # 列表里能查到（导出中心展示的就是这些字段）
        items = client.get(API, params={"limit": 50}).json()["items"]
        row = next(i for i in items if i["job_id"] == job["job_id"])
        assert row["status_label"] == "已完成" and row["source"] == "calculation"

        dl = client.get(f"{API}/{job['job_id']}/download")
        assert dl.status_code == 200, dl.text
        assert dl.headers["content-type"].startswith("text/csv")
        parsed = _rows(dl.content.decode("utf-8-sig"))
        assert parsed[0] == ["ASIN", "级别", "反馈", "采纳"]
        assert len(parsed) - 1 == detail["total_rows"]
        for r in parsed[1:]:
            assert r[1] == "立即采购" and r[3] in ("已采纳", "未采纳")

        assert client.delete(f"{API}/{job['job_id']}").status_code == 200
        assert client.get(f"{API}/{job['job_id']}").status_code == 404


def test_export_job_products_scope_and_progress():
    """产品列表工单：导出范围＝提交时的筛选结果（含派生列筛选），进度有终态"""
    with TestClient(app) as client:
        params = {
            "status": True,
            "filters": '[{"field":"calc_date","op":"range","min":"2026-10-14","max":"2026-10-14"}]',
        }
        listed = client.get("/api/v1/products", params={**params, "limit": 1}).json()
        resp = client.post(API, json={
            "source": "products",
            "params": params,
            "fields": ["asin", "product_name", "product_level"],
            "summary": "计算日期 2026-10-14",
        })
        assert resp.status_code == 200, resp.text
        job_id = resp.json()["job_id"]

        detail = _wait_done(client, job_id)
        assert detail["status"] == "done", detail["error_message"]
        assert detail["total_rows"] == listed["total"]

        dl = client.get(f"{API}/{job_id}/download")
        parsed = _rows(dl.content.decode("utf-8-sig"))
        assert parsed[0] == ["ASIN", "产品名称", "等级"]
        assert len(parsed) - 1 == listed["total"]

        client.delete(f"{API}/{job_id}")


def test_export_job_invalid_source_and_unknown_job():
    with TestClient(app) as client:
        assert client.post(API, json={"source": "unknown"}).status_code == 400
        assert client.get(f"{API}/not-exists").status_code == 404
        assert client.get(f"{API}/not-exists/download").status_code == 404
        assert client.delete(f"{API}/not-exists").status_code == 404


def test_export_sources_endpoint():
    with TestClient(app) as client:
        resp = client.get("/api/v1/export-center/sources")
        assert resp.status_code == 200, resp.text
        mapping = {i["source"]: i["label"] for i in resp.json()["items"]}
        # 2026-10-16：新增 5 个列表页导出来源（缓存天数语义分类/二级分类语义/ASIN列表/分类工期/库存健康）
        assert mapping == {
            "products": "产品列表",
            "product_costs": "产品成本管理",
            "calculation": "计算结果",
            "semantic_classifications": "缓存天数语义分类",
            "category_semantics": "二级分类语义分析",
            "asin_list": "ASIN列表",
            "category_leadtimes": "分类工期",
            "inventory_health": "库存健康分析",
        }
