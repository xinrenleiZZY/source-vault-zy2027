# -*- coding: utf-8 -*-
import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server.api import create_app
from server.portal_auth import PortalAuth


def portal():
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda _token: {
            "id": 1,
            "username": "tester",
            "display_name": "测试管理员",
            "roles": ["admin"],
        },
        exchange_provider=lambda _code: {"access_token": "portal-jwt"},
    )


def build_client(tmp_path):
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(tmp_path),
        portal_auth=portal(),
    )
    client = TestClient(app)
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return client


def register_machine(client):
    payload = {
        "机器指纹": "FP-MANAGE",
        "计算机名": "PC-MANAGE",
        "姓名": "测试员工",
        "部门": "IT部",
        "职务": "测试",
        "入职时间": "2024-03-15",
        "采集时间": "2026-11-05 09:30:00",
        "数据状态": "正常",
    }
    response = client.post("/api/agent/register", json=payload)
    assert response.status_code == 200
    return payload, response.json()["agent_token"]


def test_disabled_machine_keeps_receiving_but_is_excluded_from_export(tmp_path):
    client = build_client(tmp_path)
    payload, token = register_machine(client)

    disabled = client.patch(
        "/api/machines/FP-MANAGE/enabled",
        json={"enabled": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False

    pushed = client.post(
        "/api/agent/push",
        json=payload,
        headers={"X-Agent-Token": token},
    )
    assert pushed.status_code == 200
    assert client.get("/api/machines").json()["items"][0]["enabled"] is False

    report = client.get("/api/export/xlsx?month=2026-11")
    workbook = load_workbook(io.BytesIO(report.content), read_only=True, data_only=True)
    summary = list(workbook["汇总"].values)
    assert summary[-1][2] == 0
    assert "IT信息技术部门" not in workbook.sheetnames


def test_delete_removes_machine_and_revokes_agent_tray(tmp_path):
    client = build_client(tmp_path)
    payload, token = register_machine(client)

    deleted = client.delete("/api/machines/FP-MANAGE")
    assert deleted.status_code == 200
    assert client.get("/api/machines").json()["items"] == []

    heartbeat = client.post(
        "/api/agent/heartbeat",
        json={"机器指纹": "FP-MANAGE"},
        headers={"X-Agent-Token": token},
    )
    assert heartbeat.status_code == 410
    again = client.post(
        "/api/agent/register",
        json=payload,
        headers={"X-Agent-Token": token},
    )
    assert again.status_code == 410
