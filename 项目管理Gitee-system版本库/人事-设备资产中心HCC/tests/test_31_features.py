# -*- coding: utf-8 -*-
"""HCC 3.1 服务端功能验收测试。

覆盖契约 docs/HCC-3.1-契约.md 第 2/3/4/6 节的关键口径：
- 首次登录自动建立员工档案与「使用中」领用租约（first_login_at / onboard_date）；
- 一名员工绑定多台设备（1:N），解绑其中一台不影响另一台；
- 相邻两次采集的配件变更分类（内存 / 硬盘 / 整机）与 part 过滤；
- 解除绑定 → 绑定状态「设备回收」，agent push/heartbeat 返回 409；
- 归还申请（离职设备归还 / 设备归还）→ 待验收 → 确认验收 → 解绑并标记；
  重复验收 409；回收后 agent push/heartbeat/归还申请 POST 409（GET 归还状态不 409）；
- 409 后原机器令牌可重新注册绑定（换人）；
- Web 静态页面按契约接好 3.1 的接口与导航。

所有测试使用 TestClient + fake PortalAuth + 临时 SQLite，不访问网络。
"""
import pathlib
import time

import pytest
from fastapi.testclient import TestClient

from server.api import create_app
from server.portal_auth import PortalAuth

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"
PORTAL_TOKEN = "portal-jwt"
DISPLAY_NAME = "测试管理员"
RECYCLED_DETAIL = "设备已回收，请重新填写人员信息"


def fake_portal(roles=None):
    role_names = roles or ["admin"]
    return PortalAuth(
        api_url="http://portal-api.test",
        web_url="http://portal-web.test",
        allowed_roles={"admin", "gm", "IT"},
        me_provider=lambda token: {
            "id": 1,
            "username": "tester",
            "display_name": DISPLAY_NAME,
            "roles": role_names,
        },
        exchange_provider=lambda code: {
            "access_token": PORTAL_TOKEN,
            "expires_in": 28800,
        },
    )


def build_client(tmp_path, monkeypatch):
    monkeypatch.setenv("HCC_REGISTER_TOKEN", "")
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(STATIC_DIR),
        portal_auth=fake_portal(),
    )
    return TestClient(app)


def login_admin(client):
    """模拟企业门户 SSO 已写入 cookie。"""
    client.cookies.set("hcc_portal_token", PORTAL_TOKEN)
    return client


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def register(client, **overrides):
    """注册一台机器（契约 4.1 的 register，含 3.1 新增 入职时间 / 设备序列号）。"""
    payload = {
        "机器指纹": "FP-31-A",
        "计算机名": "PC-31-A",
        "操作系统": "Windows 11 专业版",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-31-A0001",
        "托盘版本": "3.7.1",
        "网络": {"IP地址": [{"IP": "192.168.0.31"}]},
    }
    payload.update(overrides)
    body = ok(client.post("/api/agent/register", json=payload))
    return body, payload


def snapshot(payload, day, **overrides):
    """构造某个采集日的完整快照（默认同一套硬件，便于观察差异）。"""
    record = {
        **payload,
        "采集时间": day + " 09:30:02",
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
    record.update(overrides)
    return record


def push(client, token, payload):
    return client.post(
        "/api/agent/push", json=payload, headers={"X-Agent-Token": token}
    )


def heartbeat(client, token, payload):
    return client.post(
        "/api/agent/heartbeat", json=payload, headers={"X-Agent-Token": token}
    )


def machine_of(client, fingerprint):
    return ok(client.get("/api/machines/" + fingerprint))


def machines_map(client):
    return {item["fingerprint"]: item for item in ok(client.get("/api/machines"))["items"]}


# ---------------------------------------------------------------- 人员档案 / 租约
def test_first_login_creates_employee_profile_and_active_lease(tmp_path, monkeypatch):
    """首次登录自动建员工档案 + 使用中租约，first_login_at 有值、onboard_date 正确。"""
    client = build_client(tmp_path, monkeypatch)
    registered, payload = register(client)
    token = registered["agent_token"]

    assert registered["绑定状态"] == "已绑定"
    assert registered["首次登录时间"]
    assert registered["领用时间"] == registered["首次登录时间"]
    assert isinstance(registered["员工ID"], int) and registered["员工ID"] > 0

    # 心跳返回绑定状态（契约 4.1-3）
    beat = ok(heartbeat(client, token, {"机器指纹": payload["机器指纹"]}))
    assert beat["绑定状态"] == "已绑定"

    login_admin(client)
    machine = machine_of(client, "FP-31-A")
    assert machine["onboard_date"] == "2024-03-15"
    assert machine["device_serial"] == "SN-31-A0001"
    assert machine["first_login_at"] == registered["首次登录时间"]
    assert machine["binding_status"] == "已绑定"
    assert machine["unbound_at"] == ""
    assert machine["return_state"] == ""
    assert machine["return_kind"] == ""
    assert machine["pending_return"] is None

    assert len(machine["leases"]) == 1
    lease = machine["leases"][0]
    assert lease["employee_name"] == "张三"
    assert lease["department"] == "开发部"
    assert lease["position"] == "开发工程师"
    assert lease["onboard_date"] == "2024-03-15"
    assert lease["device_serial"] == "SN-31-A0001"
    assert lease["status"] == "使用中"
    assert lease["assigned_at"] == machine["first_login_at"]
    assert lease["released_at"] == ""
    assert lease["release_kind"] == ""

    employee = ok(client.get("/api/employees"))["items"][0]
    assert employee["employee_name"] == "张三"
    assert employee["department"] == "开发部"
    assert employee["position"] == "开发工程师"
    assert employee["onboard_date"] == "2024-03-15"
    assert employee["first_login_at"] == machine["first_login_at"]
    assert employee["status"] == "在职"
    assert employee["machine_count"] == 1
    assert employee["online_count"] == 1


def test_employee_can_bind_two_devices_and_unbind_one_keeps_other(tmp_path, monkeypatch):
    """1:N：同一员工两台设备；解绑其中一台不影响另一台。"""
    client = build_client(tmp_path, monkeypatch)
    registered_a, payload_a = register(
        client, 机器指纹="FP-31-A", 计算机名="PC-31-A", 设备序列号="SN-31-A0001"
    )
    registered_b, payload_b = register(
        client,
        机器指纹="FP-31-B",
        计算机名="PC-31-B",
        设备序列号="SN-31-B0002",
        网络={"IP地址": [{"IP": "192.168.0.32"}]},
    )
    token_a = registered_a["agent_token"]
    token_b = registered_b["agent_token"]
    # 同一姓名 + 部门 → 同一名员工，两台设备各自一条使用中租约
    assert registered_a["员工ID"] == registered_b["员工ID"]

    login_admin(client)
    employees = ok(client.get("/api/employees"))["items"]
    assert len(employees) == 1
    assert employees[0]["machine_count"] == 2
    assert employees[0]["online_count"] == 2

    machine_b_before = machine_of(client, "FP-31-B")
    assert machine_b_before["binding_status"] == "已绑定"
    assert [lease["status"] for lease in machine_b_before["leases"]] == ["使用中"]

    # 只解绑 A
    unbound = ok(client.post("/api/machines/FP-31-A/unbind"))
    assert unbound["binding_status"] == "设备回收"
    assert unbound["employee_name"] == ""
    assert unbound["pending_return"] is None
    assert unbound["leases"][0]["status"] == "已回收"
    assert unbound["leases"][0]["released_at"]
    assert unbound["leases"][0]["release_kind"] == "设备回收"
    # 租约保留历史使用人，便于追溯
    assert unbound["leases"][0]["employee_name"] == "张三"

    machines = machines_map(client)
    assert machines["FP-31-A"]["binding_status"] == "设备回收"
    assert machines["FP-31-A"]["employee_name"] == ""
    assert machines["FP-31-B"]["binding_status"] == "已绑定"
    assert machines["FP-31-B"]["employee_name"] == "张三"

    # B 不受影响：仍可正常推送；A 已回收：409
    assert push(client, token_b, snapshot(payload_b, "2026-11-12")).status_code == 200
    recycled = push(client, token_a, snapshot(payload_a, "2026-11-12"))
    assert recycled.status_code == 409
    assert recycled.json()["detail"] == RECYCLED_DETAIL

    employees = ok(client.get("/api/employees"))["items"]
    assert employees[0]["machine_count"] == 1


# ---------------------------------------------------------------- 配件变更
def test_parts_changes_classifies_memory_disk_and_whole_machine(tmp_path, monkeypatch):
    """两天快照改 内存/磁盘1/设备序列号 → part 分类正确且过滤生效。"""
    client = build_client(tmp_path, monkeypatch)
    registered, payload = register(
        client, 机器指纹="FP-31-PARTS", 计算机名="PC-31-PARTS", 设备序列号="SN-PARTS-0001"
    )
    token = registered["agent_token"]
    day1 = snapshot(payload, "2026-11-10")
    assert push(client, token, day1).status_code == 200

    day2 = snapshot(
        payload,
        "2026-11-11",
        内存="金百达 32GB DDR4 2666MHz（16GB×2）",
        磁盘1="致态 Ti700 1TB",
        设备序列号="SN-PARTS-0002",
    )
    assert push(client, token, day2).status_code == 200

    login_admin(client)
    items = ok(client.get("/api/parts-changes"))["items"]
    assert len(items) == 3
    by_field = {item["field"]: item for item in items}
    assert set(by_field) == {"内存", "磁盘1", "设备序列号"}

    assert by_field["内存"]["part"] == "内存"
    assert by_field["内存"]["old_value"] == "金百达 64GB DDR4 2666MHz（32GB×2）"
    assert by_field["内存"]["new_value"] == "金百达 32GB DDR4 2666MHz（16GB×2）"
    assert by_field["磁盘1"]["part"] == "硬盘"
    assert by_field["磁盘1"]["new_value"] == "致态 Ti700 1TB"
    assert by_field["设备序列号"]["part"] == "整机"
    assert by_field["设备序列号"]["old_value"] == "SN-PARTS-0001"
    assert by_field["设备序列号"]["new_value"] == "SN-PARTS-0002"
    for item in items:
        assert item["hostname"] == "PC-31-PARTS"
        assert item["employee_name"] == "张三"
        assert item["department"] == "开发部"
        assert item["detected_at"]

    # 机器档案同步最新序列号
    assert machine_of(client, "FP-31-PARTS")["device_serial"] == "SN-PARTS-0002"

    # part 过滤
    assert [i["field"] for i in ok(client.get("/api/parts-changes?part=内存"))["items"]] == ["内存"]
    assert [i["field"] for i in ok(client.get("/api/parts-changes?part=硬盘"))["items"]] == ["磁盘1"]
    assert [i["field"] for i in ok(client.get("/api/parts-changes?part=整机"))["items"]] == ["设备序列号"]
    assert ok(client.get("/api/parts-changes?part=显卡"))["items"] == []


# ---------------------------------------------------------------- 解除绑定 / 409
def test_unbind_marks_recycled_and_agent_gets_409(tmp_path, monkeypatch):
    """解除绑定 → 设备回收；pending_return=null；push/heartbeat 409。"""
    client = build_client(tmp_path, monkeypatch)
    registered, payload = register(
        client, 机器指纹="FP-31-UNBIND", 计算机名="PC-31-UNBIND"
    )
    token = registered["agent_token"]
    login_admin(client)

    # 非法回收类型 422、机器不存在 404（契约错误码约定）
    bad_kind = client.post("/api/machines/FP-31-UNBIND/unbind", json={"kind": "不存在的类型"})
    assert bad_kind.status_code == 422
    assert client.post("/api/machines/FP-NOT-EXIST/unbind").status_code == 404

    item = ok(client.post("/api/machines/FP-31-UNBIND/unbind"))
    assert item["binding_status"] == "设备回收"
    assert item["employee_name"] == ""
    assert item["department"] == ""
    assert item["position"] == ""
    assert item["onboard_date"] == ""
    assert item["unbound_at"]
    assert item["return_state"] == ""
    assert item["return_kind"] == ""
    assert item["pending_return"] is None
    lease = item["leases"][0]
    assert lease["status"] == "已回收"
    assert lease["release_kind"] == "设备回收"
    assert lease["released_at"]

    listed = machines_map(client)
    assert listed["FP-31-UNBIND"]["binding_status"] == "设备回收"
    assert listed["FP-31-UNBIND"]["employee_name"] == ""
    assert listed["FP-31-UNBIND"]["pending_return"] is None

    pushed = push(client, token, snapshot(payload, "2026-11-12"))
    assert pushed.status_code == 409
    assert pushed.json()["detail"] == RECYCLED_DETAIL
    beat = heartbeat(client, token, {"机器指纹": "FP-31-UNBIND"})
    assert beat.status_code == 409
    assert beat.json()["detail"] == RECYCLED_DETAIL


# ---------------------------------------------------------------- 归还 / 验收
@pytest.mark.parametrize(
    "kind,binding_status,lease_status",
    [
        ("离职设备归还", "离职设备回收", "离职回收"),
        ("设备归还", "设备正常归还", "已归还"),
    ],
)
def test_return_request_accept_flow(tmp_path, monkeypatch, kind, binding_status, lease_status):
    """归还申请 → 待验收面板 → 确认验收 → 解绑标记；重复验收 409。"""
    client = build_client(tmp_path, monkeypatch)
    fingerprint = "FP-31-RET"
    hostname = "PC-31-RET"
    registered, payload = register(
        client,
        机器指纹=fingerprint,
        计算机名=hostname,
        姓名="王五",
        部门="财务部",
        职务="会计",
        入职时间="2023-08-01",
        设备序列号="SN-RET-0009",
    )
    token = registered["agent_token"]

    request_payload = {
        "机器指纹": fingerprint,
        "类型": kind,
        "姓名": "王五",
        "部门": "财务部",
        "计算机名": hostname,
    }
    submitted = client.post(
        "/api/agent/return-request", json=request_payload,
        headers={"X-Agent-Token": token},
    )
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["状态"] == "待验收"
    assert body["类型"] == kind
    assert isinstance(body["id"], int) and body["id"] > 0
    assert body["提交时间"]

    # 同一设备已有待验收申请 → 幂等返回同一条
    again = client.post(
        "/api/agent/return-request", json=request_payload,
        headers={"X-Agent-Token": token},
    )
    assert again.status_code == 200
    assert again.json()["id"] == body["id"]

    # agent 查询（GET 不做 409，返回当前申请）
    state = ok(client.get(
        "/api/agent/return-request?fingerprint=" + fingerprint,
        headers={"X-Agent-Token": token},
    ))["item"]
    assert state["status"] == "待验收"
    assert state["kind"] == kind
    assert state["状态"] == "待验收"

    login_admin(client)
    machine = machine_of(client, fingerprint)
    assert machine["return_state"] == "待验收"
    assert machine["return_kind"] == kind
    assert machine["pending_return"]["id"] == body["id"]
    assert machine["pending_return"]["kind"] == kind
    assert machine["pending_return"]["status"] == "待验收"

    # 管理端「待验收归还」面板：契约 4.2-7 的字段齐全
    panel = ok(client.get("/api/return-requests", params={"status": "待验收"}))
    assert len(panel["items"]) == 1
    entry = panel["items"][0]
    for key in (
        "id", "fingerprint", "hostname", "kind", "employee_name", "department",
        "position", "submitted_at", "status", "accepted_at", "accepted_by",
        "device_serial",
    ):
        assert key in entry
    assert entry["id"] == body["id"]
    assert entry["fingerprint"] == fingerprint
    assert entry["hostname"] == hostname
    assert entry["device_serial"] == "SN-RET-0009"
    assert entry["position"] == "会计"
    assert entry["employee_name"] == "王五"
    assert entry["status"] == "待验收"
    assert entry["accepted_at"] == ""
    assert entry["accepted_by"] == ""
    assert ok(client.get("/api/overview"))["pending_returns"] == 1

    # 确认验收：验收人取门户 display_name
    accepted = ok(client.post("/api/return-requests/%d/accept" % body["id"]))
    assert accepted["request"]["status"] == "已验收"
    assert accepted["request"]["accepted_by"] == DISPLAY_NAME
    assert accepted["request"]["accepted_at"]
    machine_after = accepted["machine"]
    assert machine_after["binding_status"] == binding_status
    assert machine_after["employee_name"] == ""
    assert machine_after["return_state"] == ""
    assert machine_after["return_kind"] == ""
    assert machine_after["pending_return"] is None
    lease = machine_after["leases"][0]
    assert lease["status"] == lease_status
    assert lease["release_kind"] == binding_status
    assert lease["released_at"]

    # 列表 / 详情同步
    listed = machines_map(client)
    assert listed[fingerprint]["binding_status"] == binding_status
    done = ok(client.get("/api/return-requests", params={"status": "已验收"}))
    assert [item["id"] for item in done["items"]] == [body["id"]]
    assert done["items"][0]["accepted_by"] == DISPLAY_NAME
    assert ok(client.get("/api/overview"))["pending_returns"] == 0

    # 重复验收 409、申请不存在 404
    duplicate = client.post("/api/return-requests/%d/accept" % body["id"])
    assert duplicate.status_code == 409
    assert "已验收" in duplicate.json()["detail"]
    assert client.post("/api/return-requests/999999/accept").status_code == 404

    # 设备已回收：agent 的 push / heartbeat / 归还申请 POST 均 409
    for path, request in (
        ("/api/agent/push", snapshot(payload, "2026-11-12")),
        ("/api/agent/heartbeat", {"机器指纹": fingerprint}),
        ("/api/agent/return-request", request_payload),
    ):
        response = client.post(path, json=request, headers={"X-Agent-Token": token})
        assert response.status_code == 409, (path, response.text)
        assert response.json()["detail"] == RECYCLED_DETAIL

    # 契约口径：GET /api/agent/return-request 不做 409，仍返回（已验收）申请状态
    state = ok(client.get(
        "/api/agent/return-request?fingerprint=" + fingerprint,
        headers={"X-Agent-Token": token},
    ))["item"]
    assert state["status"] == "已验收"
    assert state["状态"] == "已验收"
    assert state["类型"] == kind


# ---------------------------------------------------------------- 换人重绑
def test_register_with_original_token_rebinds_after_unbind(tmp_path, monkeypatch):
    """解绑/验收后原令牌 register 可重新绑定（换人），租约与员工档案随之切换。"""
    client = build_client(tmp_path, monkeypatch)
    fingerprint = "FP-31-REBIND"
    registered, payload = register(
        client,
        机器指纹=fingerprint,
        计算机名="PC-31-REBIND",
        姓名="张三",
        部门="开发部",
        职务="开发工程师",
        入职时间="2024-03-15",
        设备序列号="SN-REBIND-01",
    )
    old_token = registered["agent_token"]
    old_employee_id = registered["员工ID"]

    login_admin(client)
    assert client.post("/api/machines/%s/unbind" % fingerprint).status_code == 200
    assert push(client, old_token, snapshot(payload, "2026-11-12")).status_code == 409

    rebind_payload = {
        **payload,
        "姓名": "李四",
        "部门": "财务部",
        "职务": "会计",
        "入职时间": "2025-01-02",
        "设备序列号": "SN-REBIND-02",
    }
    rebound = client.post(
        "/api/agent/register", json=rebind_payload,
        headers={"X-Agent-Token": old_token},
    )
    assert rebound.status_code == 200, rebound.text
    body = rebound.json()
    assert body["agent_token"] == old_token
    assert body["绑定状态"] == "已绑定"
    assert body["员工ID"] != old_employee_id
    assert body["首次登录时间"]

    machine = machine_of(client, fingerprint)
    assert machine["employee_name"] == "李四"
    assert machine["department"] == "财务部"
    assert machine["position"] == "会计"
    assert machine["onboard_date"] == "2025-01-02"
    assert machine["device_serial"] == "SN-REBIND-02"
    assert machine["binding_status"] == "已绑定"
    assert machine["unbound_at"] == ""
    assert machine["pending_return"] is None

    leases = machine["leases"]
    assert len(leases) == 2
    assert leases[0]["employee_name"] == "李四"
    assert leases[0]["status"] == "使用中"
    assert leases[0]["device_serial"] == "SN-REBIND-02"
    assert leases[1]["employee_name"] == "张三"
    assert leases[1]["status"] == "已回收"
    assert leases[1]["released_at"]

    employees = {e["employee_name"]: e for e in ok(client.get("/api/employees"))["items"]}
    assert employees["李四"]["onboard_date"] == "2025-01-02"
    assert employees["李四"]["machine_count"] == 1
    assert employees["张三"]["machine_count"] == 0

    # 重绑后可以继续采集
    assert push(client, old_token, snapshot(rebind_payload, "2026-11-12")).status_code == 200


# ---------------------------------------------------------------- 残留申请清理（修复回归）
def test_unbind_cancels_stale_return_request_and_protects_new_binding(tmp_path, monkeypatch):
    """提交归还→直接解除绑定→申请「已取消」、pending_return/概览归零；换人重绑后旧申请不可验收。"""
    client = build_client(tmp_path, monkeypatch)
    fingerprint = "FP-31-STALE"
    hostname = "PC-31-STALE"
    registered, payload = register(
        client,
        机器指纹=fingerprint,
        计算机名=hostname,
        姓名="张三",
        部门="开发部",
        职务="开发工程师",
        入职时间="2024-03-15",
        设备序列号="SN-STALE-01",
    )
    token = registered["agent_token"]
    submitted = ok(client.post(
        "/api/agent/return-request",
        json={"机器指纹": fingerprint, "类型": "离职设备归还",
              "姓名": "张三", "部门": "开发部", "计算机名": hostname},
        headers={"X-Agent-Token": token},
    ))
    stale_id = submitted["id"]

    login_admin(client)
    # 管理员不走「确认验收」，直接点「解除绑定」
    unbound = ok(client.post("/api/machines/%s/unbind" % fingerprint))
    assert unbound["binding_status"] == "设备回收"
    assert unbound["pending_return"] is None
    assert unbound["return_state"] == ""
    assert ok(client.get("/api/overview"))["pending_returns"] == 0
    assert ok(client.get("/api/return-requests", params={"status": "待验收"}))["items"] == []

    # 无状态列表里该条已置「已取消」，accepted_by 记录操作人（门户 display_name）
    stale = next(
        item for item in ok(client.get("/api/return-requests"))["items"]
        if item["id"] == stale_id
    )
    assert stale["status"] == "已取消"
    assert stale["accepted_by"] == DISPLAY_NAME
    assert stale["accepted_at"]

    # 换人重绑成功
    rebind_payload = {
        **payload,
        "姓名": "李四",
        "部门": "财务部",
        "职务": "会计",
        "入职时间": "2025-01-02",
        "设备序列号": "SN-STALE-02",
    }
    rebound = ok(client.post(
        "/api/agent/register", json=rebind_payload,
        headers={"X-Agent-Token": token},
    ))
    assert rebound["绑定状态"] == "已绑定"

    # 旧申请再验收 → 409（换绑防御），新绑定不受影响
    conflict = client.post("/api/return-requests/%d/accept" % stale_id)
    assert conflict.status_code == 409
    machine = machine_of(client, fingerprint)
    assert machine["binding_status"] == "已绑定"
    assert machine["employee_name"] == "李四"
    assert machine["pending_return"] is None

    # 新使用人正常提交/验收不受影响
    new_submitted = ok(client.post(
        "/api/agent/return-request",
        json={"机器指纹": fingerprint, "类型": "设备归还",
              "姓名": "李四", "部门": "财务部", "计算机名": hostname},
        headers={"X-Agent-Token": token},
    ))
    assert new_submitted["id"] != stale_id
    assert new_submitted["状态"] == "待验收"
    accepted = ok(client.post("/api/return-requests/%d/accept" % new_submitted["id"]))
    assert accepted["machine"]["binding_status"] == "设备正常归还"
    assert accepted["machine"]["employee_name"] == ""
    assert accepted["request"]["accepted_by"] == DISPLAY_NAME
    assert ok(client.get("/api/overview"))["pending_returns"] == 0


def test_startup_repairs_stale_pending_return_requests(tmp_path):
    """启动自愈：历史脏数据（设备已回收但申请仍待验收）在重新打开库时置「已取消」，正常待验收不动。"""
    import pytest

    from server.store import Store

    db_path = tmp_path / "hcc.db"
    store = Store(str(db_path))
    stale_payload = {
        "机器指纹": "FP-STALE-DIRTY", "计算机名": "PC-STALE-DIRTY",
        "姓名": "张三", "部门": "开发部", "职务": "开发工程师",
        "入职时间": "2024-03-15", "设备序列号": "SN-DIRTY",
    }
    store.register_machine(stale_payload, "token-dirty")
    stale = store.submit_return_request(
        {"机器指纹": "FP-STALE-DIRTY", "类型": "离职设备归还"}
    )
    # 模拟修复前版本的脏数据：机器已被回收/清人，但申请仍挂在待验收
    with store.connect() as conn:
        conn.execute(
            "UPDATE machines SET binding_status='设备回收', employee_name='', "
            "return_state='待验收', return_kind='离职设备归还' WHERE fingerprint=?",
            ("FP-STALE-DIRTY",),
        )

    normal_payload = {
        "机器指纹": "FP-NORMAL-PENDING", "计算机名": "PC-NORMAL-PENDING",
        "姓名": "王五", "部门": "财务部", "职务": "会计",
        "入职时间": "2023-08-01", "设备序列号": "SN-NORMAL",
    }
    store.register_machine(normal_payload, "token-normal")
    normal = store.submit_return_request(
        {"机器指纹": "FP-NORMAL-PENDING", "类型": "设备归还"}
    )

    # 重新打开/升级数据库（init_db 内启动自愈）
    repaired_store = Store(str(db_path))
    repaired = next(
        item for item in repaired_store.return_requests()
        if item["id"] == stale["id"]
    )
    assert repaired["status"] == "已取消"
    assert repaired["accepted_by"] == "系统升级清理"
    assert repaired["accepted_at"]
    assert repaired_store.machine("FP-STALE-DIRTY")["return_state"] == ""
    with pytest.raises(ValueError):
        repaired_store.accept_return_request(stale["id"], "管理员")

    # 数据一致的正常待验收申请不能被误清
    remaining = next(
        item for item in repaired_store.return_requests(status="待验收")
        if item["id"] == normal["id"]
    )
    assert remaining["status"] == "待验收"


# ---------------------------------------------------------------- P2 领用/激活时间口径
def test_p2_rebind_after_unbind_assigns_now_and_keeps_device_first_login(tmp_path, monkeypatch):
    """路径1：unbind → 新员工原 token register（契约 §3 新口径）。

    李四领用时间 = 本次登录时间（≠张三首次 t1），设备 first_login_at 仍 = t1；
    张三旧租约保持 unbind 的既有行为（已回收 / release_kind=设备回收）；
    李四同人重复 register 领用时间不变、不新建租约。
    """
    client = build_client(tmp_path, monkeypatch)
    fingerprint = "FP-P2-UNBIND"
    hostname = "PC-P2-UNBIND"
    first, payload = register(
        client,
        机器指纹=fingerprint,
        计算机名=hostname,
        姓名="张三",
        部门="开发部",
        职务="开发工程师",
        入职时间="2024-03-15",
        设备序列号="SN-P2-01",
    )
    token = first["agent_token"]
    t1 = first["首次登录时间"]
    # 首次绑定场景：领用时间 == 设备首次登录时间
    assert first["领用时间"] == t1

    login_admin(client)
    unbound = ok(client.post("/api/machines/%s/unbind" % fingerprint))
    assert unbound["leases"][0]["status"] == "已回收"
    assert unbound["leases"][0]["release_kind"] == "设备回收"

    # 等 1 秒，让「本次登录时间」与 t1 落在不同秒，断言才有区分度
    time.sleep(1.05)
    before = time.strftime("%Y-%m-%d %H:%M:%S")
    rebind_payload = {
        **payload,
        "姓名": "李四",
        "部门": "财务部",
        "职务": "会计",
        "入职时间": "2025-01-02",
        "设备序列号": "SN-P2-02",
    }
    second = ok(client.post(
        "/api/agent/register", json=rebind_payload,
        headers={"X-Agent-Token": token},
    ))
    after = time.strftime("%Y-%m-%d %H:%M:%S")
    t2 = second["领用时间"]
    assert t2 != t1, "换人重绑后领用时间必须取本次登录时间，不能复用设备旧 first_login_at"
    assert before <= t2 <= after, "领用时间应约等于本次注册时间"
    assert second["首次登录时间"] == t1, "设备级激活时间不因换人重置"

    machine = machine_of(client, fingerprint)
    assert machine["first_login_at"] == t1
    assert machine["binding_status"] == "已绑定"
    leases = machine["leases"]
    assert len(leases) == 2
    new_lease, old_lease = leases[0], leases[1]
    assert new_lease["employee_name"] == "李四"
    assert new_lease["status"] == "使用中"
    assert new_lease["assigned_at"] == t2
    assert old_lease["employee_name"] == "张三"
    # 路径1：旧租约是 unbind 关闭的，保持 已回收/设备回收，不是换绑
    assert old_lease["status"] == "已回收"
    assert old_lease["release_kind"] == "设备回收"
    assert old_lease["released_at"]

    employees = {e["employee_name"]: e for e in ok(client.get("/api/employees"))["items"]}
    assert employees["李四"]["first_login_at"] == t2
    assert employees["张三"]["first_login_at"] == t1

    # 李四同人重复 register：领用时间不变、不新建租约
    again = ok(client.post(
        "/api/agent/register", json=rebind_payload,
        headers={"X-Agent-Token": token},
    ))
    assert again["领用时间"] == t2
    machine_again = machine_of(client, fingerprint)
    assert len(machine_again["leases"]) == 2
    assert machine_again["leases"][0]["assigned_at"] == t2
    assert machine_again["first_login_at"] == t1


def test_p2_direct_employee_switch_closes_old_lease_as_transfer(tmp_path, monkeypatch):
    """路径2：不先 unbind，直接换人 register（契约 §3 新口径）。

    旧租约 = 已归还 / release_kind=换绑；新租约使用中 assigned_at=本次登录时间；
    设备 first_login_at 不重置；同人重复 register 不新建租约。
    """
    client = build_client(tmp_path, monkeypatch)
    fingerprint = "FP-P2-SWITCH"
    hostname = "PC-P2-SWITCH"
    first, payload = register(
        client,
        机器指纹=fingerprint,
        计算机名=hostname,
        姓名="张三",
        部门="开发部",
        职务="开发工程师",
        入职时间="2024-03-15",
        设备序列号="SN-P2-01",
    )
    token = first["agent_token"]
    t1 = first["首次登录时间"]
    login_admin(client)
    assert machine_of(client, fingerprint)["leases"][0]["status"] == "使用中"

    time.sleep(1.05)
    before = time.strftime("%Y-%m-%d %H:%M:%S")
    switch_payload = {
        **payload,
        "姓名": "王五",
        "部门": "运营部",
        "职务": "运营专员",
        "入职时间": "2025-02-03",
        "设备序列号": "SN-P2-03",
    }
    second = ok(client.post(
        "/api/agent/register", json=switch_payload,
        headers={"X-Agent-Token": token},
    ))
    after = time.strftime("%Y-%m-%d %H:%M:%S")
    t2 = second["领用时间"]
    assert t2 != t1
    assert before <= t2 <= after
    assert second["首次登录时间"] == t1

    machine = machine_of(client, fingerprint)
    assert machine["first_login_at"] == t1
    assert machine["binding_status"] == "已绑定"
    assert machine["employee_name"] == "王五"
    leases = machine["leases"]
    assert len(leases) == 2
    new_lease, old_lease = leases[0], leases[1]
    assert new_lease["employee_name"] == "王五"
    assert new_lease["status"] == "使用中"
    assert new_lease["assigned_at"] == t2
    assert old_lease["employee_name"] == "张三"
    assert old_lease["status"] == "已归还"
    assert old_lease["release_kind"] == "换绑"
    assert old_lease["released_at"]

    employees = {e["employee_name"]: e for e in ok(client.get("/api/employees"))["items"]}
    assert employees["王五"]["first_login_at"] == t2
    assert employees["张三"]["first_login_at"] == t1
    assert employees["张三"]["machine_count"] == 0

    # 王五同人重复 register：领用时间不变、不新建租约
    again = ok(client.post(
        "/api/agent/register", json=switch_payload,
        headers={"X-Agent-Token": token},
    ))
    assert again["领用时间"] == t2
    machine_again = machine_of(client, fingerprint)
    assert len(machine_again["leases"]) == 2
    assert machine_again["leases"][0]["assigned_at"] == t2
    assert machine_again["first_login_at"] == t1


# ---------------------------------------------------------------- 端到端全链路
def test_e2e_31_full_chain(tmp_path, monkeypatch):
    """注册(入职/序列号)→推送 day1/day2→配件变更→归还→待验收→验收→409→原 token 重绑。"""
    client = build_client(tmp_path, monkeypatch)
    fingerprint = "FP-E2E-31"
    hostname = "PC-E2E-31"
    registered, payload = register(
        client,
        机器指纹=fingerprint,
        计算机名=hostname,
        姓名="赵六",
        部门="运营部",
        职务="运营专员",
        入职时间="2026-10-08",
        设备序列号="SN-E2E-31",
    )
    token = registered["agent_token"]
    assert registered["绑定状态"] == "已绑定"
    assert registered["首次登录时间"] and registered["领用时间"]

    # day1 / day2 推送（内存 + 磁盘 + 序列号变化）
    assert push(client, token, snapshot(payload, "2026-11-10")).status_code == 200
    assert push(
        client, token,
        snapshot(
            payload,
            "2026-11-11",
            内存="金百达 32GB DDR4 2666MHz（16GB×2）",
            磁盘1="致态 Ti700 1TB",
            设备序列号="SN-E2E-32",
        ),
    ).status_code == 200

    login_admin(client)
    parts = ok(client.get("/api/parts-changes", params={"part": "内存"}))["items"]
    assert len(parts) == 1
    assert parts[0]["field"] == "内存"
    assert parts[0]["part"] == "内存"
    assert parts[0]["hostname"] == hostname

    # 提交归还申请
    submitted = ok(client.post(
        "/api/agent/return-request",
        json={"机器指纹": fingerprint, "类型": "离职设备归还",
              "姓名": "赵六", "部门": "运营部", "计算机名": hostname},
        headers={"X-Agent-Token": token},
    ))
    assert submitted["状态"] == "待验收"
    request_id = submitted["id"]

    # 待验收面板
    panel = ok(client.get("/api/return-requests", params={"status": "待验收"}))
    panel_entry = next(item for item in panel["items"] if item["id"] == request_id)
    assert panel_entry["device_serial"] == "SN-E2E-32"
    assert panel_entry["position"] == "运营专员"
    assert ok(client.get("/api/overview"))["pending_returns"] == 1

    # 确认验收
    accepted = ok(client.post("/api/return-requests/%d/accept" % request_id))
    assert accepted["machine"]["binding_status"] == "离职设备回收"
    assert accepted["machine"]["employee_name"] == ""
    assert accepted["request"]["accepted_by"] == DISPLAY_NAME

    # 回收后 agent 409（push / heartbeat / 归还申请 POST）
    assert push(client, token, snapshot(payload, "2026-11-12")).status_code == 409
    assert heartbeat(client, token, {"机器指纹": fingerprint}).status_code == 409
    assert client.post(
        "/api/agent/return-request",
        json={"机器指纹": fingerprint, "类型": "设备归还"},
        headers={"X-Agent-Token": token},
    ).status_code == 409

    # 原 token 重新注册（换人）→ 重新绑定成功
    rebind_payload = {
        **payload,
        "姓名": "孙七",
        "部门": "运营部",
        "职务": "运营助理",
        "入职时间": "2026-11-01",
        "设备序列号": "SN-E2E-33",
    }
    rebound = ok(client.post(
        "/api/agent/register", json=rebind_payload,
        headers={"X-Agent-Token": token},
    ))
    assert rebound["绑定状态"] == "已绑定"
    assert rebound["agent_token"] == token
    machine = machine_of(client, fingerprint)
    assert machine["employee_name"] == "孙七"
    assert machine["binding_status"] == "已绑定"
    assert machine["device_serial"] == "SN-E2E-33"
    assert machine["pending_return"] is None
    # P2 新口径：设备级激活时间不因换人重置；新租约领用时间=本次 register 返回的领用时间
    assert rebound["首次登录时间"] == registered["首次登录时间"]
    assert machine["first_login_at"] == registered["首次登录时间"]
    assert machine["leases"][0]["employee_name"] == "孙七"
    assert machine["leases"][0]["assigned_at"] == rebound["领用时间"]
    assert push(client, token, snapshot(rebind_payload, "2026-11-12")).status_code == 200
    assert ok(client.get("/api/overview"))["pending_returns"] == 0


# ---------------------------------------------------------------- 老库迁移
def test_legacy_database_migrates_and_backfills_employee_lease(tmp_path):
    """老库（3.0 的 machines 表）升级到 3.1：幂等加列，并补建员工档案与使用中租约。"""
    import sqlite3

    from server.store import Store

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE machines (
            fingerprint      TEXT PRIMARY KEY,
            hostname         TEXT NOT NULL DEFAULT '',
            os               TEXT NOT NULL DEFAULT '',
            employee_name    TEXT NOT NULL DEFAULT '',
            department       TEXT NOT NULL DEFAULT '',
            position         TEXT NOT NULL DEFAULT '',
            agent_version    TEXT NOT NULL DEFAULT '',
            first_seen       TEXT NOT NULL,
            last_seen        TEXT NOT NULL,
            last_push_at     TEXT NOT NULL DEFAULT '',
            last_ip          TEXT NOT NULL DEFAULT '',
            last_status      TEXT NOT NULL DEFAULT '正常',
            enabled          INTEGER NOT NULL DEFAULT 1,
            disabled_at      TEXT NOT NULL DEFAULT '',
            config_json      TEXT NOT NULL DEFAULT '{}',
            token            TEXT NOT NULL,
            updated_at       TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """
        INSERT INTO machines(
            fingerprint, hostname, os, employee_name, department, position,
            agent_version, first_seen, last_seen, last_push_at, last_ip,
            last_status, enabled, disabled_at, config_json, token, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            "FP-LEGACY", "PC-LEGACY", "Windows 10 专业版", "老员工", "开发部",
            "开发工程师", "3.0.1", "2026-01-05 09:00:00", "2026-01-06 09:00:00",
            "2026-01-06 09:00:00", "192.168.0.9", "正常", 1, "", "{}",
            "legacy-token", "2026-01-06 09:00:00",
        ),
    )
    conn.commit()
    conn.close()

    store = Store(str(db_path))
    machine = store.machine("FP-LEGACY")
    assert machine["binding_status"] == "已绑定"
    assert machine["first_login_at"] == "2026-01-05 09:00:00"
    assert machine["onboard_date"] == ""
    assert machine["device_serial"] == ""
    assert machine["pending_return"] is None
    assert len(machine["leases"]) == 1
    lease = machine["leases"][0]
    assert lease["employee_name"] == "老员工"
    assert lease["status"] == "使用中"
    assert lease["assigned_at"] == "2026-01-05 09:00:00"

    employees = store.employees()
    assert len(employees) == 1
    assert employees[0]["employee_name"] == "老员工"
    assert employees[0]["machine_count"] == 1

    # 迁移可重复执行，不重复建档案/租约
    store.init_db()
    assert len(store.machine("FP-LEGACY")["leases"]) == 1
    assert len(store.employees()) == 1


# ---------------------------------------------------------------- Web 静态契约
def test_static_pages_wire_31_features():
    """契约第 6 节：配件更换页、待验收面板、解绑/验收按钮、3.1 静态资源版本。"""
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    assert 'data-view="parts"' in index
    assert "配件更换" in index
    assert "待验收归还" in index
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index

    assert "/api/parts-changes" in app_js
    assert "/unbind" in app_js
    assert "/accept" in app_js
    assert "/api/return-requests?status=" in app_js
    assert "待验收" in app_js

