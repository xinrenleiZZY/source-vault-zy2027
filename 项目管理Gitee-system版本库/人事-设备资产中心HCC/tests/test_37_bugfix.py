# -*- coding: utf-8 -*-
"""HCC 3.7.1 BUG1/BUG2 + 离职归还硬件快照上传验收测试。

契约 docs/HCC-3.7-离职确认与硬件差异契约.md：
- BUG1：等待窗倒计时结束只置 `relogin_due` + `root.after(close)`，绝不在 Tk 回调同步
  调用 `_perform_relogin`；finally 在 gui_lock 释放后后台调度一次；`_perform_relogin`
  拒绝等待窗线程同步调用 + 防重入；`_recheck_before_relogin` 四分支（回收/已绑定/待验收/网络失败）；
  真实 Tk after 机制用例可 skip；
- BUG2：机器档案「解除绑定」仅已绑定可点，其余 disabled；「确认验收」仅待验收可点；
- 员工端仅「离职设备归还」采集并上传 `硬件快照`（采集失败回退当天上次记录、再失败不带），
  普通归还不采集/不带快照；
- 版本 3.7.1、Web 静态 ?v=3.7.1。

全部 mock/临时 APPDATA，不创建真实窗口（真实 Tk 用例单独可 skip）。
"""
import json
import pathlib
import threading
import time

import pytest

from collector import agent as agent_module
from collector import profile_store

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FakeIcon:
    def __init__(self):
        self.visible = False
        self.stop_calls = 0

    def update_menu(self):
        pass

    def stop(self):
        self.stop_calls += 1


class ImmediateThread:
    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


def build_agent(tmp_path, monkeypatch, overrides=None):
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://hcc.test:7700",
        "兜底服务器地址": "",
        "机器令牌": "token-37",
        "机器指纹": "FP-37",
        "计算机名": "PC-37",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "设备序列号": "SN-37",
        "绑定状态": "已绑定",
        "暂停采集": False,
        "上次记录": {"处理器": "i5", "原始摘要": "{}"},
        "上次采集时间": agent_module._today() + " 09:30:00",
        "最后上传时间": agent_module._today() + " 09:30:05",
        "最后成功日期": agent_module._today(),
        "上次异常": "",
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
    agent._relogin_dispatch_pending = False
    agent._relogin_dialog_open = False
    agent._relogin_failed = False
    agent._update_finished = False
    agent._update_watchdog_armed = False
    agent.recycled_this_run = False
    agent.force_collect = threading.Event()
    rec = {"windows": [], "notes": [], "calls": []}
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(
        agent_module.Agent, "notify",
        lambda self, title, message: rec["notes"].append((title, message)),
    )
    monkeypatch.setattr(agent_module.Agent, "_open_waiting_window",
                        lambda self: rec["windows"].append("waiting"))
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: rec["windows"].append("close_waiting"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: rec["windows"].append("relogin"))
    return agent, rec


# ---------------------------------------------------------------- BUG1 静态审计
def _waiting_source() -> str:
    source = pathlib.Path(agent_module.__file__).read_text(encoding="utf-8")
    start = source.index("def _waiting_dialog_thread")
    end = source.index("def _set_status", start)
    return source[start:end]


def test_bug1_countdown_no_sync_perform_relogin_in_tk_callback():
    """3.7.1 单 Tk Root：倒计时只标记+关闭自身，后台由 _on_waiting_closed 调度重登。"""
    source = pathlib.Path(agent_module.__file__).read_text(encoding="utf-8")
    start = source.index("def _on_waiting_closed")
    end = source.index("# ------------------------------------------------------------- UI", start)
    block = source[start:end]

    assert 'state["relogin_due"] = True' in block
    assert "root.after(0, close_window)" in block
    # Tk 回调 refresh 内不得同步调用 _perform_relogin
    refresh = block[block.index("def refresh():"):block.index("root.after(500, refresh)")]
    assert "_perform_relogin" not in refresh
    # 绑定事务进行中：倒计时暂缓，不在 Tk 线程清资料
    assert "_bind_in_progress" in refresh
    assert "倒计时暂缓" in refresh or "绑定事务进行中" in refresh
    # 窗口关闭回调里才后台调度一次（UiDispatcher 单 root 架构）
    assert "def _on_waiting_closed" in block
    assert "_schedule_relogin_background()" in block
    assert 'state["relogin_dispatched"] = True' in block
    # 新架构不再依赖 gui_lock
    assert "gui_lock" not in block


def test_bug1_perform_relogin_guards_waiting_thread_and_reentry(monkeypatch, tmp_path):
    agent, rec = build_agent(tmp_path, monkeypatch)
    scheduled, rechecked = [], []
    monkeypatch.setattr(agent_module.Agent, "_schedule_relogin_background",
                        lambda self: scheduled.append(True))
    monkeypatch.setattr(agent_module.Agent, "_recheck_before_relogin",
                        lambda self: rechecked.append(True) or "relogin")

    # 从等待窗口 Tk 线程同步调用 → 转后台调度，不直接执行
    agent._waiting_window_state = {"thread": threading.current_thread()}
    agent._perform_relogin()
    assert scheduled == [True]
    assert rechecked == []
    assert agent._relogin_scheduled is False

    # 防重入：已调度则直接返回
    agent._waiting_window_state = {}
    agent._relogin_scheduled = True
    agent._perform_relogin()
    assert scheduled == [True]
    assert rechecked == []


def test_bug1_perform_relogin_paths_and_single_dispatch(monkeypatch, tmp_path):
    agent, rec = build_agent(tmp_path, monkeypatch)
    order = []
    monkeypatch.setattr(agent_module.Agent, "_recheck_before_relogin",
                        lambda self: order.append("recheck") or "relogin")
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: order.append("close"))
    monkeypatch.setattr(agent_module.Agent, "_clear_waiting_profile",
                        lambda self, restore_collect=True: order.append("clear"))
    monkeypatch.setattr(agent_module.Agent, "_handle_recycled",
                        lambda self, force=False: order.append("handle"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: order.append("open"))
    agent._perform_relogin()
    assert order == ["recheck", "close", "clear", "handle", "open"]
    assert agent._relogin_scheduled is False

    # clear 分支：取消重登、恢复正常，不走清理/重登框
    order.clear()
    monkeypatch.setattr(agent_module.Agent, "_recheck_before_relogin",
                        lambda self: order.append("recheck") or "clear")
    monkeypatch.setattr(agent_module.Agent, "_cancel_relogin_restore",
                        lambda self: order.append("clear_state"))
    agent._perform_relogin()
    assert order == ["recheck", "clear_state"]

    # pending 分支：恢复等待窗口
    order.clear()
    monkeypatch.setattr(agent_module.Agent, "_recheck_before_relogin",
                        lambda self: order.append("recheck") or "pending")
    monkeypatch.setattr(agent_module.Agent, "_cancel_relogin_to_pending",
                        lambda self: order.append("pending_state"))
    agent._perform_relogin()
    assert order == ["recheck", "pending_state"]

    # 后台调度只执行一次（首次仍在执行时再次调用直接返回）
    performed = []
    entered, release = threading.Event(), threading.Event()

    def fake_perform(self):
        performed.append(True)
        entered.set()
        release.wait(2.0)

    monkeypatch.setattr(agent_module.Agent, "_perform_relogin", fake_perform)
    agent._relogin_dispatch_pending = False
    agent._schedule_relogin_background()
    assert entered.wait(2.0)
    assert agent._relogin_dispatch_pending is True
    agent._schedule_relogin_background()
    assert performed == [True]
    release.set()
    deadline = time.monotonic() + 2.0
    while agent._relogin_dispatch_pending and time.monotonic() < deadline:
        time.sleep(0.01)
    assert agent._relogin_dispatch_pending is False


@pytest.mark.parametrize("sequence,expected,sleep_count", [
    ([({"绑定状态": "设备回收", "需要重新登录": True}, 200, "")], "relogin", 0),
    ([({"绑定状态": "已绑定"}, 200, "")], "clear", 0),
    ([({"绑定状态": "已绑定", "待验收": True}, 200, "")], "pending", 0),
    ([(None, 0, "网络异常"), (None, 0, "网络异常")], "local", 1),
    ([(None, 404, "机器不存在")], "local", 0),
    ([(None, 0, "网络异常"), ({"绑定状态": "设备回收"}, 200, "")], "relogin", 1),
])
def test_bug1_recheck_before_relogin_branches(tmp_path, monkeypatch,
                                              sequence, expected, sleep_count):
    agent, rec = build_agent(tmp_path, monkeypatch)
    calls, sleeps = [], []

    def fake_fetch(self, profile, timeout=8):
        index = len(calls)
        calls.append(timeout)
        return sequence[min(index, len(sequence) - 1)]

    monkeypatch.setattr(agent_module.Agent, "_fetch_startup_state", fake_fetch)
    monkeypatch.setattr(agent_module.time, "sleep", lambda seconds: sleeps.append(seconds))

    assert agent._recheck_before_relogin() == expected
    assert len(sleeps) == sleep_count
    if sleep_count:
        assert sleeps == [2.0]
    assert all(timeout == 5 for timeout in calls)


def test_bug1_recheck_without_credentials_does_not_fetch(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch, {"机器令牌": ""})
    calls = []
    monkeypatch.setattr(agent_module.Agent, "_fetch_startup_state",
                        lambda self, profile, timeout=8: calls.append(1) or (None, 0, ""))
    assert agent._recheck_before_relogin() == "local"
    assert calls == []


def test_bug1_real_tk_after_mechanism_optional():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip("当前环境 Tk 不可用：%r" % (exc,))
    fired = []
    try:
        root.after(0, lambda: fired.append("after"))
        root.after(80, root.quit)
        root.mainloop()
    finally:
        root.destroy()
    assert fired == ["after"]


# ---------------------------------------------------------------- BUG2 / Web 静态
def test_bug2_disabled_binding_and_accept_states():
    app_js = (ROOT / "server" / "static" / "app.js").read_text(encoding="utf-8")
    index = (ROOT / "server" / "static" / "index.html").read_text(encoding="utf-8")

    assert 'const canUnbind = bindingStatus === "已绑定";' in app_js
    assert "无法解除绑定" in app_js
    assert "data-unbind" in app_js and "disabled" in app_js
    assert 'const canAccept = Boolean(pending) && returnState === "待验收";' in app_js
    assert "无法确认验收" in app_js
    # 版本串统一 3.7.1
    assert "/static/styles.css?v=3.7.1" in index
    assert "/static/app.js?v=3.7.1" in index
    assert "?v=3.7.1-boot" not in index


# ---------------------------------------------------------------- 离职归还硬件快照上传
def test_collect_hardware_snapshot_success_and_fallbacks(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch)

    monkeypatch.setattr(agent_module.native_collect, "collect",
                        lambda: ({"处理器": "i7", "内存": "16GB"}, {"seconds": 1}))
    assert agent._collect_hardware_snapshot_for_return(agent.profile)["处理器"] == "i7"

    def failing_collect():
        raise RuntimeError("CIM 失败")

    monkeypatch.setattr(agent_module.native_collect, "collect", failing_collect)
    profile = dict(agent.profile, 上次记录={"处理器": "old"}, 上次采集时间=agent_module._today() + " 09:30:00")
    assert agent._collect_hardware_snapshot_for_return(profile)["处理器"] == "old"

    old_profile = dict(agent.profile, 上次记录={"处理器": "old"},
                       上次采集时间="2020-01-01 09:30:00", 最后上传时间="")
    assert agent._collect_hardware_snapshot_for_return(old_profile) == {}


def test_submit_return_snapshot_only_for_resign(tmp_path, monkeypatch):
    agent, rec = build_agent(tmp_path, monkeypatch)
    captured = []

    def fake_submit(server, payload, token):
        captured.append(dict(payload))
        return {"状态": "待验收", "类型": payload["类型"],
                "提交时间": "2026-11-17 10:00:00"}

    monkeypatch.setattr(agent_module.api_client, "submit_return_request", fake_submit)
    monkeypatch.setattr(agent_module.Agent, "_collect_hardware_snapshot_for_return",
                        lambda self, profile: {"处理器": "i7", "内存": "16GB"})

    ok, _message = agent.submit_return(agent_module.RETURN_KIND_RESIGN)
    assert ok is True
    assert captured[0]["硬件快照"] == {"处理器": "i7", "内存": "16GB"}

    # 普通归还：不采集、不带快照（新 agent，避免首次提交后的等待态拦截）
    agent2, rec2 = build_agent(tmp_path / "normal", monkeypatch)
    monkeypatch.setattr(agent_module.Agent, "_collect_hardware_snapshot_for_return",
                        lambda self, profile: (_ for _ in ()).throw(
                            AssertionError("普通归还不应采集硬件快照")))
    captured.clear()
    ok, _message = agent2.submit_return(agent_module.RETURN_KIND_NORMAL)
    assert ok is True
    assert "硬件快照" not in captured[0]


# ---------------------------------------------------------------- 版本
def test_versions_are_370(capsys, monkeypatch):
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

