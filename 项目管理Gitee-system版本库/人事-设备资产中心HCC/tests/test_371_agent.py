# -*- coding: utf-8 -*-
"""HCC 3.7.1 T9-B：员工端单 Tk Root / UiDispatcher / 绑定纪元 / 空姓名 / 守护进程。

依据 docs/HCC-3.7.1-最终整改方案.md：
- UiDispatcher：后台线程 post、root.after drain、call 同步、stop；
- 单 Tk Root + _present_window 唯一交互窗口（replace/置前）；
- 等待窗倒计时结束 → 关闭 → _on_waiting_closed 后台重登；_perform_relogin 兼容绑定事务/纪元；
- bind_epoch 保存资料作废旧倒计时；bind_in_progress 期间不清资料、推迟重登；
- 空姓名禁止 register/上报；guardian 存活/clean_exit/update.marker/崩溃拉起/退避；
- 源码结构断言（单 Root/无 per-dialog Tk）+ 真实 Tk 用例可 skip。
"""
import json
import pathlib
import sys
import threading
import time

import pytest

from collector import agent as agent_module
from collector import guardian as guardian_module
from collector import profile_store


# ---------------------------------------------------------------- 测试替身
class FakeRoot:
    def __init__(self):
        self.after_calls = []
        self.quit_calls = 0

    def after(self, ms, fn):
        self.after_calls.append((ms, fn))
        return len(self.after_calls)

    def quit(self):
        self.quit_calls += 1


class FakeTop:
    def __init__(self):
        self.exists = True
        self.destroyed = False
        self.deiconified = 0
        self.lifted = 0
        self.focused = 0
        self.withdrawn = 0
        self.bindings = {}

    def withdraw(self):
        self.withdrawn += 1

    def winfo_exists(self):
        return self.exists

    def deiconify(self):
        self.deiconified += 1

    def lift(self):
        self.lifted += 1

    def focus_force(self):
        self.focused += 1

    def bind(self, sequence, func):
        self.bindings[sequence] = func

    def destroy(self):
        self.destroyed = True
        self.exists = False


class FakeIcon:
    def stop(self):
        pass

    def update_menu(self):
        pass


class FakeUi:
    """UiDispatcher 替身：call/post 在调用线程直接执行。"""

    def call(self, fn, timeout=10.0):
        return fn()

    def post(self, fn):
        fn()
        return True


def build_agent(tmp_path, monkeypatch, overrides=None):
    appdata = tmp_path / "roaming"
    profile_dir = appdata / "HostCollector"
    profile_dir.mkdir(parents=True)
    profile = dict(profile_store.DEFAULTS)
    profile.update({
        "服务器地址": "http://hcc.test:7700",
        "机器令牌": "token-371",
        "机器指纹": "FP-371",
        "计算机名": "PC-371",
        "姓名": "张三",
        "部门": "开发部",
        "职务": "开发工程师",
        "入职时间": "2024-03-15",
        "绑定状态": "已绑定",
        "暂停采集": False,
        "等待验收状态": "否",
    })
    profile.update(overrides or {})
    (profile_dir / "profile.json").write_text(
        json.dumps(profile, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(appdata))

    agent = agent_module.Agent.__new__(agent_module.Agent)
    agent.profile = profile_store.load()
    agent.root = None
    agent._ui = None
    agent._active_window = None
    agent._active_kind = ""
    agent._waiting_window_state = {}
    agent._bind_epoch = 0
    agent._bind_in_progress = False
    agent._bind_lock = threading.Lock()
    agent._saved_profile_snapshot = None
    agent._relogin_deferred = False
    agent._relogin_scheduled = False
    agent._relogin_dispatch_pending = False
    agent.recycled_this_run = False
    agent.stop_event = threading.Event()
    agent.icon = FakeIcon()
    agent.force_collect = threading.Event()
    notes = []
    monkeypatch.setattr(agent_module.Agent, "_refresh_icon", lambda self: None)
    monkeypatch.setattr(agent_module.Agent, "_set_status",
                        lambda self, *a, **k: None)
    monkeypatch.setattr(agent_module.Agent, "notify",
                        lambda self, title, message: notes.append((title, message)))
    return agent, notes


# ---------------------------------------------------------------- UiDispatcher
def test_ui_dispatcher_posts_and_drains():
    root = FakeRoot()
    dispatcher = agent_module.UiDispatcher(root)
    assert root.after_calls, "构造时应通过 root.after 安排 drain"
    called = []
    assert dispatcher.post(lambda: called.append("a")) is True
    assert dispatcher.post(lambda: called.append("b")) is True
    assert called == []
    # 模拟 Tk 主线程触发 after 回调
    root.after_calls[-1][1]()
    assert called == ["a", "b"]
    assert len(root.after_calls) >= 2, "drain 后应重新安排下一次"
    dispatcher.stop()
    assert dispatcher.post(lambda: called.append("c")) is False


def test_ui_dispatcher_call_from_background_thread():
    root = FakeRoot()
    dispatcher = agent_module.UiDispatcher(root)
    result = {}

    def worker():
        result["value"] = dispatcher.call(lambda: 42, timeout=3.0)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    # 等待后台线程把任务投入队列
    deadline = time.monotonic() + 2.0
    while thread.is_alive() and time.monotonic() < deadline:
        if not dispatcher._queue.empty():
            break
        time.sleep(0.01)
    root.after_calls[-1][1]()
    thread.join(timeout=3.0)
    assert result.get("value") == 42
    # 主线程直接执行
    assert dispatcher.call(lambda: "main") == "main"
    dispatcher.stop()


def test_present_window_unique_replace_and_close(tmp_path, monkeypatch):
    agent, notes = build_agent(tmp_path, monkeypatch)
    root = FakeRoot()
    agent.root = root
    agent._ui = FakeUi()
    tops = []
    monkeypatch.setattr(agent_module.tk, "Toplevel",
                        lambda _root: tops.append(FakeTop()) or tops[-1])
    build_calls = []
    closed = []
    closes = []

    def build(top, state, close):
        build_calls.append(top)
        closes.append(close)

    mark_closed = lambda: closed.append(True)

    assert agent._present_window("profile", build, on_close=mark_closed) is True
    assert len(build_calls) == 1
    assert agent._active_kind == "profile"
    first = agent._active_window

    # 已存在窗口：非 replace 只置前，不创建第二个
    assert agent._present_window("status", build, on_close=mark_closed) is False
    assert len(build_calls) == 1
    assert first.deiconified >= 1 and first.lifted >= 1

    # replace：销毁旧窗、创建新窗
    assert agent._present_window("waiting", build, on_close=mark_closed,
                                 replace=True) is True
    assert first.destroyed is True
    assert len(build_calls) == 2
    assert agent._active_kind == "waiting"

    # 关闭：on_close 只回调一次、active 清空
    closes[-1]()
    assert closed == [True]
    assert agent._active_window is None
    assert agent._active_kind == ""


def test_present_window_no_root_degrades(tmp_path, monkeypatch):
    agent, notes = build_agent(tmp_path, monkeypatch)
    agent.root = None
    agent._ui = None
    assert agent._present_window("profile", lambda top, state, close: None) is False


# ---------------------------------------------------------------- 等待窗/重登
def test_on_waiting_closed_dispatches_relogin_once(monkeypatch, tmp_path):
    agent, notes = build_agent(tmp_path, monkeypatch)
    scheduled = []
    monkeypatch.setattr(agent_module.Agent, "_schedule_relogin_background",
                        lambda self: scheduled.append(True))
    agent._waiting_window_state = {"relogin_due": True}
    agent._on_waiting_closed()
    assert scheduled == [True]
    assert agent._waiting_window_state == {}
    # 已 dispatched 不重复调度
    agent._waiting_window_state = {"relogin_due": True, "relogin_dispatched": True}
    agent._on_waiting_closed()
    assert scheduled == [True]
    # 未到期不调度
    agent._waiting_window_state = {"relogin_due": False}
    agent._on_waiting_closed()
    assert scheduled == [True]


def test_perform_relogin_defers_while_bind_in_progress(monkeypatch, tmp_path):
    agent, notes = build_agent(tmp_path, monkeypatch)
    order = []
    monkeypatch.setattr(agent_module.Agent, "_recheck_before_relogin",
                        lambda self: order.append("recheck") or "relogin")
    monkeypatch.setattr(agent_module.Agent, "_handle_recycled",
                        lambda self, force=False: order.append("handle"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: order.append("open"))
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: order.append("close"))
    agent._bind_in_progress = True
    agent._perform_relogin()
    assert order == ["recheck"]
    assert agent._relogin_deferred is True
    assert agent._relogin_scheduled is False

    # 绑定事务结束：补调度重登
    scheduled = []
    monkeypatch.setattr(agent_module.Agent, "_schedule_relogin_background",
                        lambda self: scheduled.append(True))
    agent._end_bind_transaction()
    assert agent._relogin_deferred is False
    assert scheduled == [True]


def test_perform_relogin_epoch_change_cancels_old_countdown(monkeypatch, tmp_path):
    agent, notes = build_agent(tmp_path, monkeypatch)
    agent._bind_epoch = 5
    order = []

    def recheck(self):
        # 模拟倒计时等待期间用户保存资料（epoch 递增）
        self._bump_bind_epoch("保存人员资料")
        return "relogin"

    monkeypatch.setattr(agent_module.Agent, "_recheck_before_relogin", recheck)
    monkeypatch.setattr(agent_module.Agent, "_handle_recycled",
                        lambda self, force=False: order.append("handle"))
    monkeypatch.setattr(agent_module.Agent, "_open_relogin_dialog",
                        lambda self: order.append("open"))
    monkeypatch.setattr(agent_module.Agent, "_close_waiting_window",
                        lambda self: order.append("close"))
    cleared = []
    monkeypatch.setattr(agent_module.Agent, "_clear_waiting_profile",
                        lambda self, restore_collect=True:
                        cleared.append(restore_collect) or {})
    agent._perform_relogin()
    assert order == ["close"]
    assert cleared == [True]
    assert agent._bind_epoch == 6
    assert agent._relogin_scheduled is False


def test_handle_recycled_defers_during_bind(tmp_path, monkeypatch):
    agent, notes = build_agent(tmp_path, monkeypatch)
    agent._bind_in_progress = True
    before = profile_store.load()["姓名"]
    agent._handle_recycled(force=True)
    assert agent._relogin_deferred is True
    assert profile_store.load()["姓名"] == before


# ---------------------------------------------------------------- 空姓名禁止 register
def test_empty_name_blocks_register(monkeypatch, tmp_path):
    agent, notes = build_agent(tmp_path, monkeypatch)
    published = []
    monkeypatch.setattr(agent_module.Agent, "_publish",
                        lambda self, profile, payload: published.append(payload) or {
                            "服务器时间": "2026-11-18 10:00:00"})
    ok_flag, message = agent._register_and_push({"姓名": "   "})
    assert ok_flag is False
    assert "人员资料不完整" in message
    assert published == []
    assert any("人员资料不完整" in title for title, _ in notes)

    ok_flag, message = agent._register_and_push({"姓名": "张三"})
    assert ok_flag is True
    assert published == [{"姓名": "张三"}]


# ---------------------------------------------------------------- 守护进程
def _guardian_env(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    pathlib.Path(guardian_module.app_dir()).mkdir(parents=True, exist_ok=True)
    return guardian_module.app_dir()


def test_guardian_clean_exit_and_update_marker(tmp_path, monkeypatch):
    app_dir = _guardian_env(tmp_path, monkeypatch)
    spawned = []
    monkeypatch.setattr(guardian_module, "_spawn",
                        lambda exe, cwd=None: spawned.append(exe) or _FakeProc())
    # clean exit → 不拉起
    pathlib.Path(app_dir, "clean_exit.flag").write_text("quit", encoding="utf-8")
    assert guardian_module.run(parent_pid=0, interval=0) == 0
    assert spawned == []
    # update marker → 不拉起
    pathlib.Path(app_dir, "clean_exit.flag").unlink()
    pathlib.Path(app_dir, "update.marker").write_text("updating", encoding="utf-8")
    assert guardian_module.run(parent_pid=0, interval=0) == 0
    assert spawned == []


class _FakeProc:
    pid = 0


def test_guardian_restarts_on_crash_and_backoff(tmp_path, monkeypatch):
    _guardian_env(tmp_path, monkeypatch)
    spawned = []
    monkeypatch.setattr(guardian_module, "_spawn",
                        lambda exe, cwd=None: spawned.append(exe) or _FakeProc())
    monkeypatch.setattr(guardian_module.time, "sleep", lambda _seconds: None)

    # 崩溃拉起一次（max_cycles 限制循环）
    assert guardian_module.run(parent_pid=0, interval=0, restart_delay=0,
                               max_cycles=1) == 0
    assert len(spawned) == 1

    # 退避：窗口内超过 max_restarts 次 → 返回 1，停止重启
    spawned.clear()
    assert guardian_module.run(parent_pid=0, interval=0, restart_delay=0,
                               max_restarts=2, max_cycles=6) == 1
    assert len(spawned) == 2


def test_agent_guardian_start_policy(monkeypatch, tmp_path):
    agent, notes = build_agent(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(agent_module.subprocess, "Popen",
                        lambda *a, **k: calls.append((a, k)) or _FakeProc())
    monkeypatch.delattr(agent_module.sys, "frozen", raising=False)
    monkeypatch.delenv("HCC_ENABLE_SOURCE_GUARDIAN", raising=False)
    monkeypatch.delenv("HCC_NO_GUARDIAN", raising=False)
    monkeypatch.delenv("HCC_WATCHDOG_CHILD", raising=False)

    # 源码/测试模式默认不启动
    agent._ensure_guardian()
    assert calls == []
    # 显式启用源码守护 → 启动 --watchdog --parent-pid
    monkeypatch.setenv("HCC_ENABLE_SOURCE_GUARDIAN", "1")
    agent._ensure_guardian()
    assert len(calls) == 1
    command = calls[0][0][0]
    assert "--watchdog" in command and "--parent-pid" in command
    # HCC_NO_GUARDIAN=1 跳过
    calls.clear()
    monkeypatch.setenv("HCC_NO_GUARDIAN", "1")
    agent._ensure_guardian()
    assert calls == []


def test_agent_clean_exit_markers(monkeypatch, tmp_path):
    agent, notes = build_agent(tmp_path, monkeypatch)
    agent._write_clean_exit_marker("unit-test")
    marker = pathlib.Path(agent._marker_path("clean_exit.flag"))
    assert marker.exists() and "unit-test" in marker.read_text(encoding="utf-8")
    pathlib.Path(agent._marker_path("update.marker")).write_text("x", encoding="utf-8")
    agent._clear_clean_exit_marker()
    assert not marker.exists()
    assert not pathlib.Path(agent._marker_path("update.marker")).exists()


# ---------------------------------------------------------------- 单 Root 结构
def test_single_tk_root_source_contract():
    source = pathlib.Path(agent_module.__file__).read_text(encoding="utf-8")
    assert source.count("tk.Tk()") == 1, "全文件只允许主线程创建一个 Tk()"
    assert "self.root = tk.Tk()" in source
    assert "self._ui = UiDispatcher(self.root)" in source
    assert "root.mainloop()" in source
    assert "class UiDispatcher" in source
    assert "def _present_window" in source
    assert "tk.Toplevel(root)" in source
    assert "gui_lock" not in source or "gui_lock" not in source[
        source.index("def _present_window"):source.index("def _on_ready")]


def test_real_tk_dispatcher_optional(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        pytest.skip("当前环境 Tk 不可用：%r" % (exc,))
    dispatcher = agent_module.UiDispatcher(root)
    seen = []
    dispatcher.post(lambda: seen.append(True))
    try:
        root.after(120, root.quit)
        root.mainloop()
    finally:
        dispatcher.stop()
        root.destroy()
    assert seen == [True]
