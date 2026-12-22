# -*- coding: utf-8 -*-
"""HCC 3.6.2 管理端托盘更新流程修复验收测试。

覆盖 task-30 / 3.6.2 修复要求：
- 手动更新（open_update / 菜单「检查版本更新」）回调立即返回，确认后下载在后台线程完成；
- 自动检查（silent+auto）发现新版后 apply 在后台执行，不阻塞调用方；
- `_finish_after_update` 幂等（stop_event / icon.stop / splash / Tk root / 看门狗只一次）；
- 退出看门狗：打包版武装、HCC_NO_UPDATE_WATCHDOG=1 关闭、源码/测试默认不武装、
  显式 delay 可验证、日志存在；
- 失败路径（updater.UpdateError / 普通异常 / 缺 manifest / 缺服务器）notify 且不抛出；
- 更新开始/成功/失败通知；
- admin VERSION 3.6.2、main --version、profile 默认 3.6.2。

全部 mock updater/网络/Tk，不弹真实窗口、不联网、不退出测试进程。
"""
import pathlib
import threading
import time

import pytest

import admin_tray as admin_module
from collector import profile_store, updater

MANIFEST = {
    "version": "3.7.2",
    "name": "HCC AdminTray",
    "size": 2048,
    "sha256": "a" * 64,
    "download": "/api/source/download?target=admin",
    "notes": "3.6.2 管理端托盘更新修复",
}


# ---------------------------------------------------------------- 测试替身
class FakeIcon:
    def __init__(self):
        self.visible = False
        self.stop_calls = 0
        self.update_menu_calls = 0

    def stop(self):
        self.stop_calls += 1

    def update_menu(self):
        self.update_menu_calls += 1


class FakeSplash:
    def __init__(self):
        self.stop_calls = 0

    def stop(self):
        self.stop_calls += 1


class FakeRoot:
    def __init__(self):
        self.destroy_calls = 0

    def destroy(self):
        self.destroy_calls += 1


def wait_event(event, timeout=5.0):
    assert event.wait(timeout), "等待后台更新完成超时"


def build_tray(tmp_path, monkeypatch, frozen=False):
    """构造 AdminTray（__new__ 避免真实 pystray/Tk/网络），临时 LOCALAPPDATA。"""
    local = tmp_path / "localappdata"
    local.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("APPDATA", str(local))
    monkeypatch.delenv("HCC_NO_AUTO_UPDATE", raising=False)
    monkeypatch.delenv("HCC_NO_UPDATE_WATCHDOG", raising=False)
    if frozen:
        monkeypatch.setattr(admin_module.sys, "frozen", True, raising=False)
    else:
        monkeypatch.delattr(admin_module.sys, "frozen", raising=False)

    tray = admin_module.AdminTray.__new__(admin_module.AdminTray)
    tray.config = {
        "server": "http://hcc.test:7700",
        "server_fallback": "",
        "web_url": "http://hcc.test:7700",
        "auto_update": True,
        "latest_version": "",
        "splash_suppress_once": False,
        "splash_mode": "off",
    }
    tray.icon = FakeIcon()
    tray.stop_event = threading.Event()
    tray.poll_event = threading.Event()
    tray.data = {}
    tray.last_error = ""
    tray.current_status = "服务在线"
    tray.gui_lock = threading.Lock()
    tray.splash = None
    tray._splash_lock_held = False
    tray.current_user = {}
    tray.latest_version = ""
    tray.last_update_check = 0.0
    tray.active_server = "http://hcc.test:7700"
    tray._update_manifest = None
    tray._update_guard = threading.Lock()
    tray._update_finished = False
    tray._update_watchdog_armed = False
    tray._tk_root = None
    notes = []
    tray.notify = lambda title, message: notes.append((title, message))
    tray.refresh_icon = lambda: None
    monkeypatch.setattr(admin_module, "save_config", lambda data: None)
    return tray, notes


def log_text(tmp_path):
    path = pathlib.Path(admin_module.log_path())
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- 手动更新：回调立即返回
def test_open_update_with_manifest_returns_immediately(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)
    tray._update_manifest = dict(MANIFEST)
    tray.latest_version = MANIFEST["version"]
    monkeypatch.setattr(admin_module.messagebox, "askyesno",
                        lambda *a, **k: True)

    started, finished = threading.Event(), threading.Event()
    threads = {}

    def slow_apply(server, manifest, install_dir, exe_name, log_path, parent_pid=None):
        threads["thread"] = threading.current_thread()
        threads["main"] = threading.main_thread()
        started.set()
        time.sleep(2.0)
        finished.set()

    monkeypatch.setattr(updater, "apply_update", slow_apply)
    begin = time.monotonic()
    tray.open_update()
    elapsed = time.monotonic() - begin
    assert elapsed < 0.5, "open_update 回调必须立即返回（实际 %.2fs）" % elapsed
    assert started.wait(3.0), "后台线程未开始下载"
    assert threads["thread"] is not threads["main"], "下载必须在后台线程执行"
    assert not finished.is_set(), "下载尚未完成时回调已返回但不应阻塞"
    wait_event(finished)
    assert tray.stop_event.wait(5.0), "更新成功后应收尾退出"
    assert tray.icon.stop_calls == 1
    titles = [title for title, _ in notes]
    assert any("下载" in title for title in titles), titles
    assert any("重启" in title for title in titles), titles


def test_manual_check_update_returns_immediately_and_downloads_in_background(
        tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)
    monkeypatch.setattr(updater, "fetch_manifest",
                        lambda server, target: dict(MANIFEST))
    monkeypatch.setattr(admin_module.messagebox, "askyesno",
                        lambda *a, **k: True)
    started, finished = threading.Event(), threading.Event()
    threads = {}

    def slow_apply(server, manifest, install_dir, exe_name, log_path, parent_pid=None):
        threads["thread"] = threading.current_thread()
        threads["main"] = threading.main_thread()
        started.set()
        time.sleep(2.0)
        finished.set()

    monkeypatch.setattr(updater, "apply_update", slow_apply)
    begin = time.monotonic()
    tray._update_menu_click()
    elapsed = time.monotonic() - begin
    assert elapsed < 0.5, "菜单回调必须立即返回（实际 %.2fs）" % elapsed
    assert started.wait(3.0), "手动检查确认后未开始后台下载"
    assert threads["thread"] is not threads["main"]
    wait_event(finished)
    assert tray.stop_event.wait(5.0), "更新成功后应收尾退出"
    titles = [title for title, _ in notes]
    assert any("正在下载" in title for title in titles), titles
    assert any("重启" in title for title in titles), titles


# ---------------------------------------------------------------- 自动检查：后台 apply
def test_auto_check_applies_update_in_background(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)
    monkeypatch.setattr(updater, "fetch_manifest",
                        lambda server, target: dict(MANIFEST))
    started, finished = threading.Event(), threading.Event()
    threads = {}

    def slow_apply(server, manifest, install_dir, exe_name, log_path, parent_pid=None):
        threads["thread"] = threading.current_thread()
        threads["main"] = threading.main_thread()
        started.set()
        time.sleep(2.0)
        finished.set()

    monkeypatch.setattr(updater, "apply_update", slow_apply)
    done = threading.Event()

    def worker():
        tray.check_update(silent=True)
        done.set()

    begin = time.monotonic()
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    started_quickly = started.wait(2.0)
    caller_elapsed = time.monotonic() - begin
    assert started_quickly
    assert caller_elapsed < 0.5, "自动检查调用方不应被下载阻塞"
    assert threads["thread"] is not threads["main"]
    wait_event(finished)
    wait_event(done)
    assert tray.stop_event.is_set()
    titles = [title for title, _ in notes]
    assert any("正在自动更新" in title for title in titles), titles
    assert any("正在下载" in title for title in titles), titles


# ---------------------------------------------------------------- 收尾幂等
def test_finish_after_update_idempotent_and_cleanup(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)
    tray.splash = FakeSplash()
    tray._splash_lock_held = True
    tray._tk_root = FakeRoot()
    watchdogs = []
    monkeypatch.setattr(admin_module.AdminTray, "_start_exit_watchdog",
                        lambda self, delay=None: watchdogs.append(delay))

    assert tray._finish_after_update(watchdog=True) is True
    assert tray._finish_after_update(watchdog=True) is False   # 幂等
    assert tray.stop_event.is_set()
    assert tray.icon.stop_calls == 1
    assert tray.splash is None
    assert tray._tk_root is None
    assert tray._splash_lock_held is False
    assert watchdogs == [None]
    assert "更新子进程已启动" in log_text(tmp_path)

    # 收尾后再次触发更新下载被拒绝
    ok, message = tray.apply_update_now(dict(MANIFEST))
    assert ok is False and "退出" in message


# ---------------------------------------------------------------- 退出看门狗
def test_watchdog_source_mode_not_armed_by_default(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch, frozen=False)
    tray._start_exit_watchdog()
    assert tray._update_watchdog_armed is False
    assert "非打包环境不启用" in log_text(tmp_path)


def test_watchdog_packaged_explicit_delay_forces_exit(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch, frozen=True)
    fired = threading.Event()
    exited = []
    monkeypatch.setattr(admin_module.os, "_exit",
                        lambda code: (exited.append(code), fired.set()))
    tray._start_exit_watchdog(delay=0.05)
    assert tray._update_watchdog_armed is True
    assert fired.wait(3.0), "看门狗未触发 os._exit"
    assert exited == [0]
    text = log_text(tmp_path)
    assert "看门狗" in text and "强制结束" in text


def test_watchdog_env_can_disable(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch, frozen=True)
    monkeypatch.setenv("HCC_NO_UPDATE_WATCHDOG", "1")
    fired = threading.Event()
    monkeypatch.setattr(admin_module.os, "_exit", lambda code: fired.set())
    tray._start_exit_watchdog(delay=0.05)
    assert tray._update_watchdog_armed is False
    assert fired.wait(0.2) is False
    assert "HCC_NO_UPDATE_WATCHDOG" in log_text(tmp_path)


def test_watchdog_source_mode_explicit_delay_still_works(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch, frozen=False)
    fired = threading.Event()
    monkeypatch.setattr(admin_module.os, "_exit", lambda code: fired.set())
    tray._start_exit_watchdog(delay=0.05)
    assert tray._update_watchdog_armed is True
    assert fired.wait(3.0)


# ---------------------------------------------------------------- 失败路径
def test_apply_failure_notifies_and_does_not_raise(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)

    def failing_update(*args, **kwargs):
        raise updater.UpdateError("下载失败：连接超时")

    monkeypatch.setattr(updater, "apply_update", failing_update)
    ok, message = tray.apply_update_now(dict(MANIFEST))
    assert ok is False and message == "下载失败：连接超时"
    assert tray._update_finished is False
    assert any("自动更新失败" in title for title, _ in notes), notes
    update_log = pathlib.Path(admin_module.app_dir()) / "update.log"
    assert update_log.exists() and "ERROR" in update_log.read_text(encoding="utf-8")

    def crashing_update(*args, **kwargs):
        raise RuntimeError("意外错误")

    monkeypatch.setattr(updater, "apply_update", crashing_update)
    ok, message = tray.apply_update_now(dict(MANIFEST))
    assert ok is False and "意外错误" in message
    assert any("自动更新异常" in msg for _, msg in notes)


def test_apply_missing_version_or_server_notifies(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)
    tray._update_manifest = {}
    ok, message = tray.apply_update_now()
    assert ok is False and "未获取到新版本" in message

    tray.config["server"] = ""
    tray.config["server_fallback"] = ""
    tray.active_server = ""
    ok, message = tray.apply_update_now(dict(MANIFEST))
    assert ok is False and "服务器地址" in message


def test_manual_update_task_catches_check_exception(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)

    def boom(self, silent=True):
        raise RuntimeError("检查异常")

    monkeypatch.setattr(admin_module.AdminTray, "check_update", boom)
    tray._manual_update_task()   # 不应抛出
    assert any("检查更新失败" in title for title, _ in notes), notes


# ---------------------------------------------------------------- 通知
def test_update_start_and_success_notifications(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)

    def fake_apply(server, manifest, install_dir, exe_name, log_path, parent_pid=None):
        tray.notify("正在下载 V%s…" % manifest["version"], "downloading")

    monkeypatch.setattr(updater, "apply_update", fake_apply)
    ok, version = tray.apply_update_now(dict(MANIFEST))
    assert ok is True and version == MANIFEST["version"]
    titles = [title for title, _ in notes]
    assert any("正在下载" in title for title in titles)
    assert any("正在重启完成更新" in title for title in titles)
    assert tray.config["splash_suppress_once"] is True


def test_update_menu_click_when_finishing_notifies(tmp_path, monkeypatch):
    tray, notes = build_tray(tmp_path, monkeypatch)
    tray._update_finished = True
    tray._update_menu_click()
    assert any("更新进行中" in title for title, _ in notes), notes


# ---------------------------------------------------------------- 版本
def test_versions_are_363(capsys, monkeypatch):
    from server.api import APP_VERSION

    assert APP_VERSION == "3.7.1"
    assert admin_module.VERSION == "3.7.1"
    import collector.agent as agent_module

    assert agent_module.VERSION == "3.7.1"
    assert profile_store.DEFAULTS["托盘版本"] == "3.7.1"

    import main as main_module

    monkeypatch.setattr(__import__("sys"), "argv", ["main.py", "--version"])
    assert main_module.main() == 0
    assert "HCC Agent 3.7.1" in capsys.readouterr().out


