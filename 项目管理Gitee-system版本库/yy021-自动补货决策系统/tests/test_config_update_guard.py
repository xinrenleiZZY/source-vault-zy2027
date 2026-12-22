"""自定义参数写入保护：必须显式指定字段、操作人，并拒绝旧页面覆盖新值。"""

from fastapi.testclient import TestClient

from app.main import app


def test_config_update_requires_key_operator_and_expected_value():
    with TestClient(app) as client:
        resp = client.put("/api/v1/config/calc_frequencies", json={"value": "S:1"})
        assert resp.status_code == 422, resp.text


def test_config_update_rejects_stale_expected_value():
    with TestClient(app) as client:
        params = client.get("/api/v1/config").json()
        current = next(p["value"] for p in params if p["key"] == "calc_frequencies")
        resp = client.put("/api/v1/config/calc_frequencies", json={
            "key": "calc_frequencies",
            "value": "S:1,A:3,B:5,C:7,D:14",
            "expected_value": f"stale-{current}",
            "operator": "guard-test",
        })
        assert resp.status_code == 409, resp.text
        assert "已被其他请求修改" in resp.json()["detail"]


def test_config_update_rejects_mismatched_field():
    with TestClient(app) as client:
        params = client.get("/api/v1/config").json()
        current = next(p["value"] for p in params if p["key"] == "calc_frequencies")
        resp = client.put("/api/v1/config/calc_frequencies", json={
            "key": "calc_frequency_default",
            "value": "S:1,A:3,B:5,C:7,D:14",
            "expected_value": str(current),
            "operator": "guard-test",
        })
        assert resp.status_code == 400, resp.text
