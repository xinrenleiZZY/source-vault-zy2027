# -*- coding: utf-8 -*-
"""HCC 3.6 人员删除 / 归还状态机 / 机器历史轨迹 / 更新卡顿修复验收测试。

覆盖契约 docs/HCC-3.6-回收状态机与历史契约.md：
- A 人员删除：软删除、默认列表过滤、include_deleted、租约历史保留、有在绑设备 409、
  404、401/403；
- B `/api/agent/state`：字段完整、已绑定/待验收/设备回收/离职设备回收/设备正常归还/
  已取消映射、鉴权 403/404/422/410；
- D 机器 timeline：七类事件、倒序、detail/tone、详情保留 leases/return_requests/
  first_login_at；已删除机器无详情；
- C 客户端（mock，不弹 Tk）：profile 新默认值、api_client.agent_state、merge_agent_state
  四序列、409→等待→重登、等待期拦截采集/资料/归还/更新、手动 submit→等待、
  更新菜单回调不阻塞、_finish_after_update 幂等 + 看门狗、等待窗无 Tk 安全降级；
- Web 静态：人员删除按钮/DELETE、列名「首次登录（激活）」、机器历史轨迹按钮/timelineModal、
  app.js timeline 渲染、?v=3.7.1（无 -boot）。

全部 TestClient + fake PortalAuth + 临时 SQLite/APPDATA，不联网、不启动真实托盘。
"""
import json
import os
import pathlib
import threading
import time

import pytest
from fastapi.testclient import TestClient

from collector import agent as agent_module
from collector import api_client, profile_store
from server.api import create_app
from server.portal_auth import PortalAuth

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "server" / "static"


# ---------------------------------------------------------------- 测试环境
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
        exchange_provider=lambda code: {"access_token": "portal-jwt"},
    )


def build_app(tmp_path, monkeypatch, roles=None):
    monkeypatch.delenv("HCC_LEDGER_PATH", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    app = create_app(
        db_path=str(tmp_path / "hcc.db"),
        artifact_dir=str(tmp_path / "artifacts"),
        static_dir=str(STATIC_DIR),
        portal_auth=fake_portal(roles),
    )
    return app, TestClient(app)


def login_admin(client):
    client.cookies.set("hcc_portal_token", "portal-jwt")
    return client


def ok(response, code=200):
    assert response.status_code == code, response.text
    return response.json()


def employee_payload(fingerprint, name, department="开发部", position="开发工程师"):
    return {
        "机器指纹": fingerprint,
        "计算机名": "PC-" + fingerprint,
        "姓名": name,
        "部门": department,
        "职务": position,
        "入职时间": "2024-03-15",
        "设备序列号": "SN-" + fingerprint,
        "托盘版本": "3.7.1",
    }


def employees_by_name(client, include_deleted=True):
    params = {"include_deleted": "1"} if include_deleted else None
    items = ok(client.get("/api/employees", params=params))["items"]
    return {item["employee_name"]: item for item in items}


def agent_state(client, fingerprint, token):
    return client.get(
        "/api/agent/state",
        params={"fingerprint": fingerprint},
        headers={"X-Agent-Token": token},
    )


# ---------------------------------------------------------------- A. 人员删除
def test_employee_soft_delete_without_bound_device(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    store = app.state.store
    payload = employee_payload("FP-EMP-1", "张三")
    registered = ok(client.post("/api/agent/register", json=payload))
    assert registered["agent_token"]
    # 释放绑定：人员保留、设备标记回收、租约关闭但历史保留
    ok(client.post("/api/machines/FP-EMP-1/unbind"))

    employee = employees_by_name(client)["张三"]
    assert employee["machine_count"] == 0
    assert employee["status"] == "在职"

    deleted = ok(client.delete("/api/employees/%d" % employee["id"]))
    assert deleted == {"status": "deleted", "name": "张三"}

    # 默认列表不再返回；include_deleted=1 可见软删除状态
    assert "张三" not in employees_by_name(client, include_deleted=False)
    archived = employees_by_name(client, include_deleted=True)["张三"]
    assert archived["status"] == "已删除"
    assert archived["machine_count"] == 0

    # 租约历史保留（机器轨迹/审计用），机器本身仍在（设备回收）
    machine = ok(client.get("/api/machines/FP-EMP-1"))
    assert machine["binding_status"] == "设备回收"
    assert machine["leases"][0]["employee_name"] == "张三"
    assert machine["leases"][0]["department"] == "开发部"
    # store 层默认过滤、include_deleted 包含
    assert [row["employee_name"] for row in store.employees()] == []
    assert [row["status"] for row in store.employees(include_deleted=True)] == ["已删除"]


def test_employee_delete_blocked_by_bound_device(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    store = app.state.store
    ok(client.post("/api/agent/register",
                   json=employee_payload("FP-EMP-2", "李四", "IT部")))
    employee = employees_by_name(client)["李四"]
    assert employee["machine_count"] == 1

    blocked = client.delete("/api/employees/%d" % employee["id"])
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert "1 台设备" in detail and "解除绑定" in detail

    # 数据不变
    still = employees_by_name(client)
    assert still["李四"]["status"] == "在职"
    assert still["李四"]["machine_count"] == 1
    machine = ok(client.get("/api/machines/FP-EMP-2"))
    assert machine["employee_name"] == "李四"
    assert store.employees(include_deleted=True)[0]["status"] == "在职"


def test_employee_delete_permissions_and_missing(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    # 未登录 → 401
    assert client.get("/api/employees").status_code == 401
    assert client.delete("/api/employees/1").status_code == 401

    login_admin(client)
    assert client.delete("/api/employees/999999").status_code == 404

    app2, client2 = build_app(tmp_path / "denied", monkeypatch, roles=["user"])
    login_admin(client2)
    denied = client2.get("/api/employees")
    assert denied.status_code == 403
    assert "无权" in denied.json()["detail"]
    assert client2.delete("/api/employees/1").status_code == 403


# ---------------------------------------------------------------- B. /api/agent/state
def _state_setup(app):
    """构造六种状态的机器，返回 {state_name: (fingerprint, token)}。"""
    store = app.state.store
    tokens = {}

    def register(fingerprint, name="张三", department="开发部"):
        payload = employee_payload(fingerprint, name, department)
        result = store.register_machine(payload, "tok-" + fingerprint)
        tokens[result["机器指纹"]] = result["agent_token"]

    register("FP-ST-BOUND")
    register("FP-ST-PENDING", "待验收人")
    store.submit_return_request({"机器指纹": "FP-ST-PENDING", "类型": "设备归还"})

    register("FP-ST-RECYCLED", "回收人")
    store.unbind_machine("FP-ST-RECYCLED", "设备回收", "管理员")

    register("FP-ST-RESIGN", "离职人", "财务部")
    request = store.submit_return_request(
        {"机器指纹": "FP-ST-RESIGN", "类型": "离职设备归还"})
    store.accept_return_request(request["id"], "管理员")

    register("FP-ST-NORMAL", "正常归还人", "运营部")
    request = store.submit_return_request(
        {"机器指纹": "FP-ST-NORMAL", "类型": "设备归还"})
    store.accept_return_request(request["id"], "管理员")

    register("FP-ST-CANCELLED", "取消人", "采购部")
    store.submit_return_request({"机器指纹": "FP-ST-CANCELLED", "类型": "设备归还"})
    store.unbind_machine("FP-ST-CANCELLED", "设备回收", "管理员")
    return tokens


def test_agent_state_mappings_and_fields(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    tokens = _state_setup(app)

    expected_keys = {
        "机器指纹", "计算机名", "绑定状态", "归还状态", "归还类型",
        "归还申请时间", "待验收", "需要等待验收", "需要重新登录", "资料完整",
        "服务器时间",
    }

    bound = ok(agent_state(client, "FP-ST-BOUND", tokens["FP-ST-BOUND"]))
    assert set(bound) == expected_keys
    assert bound["绑定状态"] == "已绑定"
    assert bound["归还状态"] == "" and bound["归还类型"] == ""
    assert bound["归还申请时间"] == ""
    assert bound["待验收"] is False
    assert bound["需要等待验收"] is False
    assert bound["需要重新登录"] is False
    assert bound["资料完整"] is True
    assert bound["服务器时间"]

    pending = ok(agent_state(client, "FP-ST-PENDING", tokens["FP-ST-PENDING"]))
    assert pending["绑定状态"] == "已绑定"
    assert pending["归还状态"] == "待验收"
    assert pending["归还类型"] == "设备归还"
    assert pending["归还申请时间"]
    assert pending["待验收"] is True
    assert pending["需要等待验收"] is True
    assert pending["需要重新登录"] is False

    recycled = ok(agent_state(client, "FP-ST-RECYCLED", tokens["FP-ST-RECYCLED"]))
    assert recycled["绑定状态"] == "设备回收"
    assert recycled["归还状态"] == ""
    assert recycled["待验收"] is False
    assert recycled["需要等待验收"] is True
    assert recycled["需要重新登录"] is True

    resign = ok(agent_state(client, "FP-ST-RESIGN", tokens["FP-ST-RESIGN"]))
    assert resign["绑定状态"] == "离职设备回收"
    assert resign["归还状态"] == "已验收"
    assert resign["归还类型"] == "离职设备归还"
    assert resign["归还申请时间"]
    assert resign["待验收"] is False
    assert resign["需要等待验收"] is True
    assert resign["需要重新登录"] is True

    normal = ok(agent_state(client, "FP-ST-NORMAL", tokens["FP-ST-NORMAL"]))
    assert normal["绑定状态"] == "设备正常归还"
    assert normal["归还状态"] == "已验收"
    assert normal["归还类型"] == "设备归还"
    assert normal["需要重新登录"] is True

    cancelled = ok(agent_state(client, "FP-ST-CANCELLED", tokens["FP-ST-CANCELLED"]))
    assert cancelled["绑定状态"] == "设备回收"
    assert cancelled["归还状态"] == ""
    assert cancelled["待验收"] is False
    assert cancelled["需要重新登录"] is True


def test_agent_state_auth_errors(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    tokens = _state_setup(app)

    # 错误/缺失令牌 → 403
    assert agent_state(client, "FP-ST-BOUND", "bad-token").status_code == 403
    no_token = client.get("/api/agent/state", params={"fingerprint": "FP-ST-BOUND"})
    assert no_token.status_code == 403

    # 不存在的机器 → 404；缺少指纹 → 422
    assert agent_state(client, "FP-ST-UNKNOWN", "tok").status_code == 404
    assert client.get("/api/agent/state").status_code == 422
    assert client.get("/api/agent/state", params={"fingerprint": "  "}).status_code == 422

    # 已删除机器 + 原令牌 → 410
    app.state.store.delete_machine("FP-ST-BOUND")
    assert agent_state(client, "FP-ST-BOUND", tokens["FP-ST-BOUND"]).status_code == 410


# ---------------------------------------------------------------- D. 机器 timeline
def test_machine_timeline_events_orders_and_details(tmp_path, monkeypatch):
    app, client = build_app(tmp_path, monkeypatch)
    login_admin(client)
    store = app.state.store

    payload = employee_payload("FP-TL-1", "张三")
    store.register_machine(payload, "tok-tl-1")
    first_seen_login = ok(client.get("/api/machines/FP-TL-1"))["first_login_at"]
    assert first_seen_login

    time.sleep(1.05)
    request = store.submit_return_request(
        {"机器指纹": "FP-TL-1", "类型": "离职设备归还"})
    time.sleep(1.05)
    store.accept_return_request(request["id"], "管理员")

    machine = ok(client.get("/api/machines/FP-TL-1"))
    timeline = machine["timeline"]
    assert timeline, "缺少 timeline"
    types = [event["type"] for event in timeline]
    assert set(types) == {
        "first_seen", "first_login", "lease_in", "lease_out",
        "return_submit", "return_accept",
    }
    # 倒序：时间不递增
    times = [event["time"] for event in timeline]
    assert times == sorted(times, reverse=True)

    by_type = {event["type"]: event for event in timeline}
    assert by_type["first_seen"]["title"] == "首次接入"
    assert by_type["first_seen"]["tone"] == "muted"
    assert by_type["first_login"]["title"] == "首次登录（激活）"
    assert by_type["first_login"]["tone"] == "accent"
    assert by_type["lease_in"]["title"] == "人员绑定"
    assert "张三" in by_type["lease_in"]["detail"]
    assert "开发部" in by_type["lease_in"]["detail"]
    assert "开发工程师" in by_type["lease_in"]["detail"]
    assert by_type["lease_in"]["tone"] == "accent"
    assert by_type["lease_out"]["title"] == "解除绑定（离职设备回收）"
    assert by_type["lease_out"]["tone"] == "danger"
    assert "张三" in by_type["lease_out"]["detail"]
    assert by_type["return_submit"]["title"] == "提交离职设备归还申请"
    assert by_type["return_submit"]["tone"] == "warn"
    assert "张三" in by_type["return_submit"]["detail"]
    assert by_type["return_accept"]["title"] == "管理员确认验收（离职设备归还）"
    assert by_type["return_accept"]["detail"] == "验收人：管理员"
    assert by_type["return_accept"]["tone"] == "accent"

    # 详情保留 leases / return_requests / first_login_at
    assert machine["first_login_at"] == first_seen_login
    assert len(machine["leases"]) == 1
    assert machine["leases"][0]["status"] == "离职回收"
    assert len(machine["return_requests"]) == 1
    assert machine["return_requests"][0]["status"] == "已验收"

    # 取消分支：提交申请后直接解除绑定 → 申请取消 + 解除绑定事件（tone muted）
    store.register_machine(employee_payload("FP-TL-2", "李四", "财务部"), "tok-tl-2")
    store.submit_return_request({"机器指纹": "FP-TL-2", "类型": "设备归还"})
    store.unbind_machine("FP-TL-2", "设备回收", "管理员")
    machine2 = ok(client.get("/api/machines/FP-TL-2"))
    cancel_event = next(
        event for event in machine2["timeline"] if event["type"] == "return_cancel")
    assert cancel_event["title"] == "申请已取消"
    assert cancel_event["tone"] == "muted"
    assert "操作人：管理员" in cancel_event["detail"]
    assert machine2["return_requests"][0]["status"] == "已取消"

    # 已删除机器：无详情/无 timeline
    store.register_machine(employee_payload("FP-TL-3", "王五"), "tok-tl-3")
    assert store.delete_machine("FP-TL-3")
    assert store.machine("FP-TL-3") is None
    assert client.get("/api/machines/FP-TL-3").status_code == 404


# ---------------------------------------------------------------- C. 客户端（mock）
class FakeIcon:
    def __init__(self):
        self.stop_calls = 0

    def stop(self):
        self.stop_calls += 1


def build_agent(tmp_path, monkeypatch, profile_overrides=None):
    """临时 APPDATA 下构造 Agent（不启动 pystray/Tk，等待窗替换为空实现）。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://hcc.test:7700",
        "兜底服务器地址": "",
        "机器令牌": "token-36",
        "机器指纹": "FP-36",
        "计算机名": "PC-36",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "暂停采集": False,
    })
    profile.update(profile_overrides or {})
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setenv("APPDATA", str(appdata))

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.gui_lock = threading.Lock()
    agent.stop_event = threading.Event()
    agent.icon = FakeIcon()
    agent._waiting_window_state = {}
    agent._waiting_open_lock = threading.Lock()
    agent._relogin_scheduled = False
    agent._update_finished = False
    agent._update_watchdog_armed = False
    agent.recycled_this_run = False
    notes, opened = [], []
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: opened.append(True))
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "_set_status", lambda self, *a, **k: None)
    monkeypatch.setattr(
        agent_module.Agent, "notify",
        lambda self, title, message: notes.append((title, message)),
    )
    return agent, notes, opened


def test_profile_waiting_defaults(tmp_path, monkeypatch):
    for key, value in (
        ("等待验收状态", "否"),
        ("等待开始时间", ""),
        ("等待原因", ""),
    ):
        assert profile_store.DEFAULTS[key] == value
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    loaded = profile_store.load()
    assert loaded["等待验收状态"] == "否"
    assert loaded["等待开始时间"] == ""
    assert loaded["等待原因"] == ""


def test_api_client_agent_state(monkeypatch):
    calls = []

    def fake_request(server, path, payload=None, headers=None, timeout=15):
        calls.append((server, path, headers, timeout))
        return {"绑定状态": "已绑定", "待验收": False}

    monkeypatch.setattr(api_client, "_request", fake_request)
    state = api_client.agent_state("http://hcc.test:7700", "FP-1", "tok-1", timeout=3)
    assert state["绑定状态"] == "已绑定"
    assert calls == [(
        "http://hcc.test:7700",
        "/api/agent/state?fingerprint=FP-1",
        {"X-Agent-Token": "tok-1"},
        3,
    )]

    def failing_request(*args, **kwargs):
        raise api_client.ApiError("机器令牌无效", status=403, detail="机器令牌无效")

    monkeypatch.setattr(api_client, "_request", failing_request)
    with pytest.raises(api_client.ApiError):
        api_client.agent_state("http://hcc.test", "FP-1", "bad")


def test_merge_agent_state_pending_then_clear(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    action = agent.merge_agent_state({
        "绑定状态": "已绑定", "归还状态": "待验收", "归还类型": "设备归还",
        "归还申请时间": "2026-11-16 10:00:00", "待验收": True,
        "需要等待验收": True, "需要重新登录": False,
    })
    assert action == "wait_pending"
    profile = profile_store.load()
    assert profile["等待验收状态"] == "是"
    assert profile["等待原因"] == agent_module.WAITING_PENDING_REASON
    assert profile["暂停采集"] is True
    assert profile["归还状态"] == "待验收"
    assert profile["归还类型"] == "设备归还"
    assert profile["归还申请时间"] == "2026-11-16 10:00:00"
    assert profile["等待开始时间"]
    assert opened

    assert agent.merge_agent_state({
        "绑定状态": "已绑定", "归还状态": "", "待验收": False,
        "需要等待验收": False, "需要重新登录": False,
    }) == "clear"
    profile = profile_store.load()
    assert profile["等待验收状态"] == "否"
    assert profile["等待原因"] == ""
    assert profile["暂停采集"] is False
    assert agent._waiting_active() is False


def test_merge_agent_state_pending_to_recycled_relogin(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    agent.merge_agent_state({"绑定状态": "已绑定", "归还状态": "待验收",
                             "待验收": True, "需要重新登录": False})
    assert agent._waiting_active() is True

    action = agent.merge_agent_state({
        "绑定状态": "设备回收", "归还状态": "", "待验收": False,
        "需要等待验收": True, "需要重新登录": True,
    })
    assert action == "wait_relogin"
    profile = profile_store.load()
    assert profile["等待验收状态"] == "是"
    assert profile["等待原因"] == "设备回收"
    assert profile["暂停采集"] is True
    assert agent._relogin_wait_due(profile) is True
    assert len(opened) >= 2


def test_merge_agent_state_accepted_relogin(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    action = agent.merge_agent_state({
        "绑定状态": "离职设备回收", "归还状态": "已验收",
        "归还类型": "离职设备归还", "待验收": False,
        "需要等待验收": True, "需要重新登录": True,
    })
    assert action == "wait_relogin"
    profile = profile_store.load()
    assert profile["等待验收状态"] == "是"
    assert profile["等待原因"] == "离职设备回收"
    assert profile["绑定状态"] == "离职设备回收"
    assert agent._relogin_wait_due(profile) is True
    assert opened


def test_recycled_409_wait_then_relogin(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    handled = []
    monkeypatch.setattr(agent_module.Agent, "_handle_recycled",
                        lambda self, force=False: handled.append(force))

    agent._begin_recycled_wait()
    profile = profile_store.load()
    assert profile["等待验收状态"] == "是"
    assert profile["等待原因"] == "设备回收"
    assert profile["绑定状态"] == "设备回收"
    assert profile["暂停采集"] is True
    assert profile["等待开始时间"]
    assert agent._relogin_wait_due(profile) is True
    assert opened

    # 倒计时结束（模拟窗口 refresh 到时）→ 清空等待并进入重新登录（force=True）
    agent._perform_relogin()
    assert handled == [True]
    profile = profile_store.load()
    assert profile["等待验收状态"] == "否"
    assert profile["等待开始时间"] == ""
    assert profile["等待原因"] == ""
    assert profile["暂停采集"] is True   # 重登前保持暂停


def test_waiting_blocks_collect_edit_return_and_update(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    agent._begin_pending_wait()
    assert agent._waiting_active() is True

    # 采集被拦截，不触发 native_collect
    monkeypatch.setattr(agent_module.native_collect, "collect",
                        lambda: (_ for _ in ()).throw(AssertionError("不应采集")))
    ok_flag, message = agent.collect_now(background=True)
    assert ok_flag is False and "等待" in message

    # 资料修改被拦截（不打开 Tk 窗口）
    agent.edit_profile()
    assert any("等待管理员验收" in title for title, _ in notes)

    # 归还申请被拦截
    monkeypatch.setattr(agent_module.Agent, "_prepare_return",
                        lambda self, kind: (_ for _ in ()).throw(AssertionError("不应弹归还")))
    agent.request_return()
    assert any("等待管理员验收" in title for title, _ in notes)
    submit_ok, submit_message = agent.submit_return("设备归还")
    assert submit_ok is False and "等待" in submit_message
    assert agent._return_disabled() is True

    # 更新被禁用
    assert agent.check_update(silent=False)[0] is False
    assert agent.apply_update_now({})[0] is False
    called = []
    monkeypatch.setattr(agent_module.Agent, "_manual_update_task",
                        lambda self: called.append(True))
    agent._update_menu_click()
    assert called == []
    assert any("验收后再更新" in title for title, _ in notes)


def test_manual_return_submit_enters_pending_wait(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)

    def fake_submit(server, payload, token):
        return {"状态": "待验收", "类型": "设备归还",
                "提交时间": "2026-11-16 15:00:00"}

    monkeypatch.setattr(api_client, "submit_return_request", fake_submit)
    success, message = agent.submit_return("设备归还")
    assert success is True
    assert message == agent_module.RETURN_SUBMITTED_STATUS

    profile = profile_store.load()
    assert profile["等待验收状态"] == "是"
    assert profile["等待原因"] == agent_module.WAITING_PENDING_REASON
    assert profile["归还状态"] == "待验收"
    assert profile["归还类型"] == "设备归还"
    assert profile["归还申请时间"] == "2026-11-16 15:00:00"
    assert profile["暂停采集"] is True
    assert profile["上次状态"] == agent_module.RETURN_SUBMITTED_STATUS
    assert opened


def test_update_menu_callback_does_not_block(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    started = threading.Event()

    def slow_task(self):
        started.set()
        time.sleep(1.0)

    monkeypatch.setattr(agent_module.Agent, "_manual_update_task", slow_task)
    begin = time.monotonic()
    agent._update_menu_click()
    elapsed = time.monotonic() - begin
    assert elapsed < 0.3, "菜单回调不应同步等待网络/任务（实际 %.2fs）" % elapsed
    assert started.wait(2.0), "后台更新任务未启动"


def test_finish_after_update_idempotent(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    arms = []
    monkeypatch.setattr(agent_module.Agent, "_start_exit_watchdog",
                        lambda self, delay=None: arms.append(delay))

    assert agent._finish_after_update(watchdog=True) is True
    assert agent._finish_after_update(watchdog=True) is False  # 幂等
    assert agent.stop_event.is_set() is True
    assert agent.icon.stop_calls == 1
    assert len(arms) == 1


def test_update_exit_watchdog_env_and_forced_exit(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)

    # 看门狗环境变量关闭：不武装、不 os._exit
    monkeypatch.setenv("HCC_NO_UPDATE_WATCHDOG", "1")
    agent._update_watchdog_armed = False
    agent._start_exit_watchdog(delay=0)
    assert agent._update_watchdog_armed is False

    # 看门狗启用：mock os._exit，避免测试进程退出
    monkeypatch.delenv("HCC_NO_UPDATE_WATCHDOG", raising=False)
    exited, fired = [], threading.Event()

    def fake_exit(code):
        exited.append(code)
        fired.set()

    monkeypatch.setattr(agent_module.os, "_exit", fake_exit)
    agent._update_watchdog_armed = False
    agent._start_exit_watchdog(delay=0)
    assert fired.wait(2.0)
    assert exited == [0]
    assert agent._update_watchdog_armed is True


def test_waiting_window_without_tk_degrades_safely(tmp_path, monkeypatch):
    agent, notes, opened = build_agent(tmp_path, monkeypatch)
    import tkinter as tk

    def broken_tk(*args, **kwargs):
        raise tk.TclError("no display")

    monkeypatch.setattr(agent_module.tk, "Tk", broken_tk)
    # 无 Tk 时等待窗构建失败不能抛异常、不能死锁
    agent._waiting_dialog_thread()
    assert agent.gui_lock.locked() is False
    assert agent._waiting_open_lock.locked() is False
    assert agent._waiting_window_state == {}


# ---------------------------------------------------------------- Web 静态契约
def test_static_employees_delete_and_activation_column():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    # 列名：首次登录（激活）
    assert "首次登录（激活）" in index

    # 人员删除按钮 + DELETE /api/employees/{id}
    assert "data-employee-delete" in app_js
    assert "deleteEmployee" in app_js
    assert "/api/employees/" in app_js
    assert "method: \"DELETE\"" in app_js or "method: 'DELETE'" in app_js
    assert 'id="employeeRows"' in index


def test_static_machine_timeline_and_versions():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    # 机器档案：历史轨迹按钮 + 时间线弹窗
    assert 'id="timelineModal"' in index
    assert 'id="timelineContent"' in index
    assert "data-timeline" in app_js
    assert "renderMachineTimeline" in app_js
    assert "/api/machines/" in app_js
    assert "timeline-item" in app_js and "timeline-detail" in app_js

    # 版本串统一 3.6.0（并行启动动画分支的 -boot 后缀已收敛）
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index

