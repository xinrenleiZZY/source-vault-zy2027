# -*- coding: utf-8 -*-
"""HCC 3.6 托盘启动动画（方案 B / M3）测试。

只做两件事：
1. 纯函数行为（normalize_mode / today_str / should_play / 控制器生命周期）；
2. 源码静态契约（admin_tray.py 的接入点、tray_splash.py 的 Tk 关键调用）。

本机 pwsh 已损坏、无法运行 pytest/GUI，因此这里**不创建任何真实窗口**：
只 import collector.tray_splash（模块导入不建窗）并读取源码文本，
也不 import pystray / PIL / admin_tray，保证无显示环境也能跑。
"""
from __future__ import annotations

import ast
import datetime as dt
from pathlib import Path

from collector import tray_splash

ROOT = Path(__file__).resolve().parents[1]
ADMIN_TRAY = ROOT / "admin_tray.py"
TRAY_SPLASH = ROOT / "collector" / "tray_splash.py"


def _read(path):
    return path.read_text(encoding="utf-8")


def _block(source, header):
    """取 `header` 开头到下一个同级（4 空格缩进）def 之间的代码块。"""
    start = source.index(header)
    rest = source[start:]
    end = rest.find("\n    def ", len(header))
    return rest if end < 0 else rest[:end]


# =========================================================== 纯函数：normalize_mode
def test_modes_and_default_contract():
    assert tray_splash.MODES == ("daily", "always", "first", "off")
    assert tray_splash.DEFAULT_MODE == "daily"


def test_normalize_mode_keeps_valid_values():
    for mode in tray_splash.MODES:
        assert tray_splash.normalize_mode(mode) == mode


def test_normalize_mode_is_case_and_space_tolerant():
    assert tray_splash.normalize_mode("  ALWAYS ") == "always"
    assert tray_splash.normalize_mode("Daily") == "daily"
    assert tray_splash.normalize_mode(" off ") == "off"


def test_normalize_mode_falls_back_to_daily():
    for value in ("weekly", "", None, 0, "unknown"):
        assert tray_splash.normalize_mode(value) == "daily"


# =========================================================== 纯函数：today_str
def test_today_str_is_local_iso_date():
    value = tray_splash.today_str()
    assert len(value) == 10
    assert value[4] == "-" and value[7] == "-"
    parsed = dt.date.fromisoformat(value)
    # 允许跨午夜抖动（测试恰好在 23:59:59.999 跑）
    assert abs((dt.date.today() - parsed).days) <= 1


# =========================================================== 纯函数：should_play
def test_should_play_daily_same_day_skips():
    assert tray_splash.should_play(
        "daily", last_day="2026-11-16", today="2026-11-16") is False


def test_should_play_daily_cross_day_plays():
    assert tray_splash.should_play(
        "daily", last_day="2026-11-15", today="2026-11-16") is True


def test_should_play_daily_first_ever_plays():
    assert tray_splash.should_play(
        "daily", last_day="", today="2026-11-16") is True


def test_should_play_daily_without_today_uses_today_str():
    today = tray_splash.today_str()
    assert tray_splash.should_play("daily", last_day=today, today=today) is False
    assert tray_splash.should_play("daily", last_day="", today=today) is True


def test_should_play_always_always_plays():
    assert tray_splash.should_play("always") is True
    assert tray_splash.should_play(
        "always", last_day="2026-11-16", today="2026-11-16") is True
    assert tray_splash.should_play("always", first_done=True) is True


def test_should_play_first_only_until_done():
    assert tray_splash.should_play("first", first_done=False) is True
    assert tray_splash.should_play("first", first_done=True) is False


def test_should_play_off_never_plays():
    assert tray_splash.should_play("off") is False
    assert tray_splash.should_play(
        "off", last_day="2026-11-15", today="2026-11-16") is False
    assert tray_splash.should_play("off", first_done=False) is False


def test_should_play_unknown_mode_behaves_daily():
    assert tray_splash.should_play(
        "bogus", last_day="2026-11-16", today="2026-11-16") is False
    assert tray_splash.should_play(
        "bogus", last_day="2026-11-15", today="2026-11-16") is True


def test_should_play_none_and_bad_values_do_not_raise():
    assert tray_splash.should_play(None) is True          # 回落 daily 且当天未播
    assert tray_splash.should_play("daily", last_day=None, today=None) is True
    assert tray_splash.should_play("first", first_done="yes") is False


# =========================================================== 视觉/时间线常量契约
def test_splash_geometry_and_colors():
    assert (tray_splash.W, tray_splash.H) == (520, 320)
    assert tray_splash.BG == "#0b1524"
    assert tray_splash.ACCENT == "#3ddc97"
    assert tray_splash.TEXT == "#eef5ff"
    assert tray_splash.SUB == "#a3b8d1"
    assert tray_splash.LINE == "#22395a"


def test_splash_timeline_fits_failsafe():
    assert tray_splash.FAILSAFE_MS == 5000
    last_ms = max(ms for ms, _kind in tray_splash.TIMELINE)
    assert 2500 <= last_ms <= 4000          # §5.2：整段约 3.2s
    assert last_ms < tray_splash.FAILSAFE_MS


# =========================================================== 控制器生命周期（无窗口）
def test_controller_without_tk_calls_on_done_once(monkeypatch):
    monkeypatch.setattr(tray_splash, "tk", None)
    calls = []
    controller = tray_splash.SplashController(
        "always", on_done=lambda: calls.append(1))
    controller.start()
    controller.start()      # 幂等
    controller.stop()
    assert calls == [1]


def test_start_splash_returns_none_without_tk(monkeypatch):
    monkeypatch.setattr(tray_splash, "tk", None)
    calls = []
    assert tray_splash.start_splash(
        "always", on_done=lambda: calls.append(1)) is None
    assert calls == []


def test_start_splash_swallows_constructor_failure(monkeypatch):
    class Boom:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("boom")

    monkeypatch.setattr(tray_splash, "SplashController", Boom)
    assert tray_splash.start_splash("daily") is None


def test_module_stop_is_safe_and_forwards(monkeypatch):
    tray_splash.stop()      # 没有正在播放的实例：静默
    stopped = []

    class FakeController:
        def stop(self):
            stopped.append(True)

    fake = FakeController()
    monkeypatch.setattr(tray_splash, "_current", fake)
    tray_splash.stop()
    assert stopped == [True]
    tray_splash.stop(fake)  # 再停一次也不抛异常


# =========================================================== 源码静态契约：tray_splash
def test_tray_splash_only_imports_stdlib():
    tree = ast.parse(_read(TRAY_SPLASH))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module.split(".")[0])
    assert modules <= {"__future__", "datetime", "threading", "tkinter"}
    # 明确不允许的依赖（避免循环依赖 / 新增第三方依赖）
    assert "ui_kit" not in modules
    assert "pystray" not in modules
    assert "PIL" not in modules


def test_tray_splash_import_does_not_create_window():
    source = _read(TRAY_SPLASH)
    module_level = source.split("class SplashController", 1)[0]
    assert "tk.Tk(" not in module_level
    assert "mainloop(" not in module_level


def test_tray_splash_source_has_required_tk_moves():
    source = _read(TRAY_SPLASH)
    for token in (
        "overrideredirect",      # 无边框卡片
        "520",                   # 520×320
        "Escape",                # Esc 跳过
        "Button-1",              # 点击跳过
        "-topmost",              # 置顶但不抢焦点
        "-alpha",                # 淡入淡出
        "transparentcolor",      # Windows 圆角键控
        "threading.Lock",        # 生命周期串行化
        "daemon=True",           # 不阻塞托盘退出
        "FAILSAFE_MS",           # 5s 硬上限
        "on_done",               # 只回调一次
    ):
        assert token in source, token


def test_tray_splash_has_no_ui_kit_dependency():
    source = _read(TRAY_SPLASH)
    imports = [line for line in source.splitlines()
               if line.strip().startswith(("import ", "from "))]
    assert not any("ui_kit" in line for line in imports)
    assert not any("pystray" in line for line in imports)
    assert not any("PIL" in line for line in imports)


# =========================================================== 源码静态契约：admin_tray
def test_admin_tray_imports_tray_splash():
    source = _read(ADMIN_TRAY)
    assert ("from collector import api_client, config, tray_splash, ui_kit, updater"
            in source)


def test_admin_tray_defaults_include_splash_keys():
    source = _read(ADMIN_TRAY)
    assert '"splash_mode": "daily"' in source
    assert '"splash_last_day": ""' in source
    assert '"splash_first_done": False' in source


def test_admin_tray_load_config_normalizes_splash_mode():
    source = _read(ADMIN_TRAY)
    body = _block(source, "def load_config() -> dict:")
    assert ('data["splash_mode"] = tray_splash.normalize_mode('
            'data.get("splash_mode"))') in body


def test_admin_tray_on_ready_starts_splash_before_poll():
    source = _read(ADMIN_TRAY)
    body = _block(source, "def on_ready(self, icon):")
    assert "icon.visible = True" in body
    assert "if self.needs_config()" in body
    assert "_start_splash()" in body
    assert "poll_once()" in body
    assert body.index("_start_splash()") < body.index("poll_once()")
    assert "check_update" in body      # 原有更新检查逻辑保留


def test_admin_tray_start_splash_is_silent_and_guarded():
    source = _read(ADMIN_TRAY)
    body = _block(source, "def _start_splash(self):")
    assert "tray_splash.today_str()" in body
    assert "tray_splash.should_play(" in body
    assert 'last_day=self.config.get("splash_last_day", "")' in body
    assert "first_done=bool(" in body
    assert ("tray_splash.start_splash(mode, on_done=self._splash_done)"
            in body)
    assert "gui_lock.acquire(blocking=False)" in body   # §5.3：与设置窗串行
    assert "except Exception" in body


def test_admin_tray_splash_done_persists_flags():
    source = _read(ADMIN_TRAY)
    body = _block(source, "def _splash_done(self):")
    assert 'self.config["splash_last_day"]' in body
    assert 'self.config["splash_first_done"]' in body
    assert "save_config(self.config)" in body
    assert "except Exception" in body
    assert "self._release_splash_lock()" in body


def test_admin_tray_splash_mode_menu_and_cycle():
    source = _read(ADMIN_TRAY)
    menu_body = _block(source, "def menu(self):")
    assert '"启动动画：" + self._splash_mode_label()' in menu_body
    assert "self.cycle_splash_mode" in menu_body

    cycle_body = _block(source, "def cycle_splash_mode(self, *_):")
    assert "SPLASH_MODE_CYCLE" in cycle_body
    assert "save_config(self.config)" in cycle_body
    assert "self.notify(" in cycle_body

    label_body = _block(source, "def _splash_mode_label(self) -> str:")
    assert "MODE_LABELS" in label_body


def test_admin_tray_splash_never_plays_in_check_or_second_instance():
    source = _read(ADMIN_TRAY)
    main_body = source.split("def main() -> int:", 1)[1]
    main_body = main_body.split("if __name__", 1)[0]
    check_part, _sep, after_instance = main_body.partition(
        "ok, handle = single_instance()")
    second_instance_part = after_instance.split("return AdminTray().run()", 1)[0]
    assert "_start_splash" not in check_part
    assert "start_splash" not in check_part
    assert "start_splash" not in second_instance_part


def test_admin_tray_version_is_current():
    assert 'VERSION = "3.7.1"' in _read(ADMIN_TRAY)


def test_admin_tray_does_not_touch_pystray_in_splash_code():
    """splash 接入只加 tray_splash 调用，不允许把 Tk 窗口塞进 pystray 回调之外。"""
    source = _read(ADMIN_TRAY)
    on_ready = _block(source, "def on_ready(self, icon):")
    assert "tk.Tk(" not in on_ready
    assert "SplashController" not in on_ready

