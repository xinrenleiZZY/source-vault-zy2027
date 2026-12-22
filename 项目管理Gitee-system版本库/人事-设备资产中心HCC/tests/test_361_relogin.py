# -*- coding: utf-8 -*-
"""HCC 3.6.1 回收后强制重登 + 旧信息清理验收测试。

覆盖契约 docs/HCC-3.6.1-修复契约.md：
- A1 回收清理：`_handle_recycled(force=True)` 清空旧人员/旧采集信息，保留指纹/计算机名/
  令牌/服务器，绑定状态保留服务端回收类值，暂停/等待/归还/上次状态正确；
- A2 入口路由：`_relogin_required` 判定、`_status_entry`/`show_status` 在等待/重登/正常
  三态的分支，重登态不得创建 Tk 状态窗（旧信息不展示）；
- A2 `_on_ready` 三分支：等待→等待窗、重登→直接资料框（不再等 10 秒）、正常→原流程；
- A3 `_perform_relogin`：关等待窗→清旧信息→**必开**重登资料框；gui_lock 被占用时重试/兜底成功；
- A2 资料框防叠加/关闭后可重开（`_relogin_dialog_open`）；
- A5 版本（3.6.1 基线，验收时已上浮 3.7.1）。

全部使用 mock/临时 APPDATA，不创建真实 Tk 窗口、不启动托盘。
"""
import json
import pathlib
import re
import threading
import time

import pytest

from collector import agent as agent_module
from collector import profile_store

ROOT = None  # 占位（避免误用；本文件只测客户端）


# ---------------------------------------------------------------- 测试替身/辅助
class FakeIcon:
    def __init__(self):
        self.visible = False
        self.stop_calls = 0

    def update_menu(self):
        pass

    def stop(self):
        self.stop_calls += 1


class ImmediateThread:
    """把线程改成同步执行，保证 _on_ready 分支断言确定。"""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


def build_agent(tmp_path, monkeypatch, overrides=None):
    """临时 APPDATA + 32 位回收残留资料构造 Agent（不弹 Tk）。"""
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://hcc.test:7700",
        "兜底服务器地址": "",
        "机器令牌": "token-361",
        "机器指纹": "FP-361",
        "计算机名": "PC-361",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-361",
        "绑定状态": "已绑定",
        "暂停采集": False,
        "上次记录": {"处理器": "i5", "内存": "32GB"},
        "上次采集时间": "2026-11-16 09:30:00",
        "最后上传时间": "2026-11-16 09:30:05",
        "最后成功日期": "2026-11-16",
        "上次异常": "缺内存",
        "归还状态": "待验收",
        "归还类型": "设备归还",
        "归还申请时间": "2026-11-16 10:00:00",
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
    agent.recycled_this_run = False
    agent.force_collect = threading.Event()
    notes, opened, closed = [], [], []
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(
        agent_module.Agent, "notify",
        lambda self, title, message: notes.append((title, message)),
    )
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: opened.append(True))
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: closed.append(True))
    monkeypatch.setattr(agent_module.Agent, "_clear_outbox_snapshots",
                        lambda self: 0)
    return agent, notes, opened, closed


def wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


# ---------------------------------------------------------------- A1 回收清理
@pytest.mark.parametrize("binding", ["设备回收", "离职设备回收", "设备正常归还"])
def test_force_recycled_clears_old_info_and_preserves_credentials(
        tmp_path, monkeypatch, binding):
    agent, notes, opened, closed = build_agent(
        tmp_path, monkeypatch, {"绑定状态": binding}
    )

    agent._handle_recycled(force=True)

    profile = profile_store.load()
    # 旧人员/旧采集信息全部清空
    for key in ("姓名", "部门", "职务", "入职时间", "设备序列号",
                "上次采集时间", "最后上传时间", "最后成功日期", "上次异常"):
        assert profile[key] == "", key
    assert profile["上次记录"] == {}
    # 机器身份与服务器保留（状态同步/重登用）
    assert profile["机器指纹"] == "FP-361"
    assert profile["计算机名"] == "PC-361"
    assert profile["机器令牌"] == "token-361"
    assert profile["服务器地址"] == "http://hcc.test:7700"
    # 绑定状态保留服务端回收类值
    assert profile["绑定状态"] == binding
    # 暂停/等待/归还/上次状态
    assert profile["暂停采集"] is True
    assert profile["等待验收状态"] == "否"
    assert profile["等待开始时间"] == ""
    assert profile["等待原因"] == ""
    assert profile["归还申请时间"] == ""
    assert profile["归还类型"] == ""
    assert profile["归还状态"] == ""
    assert profile["上次状态"] == agent_module.RECYCLED_STATUS
    assert notes  # 已提示需重新填写


def test_force_recycled_binding_fallback_to_recycled(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(
        tmp_path, monkeypatch, {"绑定状态": "已绑定"}
    )
    agent._handle_recycled(force=True)
    assert profile_store.load()["绑定状态"] == "设备回收"


def test_relogin_required_detection(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(tmp_path, monkeypatch)
    cases = (
        ("设备回收", "", True),
        ("离职设备回收", "", True),
        ("设备正常归还", "", True),
        ("设备回收", "张三", False),
        ("已绑定", "", False),
        ("", "", False),
        ("已绑定", "张三", False),
    )
    for binding, name, expected in cases:
        agent.profile = dict(profile_store.DEFAULTS, 绑定状态=binding, 姓名=name)
        assert agent._relogin_required() is expected, (binding, name)


# ---------------------------------------------------------------- A2 入口路由
def test_status_entry_routes_by_state(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(tmp_path, monkeypatch)
    routes = []
    monkeypatch.setattr(agent_module.Agent, "show_status",
                        lambda self: routes.append("show"))
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: routes.append("waiting"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: routes.append("relogin"))

    agent.profile = dict(profile_store.DEFAULTS, 等待验收状态="是")
    agent._status_entry()
    assert routes == ["waiting"]

    routes.clear()
    agent.profile = dict(profile_store.DEFAULTS, 绑定状态="设备回收", 姓名="")
    agent._status_entry()
    assert routes == ["relogin"]

    routes.clear()
    agent.profile = dict(profile_store.DEFAULTS, 绑定状态="已绑定", 姓名="张三",
                         等待验收状态="否")
    agent._status_entry()
    assert routes == ["show"]


def test_show_status_early_return_never_renders_old_info(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(tmp_path, monkeypatch)
    routes = []
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: routes.append("waiting"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: routes.append("relogin"))

    def forbidden_tk(*args, **kwargs):
        raise AssertionError("等待/重登状态不得创建状态窗 Tk")

    monkeypatch.setattr(agent_module.tk, "Tk", forbidden_tk)

    agent.profile = dict(profile_store.DEFAULTS, 等待验收状态="是",
                         姓名="张三", 设备序列号="SN-OLD")
    agent.show_status()
    assert routes == ["waiting"]

    routes.clear()
    agent.profile = dict(profile_store.DEFAULTS, 绑定状态="离职设备回收", 姓名="",
                         设备序列号="SN-OLD")
    agent.show_status()
    assert routes == ["relogin"]


def test_edit_profile_in_relogin_state_routes_to_relogin_dialog(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(
        tmp_path, monkeypatch, {"绑定状态": "设备回收", "姓名": ""}
    )
    routes = []
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: routes.append("relogin"))
    # first_time=False 时不得打开普通资料框，而是强制重登框
    agent.edit_profile()
    assert routes == ["relogin"]


def test_update_menu_disabled_in_relogin_state(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(
        tmp_path, monkeypatch, {"绑定状态": "设备回收", "姓名": ""}
    )
    called = []
    monkeypatch.setattr(agent_module.Agent, "_manual_update_task",
                        lambda self: called.append(True))
    agent._update_menu_click()
    assert called == []
    assert any("重新登录" in title for title, _ in notes)


# ---------------------------------------------------------------- A2 _on_ready（3.7.1 起步路由）
def test_on_ready_starts_single_startup_route(tmp_path, monkeypatch):
    """3.7.1：_on_ready 不直接按本地状态开窗，只启动一次后台 _startup_route。"""
    agent, notes, opened, closed = build_agent(tmp_path, monkeypatch)
    routes = []

    def fake_route(self):
        routes.append("route")
        self._startup_routed = True

    monkeypatch.setattr(agent_module.Agent, "_startup_route", fake_route)
    monkeypatch.setattr(agent_module.threading, "Thread", ImmediateThread)
    icon = FakeIcon()
    agent._on_ready(icon)
    assert routes == ["route"]
    assert agent._startup_routing is True   # 只标记路由中，不直接开窗
    assert icon.visible is True

    # 已路由/路由中不再重复启动
    routes.clear()
    agent._on_ready(icon)
    assert routes == []
    agent._startup_routed = False
    agent._startup_route_running = True
    agent._on_ready(icon)
    assert routes == []


def test_on_ready_opens_no_window_before_route(tmp_path, monkeypatch):
    """路由完成前不得创建任何窗口（3.7.1 契约 §3）。"""
    agent, notes, opened, closed = build_agent(tmp_path, monkeypatch)
    calls = []
    routes_started = []
    monkeypatch.setattr(agent_module.Agent, "edit_profile",
                        lambda self, *a, **k: calls.append("edit"))
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: calls.append("waiting"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: calls.append("relogin"))

    def fake_route(self):
        routes_started.append(True)

    monkeypatch.setattr(agent_module.Agent, "_startup_route", fake_route)
    monkeypatch.setattr(agent_module.threading, "Thread", ImmediateThread)
    agent._on_ready(FakeIcon())
    assert routes_started == [True]
    assert calls == []


# ---------------------------------------------------------------- A3 _perform_relogin
def test_perform_relogin_closes_clears_and_opens_dialog(tmp_path, monkeypatch):
    agent, notes, opened, closed = build_agent(tmp_path, monkeypatch, {
        "绑定状态": "离职设备回收",
        "姓名": "张三",
        "上次记录": {"处理器": "i5"},
        "等待验收状态": "是",
        "等待原因": "离职设备回收",
    })
    routes = []
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: routes.append("relogin"))

    agent._perform_relogin()

    assert closed == [True]                      # 先关等待窗
    assert routes == ["relogin"]                 # 必须触发重登资料框
    profile = profile_store.load()
    assert profile["姓名"] == "" and profile["上次记录"] == {}
    assert profile["绑定状态"] == "离职设备回收"
    assert profile["暂停采集"] is True
    assert profile["等待验收状态"] == "否"
    assert profile["上次状态"] == agent_module.RECYCLED_STATUS
    assert agent._relogin_scheduled is False

    # 已调度时重复调用直接返回（防重复弹窗）
    closed.clear()
    routes.clear()
    agent._relogin_scheduled = True
    agent._perform_relogin()
    assert closed == [] and routes == []


class FlakyLock:
    """前 N 次 timeout 获取失败，之后成功；记录调用次数。"""

    def __init__(self, fail_times):
        self.fail_times = fail_times
        self.calls = 0

    def acquire(self, timeout=None, blocking=True):
        self.calls += 1
        if timeout is not None and self.calls <= self.fail_times:
            return False
        return True

    def release(self):
        pass


def _wait_open_dialog_finishes(agent):
    assert wait_until(lambda: agent._relogin_dialog_open is False)


def test_open_relogin_dialog_single_window_and_reopen(tmp_path, monkeypatch):
    """3.7.1 单 Tk Root：重登资料框经 UI 队列呈现，_relogin_dialog_open 防叠加。"""
    agent, notes, opened, closed = build_agent(
        tmp_path, monkeypatch, {"绑定状态": "设备回收", "姓名": ""}
    )
    monkeypatch.setattr(agent_module.Agent, "_scrub_old_info_for_relogin",
                        lambda self: None)
    calls = []
    monkeypatch.setattr(
        agent_module.Agent, "edit_profile",
        lambda self, *a, **k: calls.append(k),
    )

    assert agent._open_relogin_dialog() is True
    assert len(calls) == 1
    assert calls[0].get("first_time") is True
    on_close = calls[0].get("_on_close")
    assert callable(on_close)
    assert agent._relogin_dialog_open is True

    # 打开中再次调用不得叠加第二个资料框
    assert agent._open_relogin_dialog() is False
    assert len(calls) == 1

    # 资料框关闭（on_close）后允许再次打开
    on_close()
    assert agent._relogin_dialog_open is False
    assert agent._open_relogin_dialog() is True
    assert len(calls) == 2


def test_open_relogin_dialog_uses_single_root_architecture():
    """3.7.1：不再使用 gui_lock 重试/阻塞；由 UiDispatcher/_present_window 串行。"""
    source = pathlib.Path(agent_module.__file__).read_text(encoding="utf-8")
    start = source.index("def _open_relogin_dialog")
    end = source.index("def merge_agent_state", start)
    block = source[start:end]
    # 注释说明“不再需要 gui_lock”，代码层也不得再 acquire/重试
    assert "gui_lock.acquire" not in block
    assert "RELOGIN_DIALOG_ATTEMPTS" not in block
    assert "_relogin_dialog_open" in block
    assert "edit_profile(first_time=True" in block
    assert "_on_close" in block

    # 单 Root / UI 队列 / 唯一窗口架构存在
    for marker in ("class UiDispatcher", "def _present_window",
                   "def _on_waiting_closed", "def _build_waiting_window"):
        assert marker in source, marker


# ---------------------------------------------------------------- A5 版本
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

    # 3.6.1 契约未要求 Web 静态改动；当前静态版本串统一为 3.7.1（不含 -boot）
    index = (agent_module.__file__ and
             __import__("pathlib").Path(agent_module.__file__).resolve().parents[1]
             / "server" / "static" / "index.html")
    text = index.read_text(encoding="utf-8")
    assert re.search(r"/static/styles\.css\?v=3\.7\.1", text)
    assert re.search(r"/static/app\.js\?v=3\.7\.1", text)
    assert "?v=3.7.1-boot" not in text

