# -*- coding: utf-8 -*-
"""HCC 3.7.1 启动状态路由验收测试。

覆盖 docs/HCC-3.7.1-启动状态路由契约.md：
- `_on_ready` 不再直接按本地状态开窗，只启动一次后台 `_startup_route()`；
- `_startup_route()` 表驱动：无服务器 / 无令牌指纹 / 已绑定(资料全/缺) / 待验收 /
  三种回收 / 404 / 410 / 未绑定 / 网络失败(0/503) 回退本地；
- 路由前不创建窗口；路由完成只打开一个目标窗口；路由只执行一次（防重入）；
- 待验收不显示旧状态窗；回收清空旧字段后直接重登资料框（不走 10 秒等待）；
- 404/410 清令牌+指纹、保留服务器、提示并首次配置；
- 网络失败回退本地状态逻辑且不崩溃，10 秒轮询保留；
- 路由中托盘入口拦截提示；`api_client.agent_state` timeout=8；
- VERSION 3.7.1。

全部 mock/临时 APPDATA，不创建真实 Tk 窗口、不启动托盘、不联网。
"""
import json
import threading
import time

import pytest

from collector import agent as agent_module
from collector import api_client, profile_store

RETURN_PENDING = "待验收"
RECYCLED = ("设备回收", "离职设备回收", "设备正常归还")

BOUND_STATE = {
    "绑定状态": "已绑定", "归还状态": "", "待验收": False,
    "需要等待验收": False, "需要重新登录": False,
}
PENDING_STATE = {
    "绑定状态": "已绑定", "归还状态": "待验收", "归还类型": "设备归还",
    "归还申请时间": "2026-11-17 10:00:00", "待验收": True,
    "需要等待验收": True, "需要重新登录": False,
}


class FakeIcon:
    def __init__(self):
        self.visible = False
        self.update_menu_calls = 0

    def update_menu(self):
        self.update_menu_calls += 1


def build_agent(tmp_path, monkeypatch, overrides=None):
    """临时 APPDATA 构造 Agent（mock 所有窗口/通知/网络入口）。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://hcc.test:7700",
        "兜底服务器地址": "",
        "机器令牌": "token-363",
        "机器指纹": "FP-363",
        "计算机名": "PC-363",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-363",
        "绑定状态": "已绑定",
        "暂停采集": False,
        "上次记录": {"处理器": "i5", "内存": "32GB"},
        "上次采集时间": "2026-11-16 09:30:00",
        "最后上传时间": "2026-11-16 09:30:05",
        "最后成功日期": "2026-11-16",
        "上次异常": "缺内存",
        "等待验收状态": "否",
        "等待原因": "",
        "等待开始时间": "",
    })
    profile.update(overrides or {})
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
    agent._relogin_dialog_open = False
    agent._relogin_failed = False
    agent._update_finished = False
    agent._update_watchdog_armed = False
    agent._startup_routing = False
    agent._startup_routed = False
    agent._startup_route_running = False
    agent.recycled_this_run = False
    agent.force_collect = threading.Event()

    rec = {
        "windows": [], "notes": [], "edits": [], "refresh": [],
        "status": [], "updates": [], "closed": [], "logs": [],
    }
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon",
                        lambda self: rec["refresh"].append(True))
    monkeypatch.setattr(agent_module.Agent, "notify",
                        lambda self, title, message: rec["notes"].append((title, message)))
    monkeypatch.setattr(agent_module.Agent, "notify_status",
                        lambda self: rec["status"].append(True))
    monkeypatch.setattr(agent_module.Agent, "edit_profile",
                        lambda self, *a, **k: (rec["edits"].append(k.get("first_time")),
                                               rec["windows"].append("edit")))
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: rec["windows"].append("waiting"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: rec["windows"].append("relogin"))
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: rec["closed"].append(True))
    monkeypatch.setattr(agent_module.Agent, "show_status",
                        lambda self, *a, **k: rec["windows"].append("show_status"))
    monkeypatch.setattr(agent_module.Agent, "_clear_outbox_snapshots",
                        lambda self: 0)
    monkeypatch.setattr(agent_module.Agent, "check_update",
                        lambda self, silent=True: rec["updates"].append(silent))
    monkeypatch.setattr(agent_module.Agent, "_daily_due", lambda self: False)
    monkeypatch.setattr(agent_module.config, "log",
                        lambda message: rec["logs"].append(str(message)))
    return agent, rec


def set_state(monkeypatch, state=None, error=None, calls=None):
    def fake_agent_state(server, fingerprint, token, timeout=8):
        if calls is not None:
            calls.append({"server": server, "fingerprint": fingerprint,
                          "token": token, "timeout": timeout})
        if error is not None:
            raise error
        return dict(state or {})

    monkeypatch.setattr(api_client, "agent_state", fake_agent_state)


def api_error(status, detail="error"):
    return api_client.ApiError(detail, status=status, detail=detail)


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


# ---------------------------------------------------------------- 表驱动主流程
ROUTE_CASES = [
    # id, profile overrides, server state, api error, expected window, api_should_call
    ("no_server", {"服务器地址": "", "兜底服务器地址": ""}, None, None, "edit", False),
    ("no_token", {"机器令牌": ""}, None, None, "edit", False),
    ("no_fingerprint", {"机器指纹": ""}, None, None, "edit", False),
    ("bound_complete", {}, BOUND_STATE, None, None, True),
    ("bound_local_missing", {"姓名": "", "部门": "", "入职时间": ""},
     BOUND_STATE, None, "edit", True),
    ("pending", {}, PENDING_STATE, None, "waiting", True),
    ("pending_flag_only", {},
     {"绑定状态": "已绑定", "待验收": False, "需要等待验收": True},
     None, "waiting", True),
    ("recycled_device", {}, {**BOUND_STATE, "绑定状态": "设备回收",
                             "需要等待验收": True, "需要重新登录": True}, None, "relogin", True),
    ("recycled_resign", {}, {**BOUND_STATE, "绑定状态": "离职设备回收",
                             "需要等待验收": True, "需要重新登录": True}, None, "relogin", True),
    ("recycled_normal", {}, {**BOUND_STATE, "绑定状态": "设备正常归还",
                             "需要等待验收": True, "需要重新登录": True}, None, "relogin", True),
    ("status_404", {}, None, api_error(404, "机器不存在"), "edit", True),
    ("status_410", {}, None, api_error(410, "机器已删除"), "edit", True),
    ("network_0", {}, None, api_error(0, "网络异常"), None, True),
    ("status_503", {}, None, api_error(503, "服务不可用"), None, True),
    ("unbound", {}, {"绑定状态": "未绑定"}, None, "edit", True),
    ("empty_binding", {}, {"绑定状态": ""}, None, "edit", True),
]


@pytest.mark.parametrize(
    "case_id,overrides,state,error,expected_window,api_should_call", ROUTE_CASES,
    ids=[case[0] for case in ROUTE_CASES],
)
def test_startup_route_table(tmp_path, monkeypatch, case_id, overrides, state,
                             error, expected_window, api_should_call):
    agent, rec = build_agent(tmp_path, monkeypatch, overrides)
    calls = []
    set_state(monkeypatch, state=state, error=error, calls=calls)
    if case_id == "no_server":
        # profile_store.load() 会把空服务器地址回填默认值；本用例显式模拟「从未配置服务器」
        real_load = profile_store.load
        monkeypatch.setattr(
            profile_store, "load",
            lambda: {**real_load(), "服务器地址": "", "兜底服务器地址": ""},
        )

    # 路由前：无任何窗口
    assert rec["windows"] == []

    agent._startup_route()

    # 路由完成：只执行一次、状态标记复位
    assert agent._startup_routed is True
    assert agent._startup_routing is False
    assert agent._startup_route_running is False
    assert rec["windows"] == ([] if expected_window is None else [expected_window])
    assert "show_status" not in rec["windows"], "任何分支都不得显示旧状态窗"

    if api_should_call:
        assert calls, "应查询服务端 /api/agent/state"
        assert calls[0]["timeout"] == 8, "agent_state 必须 timeout=8"
        assert calls[0]["fingerprint"] == "FP-363"
        assert calls[0]["token"] == "token-363"
    else:
        assert calls == [], "无服务器/无令牌时不应请求服务端"

    profile = profile_store.load()

    if expected_window == "edit":
        assert rec["edits"] == [True], "目标窗口必须是首次配置资料框"
        if case_id in ("status_404", "status_410"):
            # 404/410：清空令牌+指纹（保留服务器），提示，绑定状态=未绑定
            assert profile["机器令牌"] == ""
            assert profile["机器指纹"] == ""
            assert profile["服务器地址"] == "http://hcc.test:7700"
            assert profile["绑定状态"] == "未绑定"
            titles = [title for title, _ in rec["notes"]]
            if case_id == "status_404":
                assert any("未登记" in title for title in titles), titles
            else:
                assert any("删除" in title for title in titles), titles
        if case_id == "bound_local_missing":
            assert any("本地资料缺失" in message or "首次配置" in message
                       for _, message in rec["notes"]) or rec["logs"]
    elif expected_window == "waiting":
        assert profile["等待验收状态"] == "是"
        assert profile["等待原因"] == agent_module.WAITING_PENDING_REASON
        assert profile["归还状态"] == RETURN_PENDING
        assert profile["暂停采集"] is True
        assert rec["edits"] == [], "待验收不得弹配置框"
    elif expected_window == "relogin":
        # 回收：清空旧人员/旧采集信息，绑定状态保留服务端值，直接重登框
        for key in ("姓名", "部门", "职务", "入职时间", "设备序列号",
                    "上次采集时间", "最后上传时间", "最后成功日期", "上次异常"):
            assert profile[key] == "", key
        assert profile["上次记录"] == {}
        assert profile["绑定状态"] == state["绑定状态"]
        assert profile["暂停采集"] is True
        assert profile["等待验收状态"] == "否"
        assert rec["edits"] == [], "回收不得先弹配置框"
        assert any("已回收" in title for title, _ in rec["notes"]), rec["notes"]
    else:
        # 正常启动/网络回退：刷新 + 通知，无窗口
        assert rec["status"], "正常启动应 notify_status/刷新"
        assert rec["edits"] == []

    if case_id in ("network_0", "status_503"):
        assert any("启动路由：服务端状态不可用" in log for log in rec["logs"]), rec["logs"]


# ---------------------------------------------------------------- 回退本地分支
@pytest.mark.parametrize("local_kind,expected_window", [
    ("waiting", "waiting"),
    ("relogin", "relogin"),
    ("needs_config", "edit"),
    ("normal", None),
])
def test_network_failure_falls_back_to_local_state(tmp_path, monkeypatch,
                                                   local_kind, expected_window):
    overrides = {}
    if local_kind == "waiting":
        overrides = {"等待验收状态": "是",
                     "等待原因": agent_module.WAITING_PENDING_REASON}
    elif local_kind == "relogin":
        overrides = {"绑定状态": "设备回收", "姓名": ""}
    elif local_kind == "needs_config":
        overrides = {"姓名": "", "部门": "", "入职时间": ""}
    agent, rec = build_agent(tmp_path, monkeypatch, overrides)
    set_state(monkeypatch, error=api_error(0, "网络不可达"))

    agent._startup_route()

    assert agent._startup_routed is True
    assert rec["windows"] == ([] if expected_window is None else [expected_window])
    assert "show_status" not in rec["windows"]
    assert any("启动路由：服务端状态不可用" in log for log in rec["logs"])
    if expected_window == "edit":
        assert rec["edits"] == [True]
    if expected_window is None:
        assert rec["status"]


# ---------------------------------------------------------------- 异步：路由前无窗口、完成后唯一窗口
def test_on_ready_routes_before_opening_exactly_one_window(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch)
    entered = threading.Event()
    release = threading.Event()

    def blocking_agent_state(server, fingerprint, token, timeout=8):
        entered.set()
        release.wait(5.0)
        return dict(PENDING_STATE)

    monkeypatch.setattr(api_client, "agent_state", blocking_agent_state)

    agent._on_ready(FakeIcon())
    assert entered.wait(3.0), "后台路由未启动"
    # 路由查询期间不得打开任何窗口
    assert rec["windows"] == []
    assert agent._startup_routing is True

    release.set()
    assert wait_until(lambda: agent._startup_routed, 5.0)
    assert rec["windows"] == ["waiting"]
    assert rec["edits"] == []


def test_route_only_runs_once(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch)
    calls = []
    set_state(monkeypatch, state=BOUND_STATE, calls=calls)

    agent._startup_route()
    agent._startup_route()   # 已路由 → 直接返回
    assert len(calls) == 1
    assert agent._startup_routed is True

    # 并发中（_startup_route_running）也直接返回
    agent2, rec2 = build_agent(tmp_path / "b", monkeypatch)
    calls2 = []
    set_state(monkeypatch, state=BOUND_STATE, calls=calls2)
    agent2._startup_route_running = True
    agent2._startup_route()
    assert calls2 == []
    assert agent2._startup_routed is False


# ---------------------------------------------------------------- 路由期间入口拦截
def test_entries_blocked_while_routing(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch)
    agent._startup_routing = True
    monkeypatch.setattr(agent_module.Agent, "_prepare_return",
                        lambda self, kind: (_ for _ in ()).throw(
                            AssertionError("路由中不应弹归还确认")))
    agent._status_entry()
    agent._update_menu_click()
    agent.request_return()
    ok, message = agent.collect_now(background=True)
    assert ok is False and "检查设备状态" in message
    assert rec["windows"] == []
    assert any("正在检查设备状态" in title for title, _ in rec["notes"]), rec["notes"]
    assert agent._startup_routing is True


# ---------------------------------------------------------------- 轮询保留
def test_polling_retained_for_running_state_changes(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch)
    calls = []
    set_state(monkeypatch, state=PENDING_STATE, calls=calls)

    assert agent_module.AGENT_STATE_POLL_SECONDS == 10
    assert hasattr(agent_module.Agent, "refresh_agent_state")
    state = agent.refresh_agent_state(timeout=5)
    assert state["待验收"] is True
    assert calls and calls[0]["timeout"] == 5
    assert agent._waiting_active() is True
    assert rec["windows"] == ["waiting"]


# ---------------------------------------------------------------- 版本
def test_versions_are_363(capsys, monkeypatch):
    from server.api import APP_VERSION

    assert APP_VERSION == "3.7.1"
    assert agent_module.VERSION == "3.7.1"
    import admin_tray as admin_module

    assert admin_module.VERSION == "3.7.1"
    assert profile_store.DEFAULTS["托盘版本"] == "3.7.1"

    import main as main_module

    monkeypatch.setattr(__import__("sys"), "argv", ["main.py", "--version"])
    assert main_module.main() == 0
    assert "HCC Agent 3.7.1" in capsys.readouterr().out

    # 3.7.1 无 Web 功能改动；静态版本串仍为 3.6.x（不含 -boot）
    import pathlib
    index = (pathlib.Path(agent_module.__file__).resolve().parents[1]
             / "server" / "static" / "index.html").read_text(encoding="utf-8")
    assert "?v=3.7.1" in index and "?v=3.7.1-boot" not in index

