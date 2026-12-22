# -*- coding: utf-8 -*-
import io
import os

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from server.api import create_app
from server.portal_auth import PortalAuth


def fake_portal(roles=None):
    role_names = roles or ["admin"]
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1,
            "username": "tester",
            "display_name": "测试管理员",
            "roles": role_names,
        },
        exchange_provider=lambda code: {
            "access_token": "portal-jwt",
            "expires_in": 28800,
        },
    )


def test_agent_to_dashboard_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("HCC_REGISTER_TOKEN", "")
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(__import__("pathlib").Path(__file__).parents[1] / "server" / "static"),
        portal_auth=fake_portal(),
    )
    client = TestClient(app)

    assert client.get("/api/health").json()["status"] == "ok"
    version = client.get("/api/version?target=agent")
    assert version.status_code == 200
    assert version.json()["version"] == "3.7.1"
    assert version.json()["download"].endswith("target=agent")
    register = {
        "机器指纹": "FP-TEST-001",
        "计算机名": "PC-TEST",
        "操作系统": "Windows 11 专业版",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.88"}]},
    }
    response = client.post("/api/agent/register", json=register)
    assert response.status_code == 200
    token = response.json()["agent_token"]
    assert token

    snapshot = {
        **register,
        "采集时间": "2026-11-05 09:30:02",
        "处理器": "英特尔 酷睿i5-10600 @ 3.31GHz 六核",
        "主板": "华硕 D500TC",
        "内存": "金百达 64GB DDR4 2666MHz（32GB×2）",
        "核显": "Intel UHD Graphics 630",
        "独显": "NVIDIA GeForce GT 740（2GB）",
        "显示器": "AOC 27 英寸",
        "磁盘1": "致态 Ti600 1TB",
        "采集源": "Windows CIM（原生）",
        "数据状态": "正常",
    }
    push = client.post(
        "/api/agent/push",
        json=snapshot,
        headers={"X-Agent-Token": token},
    )
    assert push.status_code == 200
    assert push.json()["采集日"] == "2026-11-05"

    denied = client.get("/api/overview", headers={"X-Admin-Token": "wrong"})
    assert denied.status_code == 401
    client.cookies.set("hcc_portal_token", "portal-jwt")
    overview = client.get("/api/overview")
    assert overview.status_code == 200
    assert overview.json()["total"] == 1
    assert overview.json()["online"] == 1

    machines = client.get("/api/machines").json()["items"]
    assert machines[0]["employee_name"] == "张三"
    assert machines[0]["last_ip"] == "192.168.0.88"
    assert machines[0]["config"]["处理器"].startswith("英特尔")

    employees = client.get("/api/employees").json()["items"]
    assert employees[0]["employee_name"] == "张三"
    assert employees[0]["machine_count"] == 1

    report = client.get("/api/export/xlsx?month=2026-11")
    assert report.status_code == 200
    workbook = load_workbook(io.BytesIO(report.content), read_only=True)
    assert "汇总" in workbook.sheetnames
    assert "总表" in workbook.sheetnames
    assert "未采集清单" in workbook.sheetnames
    assert "台账外人员" in workbook.sheetnames

    install = client.get("/api/source/install?target=agent")
    assert install.status_code == 200
    assert "/api/source/download?target=agent" in install.text
    admin_install = client.get("/api/source/install?target=admin")
    assert admin_install.status_code == 200
    assert "portal_api_url" in admin_install.text

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["display_name"] == "测试管理员"
    assert me.json()["roles"] == ["admin"]

    sso = client.get("/api/auth/sso-redirect?path=/machines", follow_redirects=False)
    assert sso.status_code == 302
    assert "portal-web.test/login?redirect=" in sso.headers["location"]
    callback = client.get(
        "/api/auth/sso/callback?code=one-time&path=/machines",
        follow_redirects=False,
    )
    assert callback.status_code == 302
    assert callback.headers["location"] == "/machines"
    assert "hcc_portal_token" in callback.cookies


def test_register_token_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setenv("HCC_REGISTER_TOKEN", "register-secret")
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(tmp_path),
        portal_auth=fake_portal(["user"]),
    )
    client = TestClient(app)
    payload = {"机器指纹": "FP-SECURE", "计算机名": "PC-SECURE",
               "姓名": "李四", "部门": "财务部", "职务": "会计",
               "入职时间": "2024-03-15"}
    assert client.post("/api/agent/register", json=payload).status_code == 403
    ok = client.post(
        "/api/agent/register",
        json=payload,
        headers={"X-Register-Token": "register-secret"},
    )
    assert ok.status_code == 200
    token = ok.json()["agent_token"]
    wrong = client.post(
        "/api/agent/push",
        json={"机器指纹": "FP-SECURE"},
        headers={"X-Agent-Token": "bad"},
    )
    assert wrong.status_code == 403
    good = client.post(
        "/api/agent/push",
        json={"机器指纹": "FP-SECURE", "采集时间": "2026-11-05 10:00:00"},
        headers={"X-Agent-Token": token},
    )
    assert good.status_code == 200
    denied = client.get("/api/overview")
    assert denied.status_code == 401
    client.cookies.set("hcc_portal_token", "portal-jwt")
    denied = client.get("/api/overview")
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]


def test_same_machine_and_employee_can_recover_machine_token(tmp_path, monkeypatch):
    monkeypatch.setenv("HCC_REGISTER_TOKEN", "")
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(tmp_path),
        portal_auth=fake_portal(),
    )
    client = TestClient(app)
    payload = {
        "机器指纹": "FP-RECOVER",
        "计算机名": "PC-RECOVER",
        "姓名": "王五",
        "部门": "开发部",
        "职务": "工程师",
        "入职时间": "2024-03-15",
    }
    first = client.post("/api/agent/register", json=payload)
    assert first.status_code == 200
    old_token = first.json()["agent_token"]

    recovered = client.post(
        "/api/agent/register",
        json=payload,
        headers={"X-Agent-Token": "stale-token"},
    )
    assert recovered.status_code == 200
    new_token = recovered.json()["agent_token"]
    assert new_token != old_token

    pushed = client.post(
        "/api/agent/heartbeat",
        json={"机器指纹": "FP-RECOVER"},
        headers={"X-Agent-Token": new_token},
    )
    assert pushed.status_code == 200

    wrong_identity = client.post(
        "/api/agent/register",
        json={**payload, "计算机名": "OTHER-PC"},
        headers={"X-Agent-Token": "stale-token"},
    )
    assert wrong_identity.status_code == 403

