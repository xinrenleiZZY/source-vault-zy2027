# -*- coding: utf-8 -*-
"""HCC 管理端托盘：轮询资产中心，显示在线/异常/未配对状态并提供快捷操作。"""
from __future__ import annotations

import ctypes
import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import winreg
from pathlib import Path
from tkinter import messagebox

import pystray
from PIL import Image, ImageDraw

from collector import api_client, config, tray_splash, ui_kit, updater
from collector.secure_store import protect, unprotect


TITLE = "HCC 管理端托盘"
VERSION = "3.7.1"
UPDATE_CHECK_SECONDS = 6 * 3600
# 3.6.2：更新子进程已启动后，若 8 秒内本进程仍未退出则强制退出，保证 helper 覆盖重启
UPDATE_EXIT_WATCHDOG_SECONDS = 8

# 启动动画菜单循环：daily → always → off → daily。
# first（仅首次安装后播一次）保留在 tray_splash.should_play 里，菜单不循环到，
# 避免用户误切成“以后再也不播”；需要时可直接改 config.json。
SPLASH_MODE_CYCLE = {
    "daily": "always",
    "always": "off",
    "off": "daily",
    "first": "daily",
}
SPLASH_MODE_HINTS = {
    "daily": "每天第一次启动播放一次启动动画。",
    "always": "每次启动都播放启动动画。",
    "first": "仅首次启动播放一次启动动画。",
    "off": "启动时不播放动画，托盘直接出现。",
}


def app_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    path = os.path.join(base, "HCCAdminTray")
    os.makedirs(path, exist_ok=True)
    return path


def config_path() -> str:
    return os.path.join(app_dir(), "config.json")


def log_path() -> str:
    return os.path.join(app_dir(), "admin-tray.log")


def log(message: str):
    try:
        with open(log_path(), "a", encoding="utf-8") as output:
            output.write("%s  %s\n" % (
                dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def defaults() -> dict:
    return {
        "server": "http://192.168.0.193:7700",
        "server_fallback": "http://192.168.40.194:7700",
        "web_url": "http://192.168.0.193:7700",
        "web_url_fallback": "http://192.168.40.194:7700",
        "portal_api_url": "http://192.168.40.194:6681",
        "portal_username": "",
        "portal_password_enc": "",
        "portal_token_enc": "",
        "latest_version": "",
        "last_update_notice": "",
        "update_download": "",
        "poll_seconds": 30,
        "autostart": True,
        "auto_update": True,
        # 启动动画（§5.4）：daily / always / first / off
        "splash_mode": "daily",
        "splash_last_day": "",
        "splash_first_done": False,
        "splash_suppress_once": False,
    }


def load_config() -> dict:
    data = defaults()
    try:
        with open(config_path(), "r", encoding="utf-8-sig") as source:
            saved = json.load(source)
        if isinstance(saved, dict):
            data.update(saved)
    except (OSError, ValueError):
        pass
    seed = Path(getattr(sys, "_MEIPASS", "")) / "admin_seed.json"
    if not data["server"] and seed.is_file():
        try:
            data.update(json.loads(seed.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError):
            pass
    data["server"] = data.get("server") or "http://192.168.0.193:7700"
    data["server_fallback"] = (
        data.get("server_fallback") or "http://192.168.40.194:7700"
    )
    data["web_url"] = data.get("web_url") or "http://192.168.0.193:7700"
    data["web_url_fallback"] = (
        data.get("web_url_fallback") or "http://192.168.40.194:7700"
    )
    data["portal_api_url"] = (
        data.get("portal_api_url") or "http://192.168.40.194:6681"
    )
    data["splash_mode"] = tray_splash.normalize_mode(data.get("splash_mode"))
    return data


_CONFIG_WRITE_LOCK = threading.Lock()


def save_config(data: dict):
    tmp = config_path() + ".tmp"
    with _CONFIG_WRITE_LOCK:
        with open(tmp, "w", encoding="utf-8") as output:
            json.dump(dict(data), output, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path())


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return '"%s"' % os.path.abspath(sys.executable)
    script = os.path.abspath(__file__)
    return '"%s" "%s"' % (sys.executable, script)


def set_autostart(enabled: bool):
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, "HCCAdminTray", 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, "HCCAdminTray")
                except FileNotFoundError:
                    pass
        return True, "开机自启设置已更新"
    except OSError as exc:
        return False, str(exc)


def single_instance() -> tuple[bool, object]:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\HCCAdminTray")
    if not handle:
        return False, None
    if kernel32.GetLastError() == 183:
        kernel32.CloseHandle(handle)
        return False, None
    return True, handle


def make_icon(color: str):
    """托盘图标：品牌波形 + 右下状态点（统一走 ui_kit 设计系统）。

    保留旧函数名兼容测试/旧调用；PIL 缺失时回退到 ui_kit 的占位逻辑。
    """
    image = ui_kit.make_tray_icon(color)
    if image is not None:
        return image
    if Image is None:  # pragma: no cover - 缺 PIL 时托盘本身不可用
        return None
    fallback = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(fallback)
    draw.rounded_rectangle((3, 3, 61, 61), radius=17, fill="#122139")
    draw.line((13, 43, 22, 32, 30, 37, 40, 21, 51, 27),
              fill=color, width=5, joint="curve")
    draw.ellipse((47, 20, 56, 29), fill=color)
    return fallback


def prepare_pystray_elevated():
    try:
        from pystray import _win32 as backend
        backend.win32.ChangeWindowMessageFilterEx = lambda *args: 0
    except Exception as exc:  # noqa: BLE001
        log("tray compatibility warning: %r" % exc)


class AdminTray:
    def __init__(self):
        self.config = load_config()
        self.icon = None
        self.stop_event = threading.Event()
        self.poll_event = threading.Event()
        self.data = {}
        self.last_error = ""
        self.current_status = "未连接"
        self.last_alert_signature = ""
        self.online_before = None
        self.gui_lock = threading.Lock()
        # 启动动画控制器（§5 / M3）：None 表示本次没播或已结束；仅用于优雅停止
        self.splash = None
        # 启动动画是否占用着 gui_lock（与连接设置窗串行化，§5.3）
        self._splash_lock_held = False
        self.current_user = {}
        self.latest_version = str(self.config.get("latest_version") or "")
        self.last_update_check = 0.0
        self.active_server = self.config.get("server", "")
        # 3.2：最近一次检查到的新版本 manifest（下载/校验信息）
        self._update_manifest: dict | None = None
        # 3.2：更新检查防重入锁（启动就绪线程与 poll_loop 会同时触发，避免重复下载）
        self._update_guard = threading.Lock()
        # 3.6.2：更新收尾幂等标记 / 退出看门狗 / 可能打开的 Tk 根窗口
        self._update_finished = False
        self._update_watchdog_armed = False
        self._tk_root = None

    def needs_config(self):
        server = self.config.get("server", "")
        portal = self.config.get("portal_api_url", "")
        has_login = bool(
            self.config.get("portal_token_enc")
            or (self.config.get("portal_username")
                and self.config.get("portal_password_enc"))
        )
        return (not server or not server.lower().startswith(("http://", "https://"))
                or not portal or not has_login)

    def ensure_portal_token(self) -> str:
        token = unprotect(self.config.get("portal_token_enc", ""))
        if token:
            try:
                self.current_user = api_client.portal_me(
                    self.config["portal_api_url"], token
                )
                return token
            except api_client.ApiError as exc:
                if exc.status != 401:
                    raise

        username = self.config.get("portal_username", "")
        password = unprotect(self.config.get("portal_password_enc", ""))
        if not username or not password:
            raise RuntimeError("请先在连接设置中填写企业门户账号")
        result = api_client.portal_login(
            self.config["portal_api_url"], username, password
        )
        token = str(result.get("access_token") or "")
        # 门户新版 IAM 多租户账号首次登录只返回 tenant_ticket，必须选租户换 token。
        if not token and result.get("requires_tenant_selection"):
            ticket = str(result.get("tenant_ticket") or "")
            tenants = result.get("tenants") or []
            if not ticket or not tenants:
                raise RuntimeError("企业门户要求选择租户，但未返回租户列表")
            try:
                wanted = int(self.config.get("portal_tenant_id") or 0)
            except (TypeError, ValueError):
                wanted = 0
            selected = next(
                (t for t in tenants if int(t.get("tenant_id") or 0) == wanted),
                None,
            )
            if selected is None:
                selected = next(
                    (t for t in tenants if t.get("is_default")), tenants[0]
                )
            tenant_id = int(selected.get("tenant_id") or 0)
            selected_result = api_client.portal_select_tenant(
                self.config["portal_api_url"], ticket, tenant_id
            )
            token = str(selected_result.get("access_token") or "")
            self.current_user = (
                selected_result.get("user") or result.get("user") or {}
            )
            self.config["portal_tenant_id"] = tenant_id
            self.config["portal_tenant_name"] = str(
                selected.get("tenant_name") or selected.get("tenant_short_name") or ""
            )
        if not token:
            raise RuntimeError("企业门户未返回登录令牌")
        self.current_user = self.current_user or result.get("user") or {}
        self.config["portal_token_enc"] = protect(token)
        save_config(self.config)
        return token

    def server_candidates(self) -> list[str]:
        values = [
            self.config.get("server", ""),
            self.config.get("server_fallback", ""),
        ]
        output, seen = [], set()
        for value in values:
            server = api_client.normalize_server(value)
            if server and server not in seen:
                seen.add(server)
                output.append(server)
        return output

    @staticmethod
    def retry_other_server(exc: api_client.ApiError) -> bool:
        return exc.status in (0, 404, 502, 503)

    def fetch_overview(self, token: str) -> dict:
        last_error = None
        for server in self.server_candidates():
            try:
                data = api_client.overview(server, token)
                self.active_server = server
                return data
            except api_client.ApiError as exc:
                last_error = exc
                if not self.retry_other_server(exc):
                    raise
        raise last_error or api_client.ApiError("没有可用的资产中心服务器")

    def run(self) -> int:
        ui_kit.enable_dpi_awareness()
        prepare_pystray_elevated()
        if self.config.get("autostart", True):
            set_autostart(True)
        self.icon = pystray.Icon("HCCAdminTray",
                                 make_icon(ui_kit.COLORS["warn"]), TITLE,
                                 self.menu())
        threading.Thread(target=self.poll_loop, daemon=True).start()
        self.icon.run(setup=self.on_ready)
        self.stop_event.set()
        return 0

    def on_ready(self, icon):
        icon.visible = True
        if self.needs_config():
            # 缺配置会弹连接设置窗：此时不播启动动画，避免两个窗口抢焦点/遮设置
            self.edit_config(first_time=True)
        else:
            # 图标已就绪 → 动画并行播放（不阻塞轮询与更新检查）
            self._start_splash()
            self.poll_once()
            threading.Thread(target=self.check_update, kwargs={"silent": True},
                             daemon=True).start()

    # ------------------------------------------------------- 启动动画（§5 / M3）
    def _start_splash(self):
        """按配置决定是否播放托盘启动动画；任何异常都静默，绝不影响托盘启动。

        与连接设置窗共用 self.gui_lock（§5.3）：splash 播放期间设置窗会等它结束，
        避免同一进程里两个 Tk 根并发（Tk 跨线程/多解释器并不保证安全）。
        """
        try:
            # 自动更新重启后不再播启动动画（配置落盘，跨进程生效）
            if self.config.get("splash_suppress_once"):
                self.config["splash_suppress_once"] = False
                save_config(self.config)
                return
            today = tray_splash.today_str()
            mode = self.config.get("splash_mode", tray_splash.DEFAULT_MODE)
            if not tray_splash.should_play(
                    mode,
                    last_day=self.config.get("splash_last_day", ""),
                    today=today,
                    first_done=bool(self.config.get("splash_first_done", False))):
                return
            # 连接设置窗正在使用 Tk：本次不播，避免并发 Tk（绝不阻塞托盘）
            if not self.gui_lock.acquire(blocking=False):
                log("启动动画跳过：Tk 正被连接设置窗占用")
                return
            self._splash_lock_held = True
            self.splash = tray_splash.start_splash(mode, on_done=self._splash_done)
            if self.splash is None:
                # 没有 tkinter / 建窗失败：立刻归还锁，on_done 不会再来
                self._release_splash_lock()
            else:
                log("启动动画开始播放（模式 %s）"
                    % tray_splash.normalize_mode(mode))
        except Exception as exc:  # noqa: BLE001 - 动画失败必须静默降级进托盘
            self._release_splash_lock()
            log("启动动画跳过：%r" % (exc,))

    def _release_splash_lock(self):
        """归还启动动画占用的 gui_lock（幂等，任何线程都可调用）。"""
        try:
            if getattr(self, "_splash_lock_held", False):
                self._splash_lock_held = False
                self.gui_lock.release()
        except Exception:  # noqa: BLE001
            pass

    def _splash_done(self):
        """splash 线程回调：记录“已播”标记并归还 gui_lock（只回调一次）。"""
        try:
            self.config["splash_last_day"] = tray_splash.today_str()
            self.config["splash_first_done"] = True
            try:
                save_config(self.config)
            except Exception:  # noqa: BLE001 - 写配置失败不影响托盘
                pass
        except Exception:  # noqa: BLE001
            pass
        finally:
            self._release_splash_lock()

    def _splash_mode_label(self) -> str:
        """菜单文案：启动动画：每天/总是/仅首次/关闭。"""
        try:
            mode = tray_splash.normalize_mode(self.config.get("splash_mode"))
            return tray_splash.MODE_LABELS.get(mode, "每天")
        except Exception:  # noqa: BLE001
            return "每天"

    def cycle_splash_mode(self, *_):
        """菜单循环切换：daily → always → off → daily（first 归入 daily）。"""
        try:
            current = tray_splash.normalize_mode(self.config.get("splash_mode"))
            next_mode = SPLASH_MODE_CYCLE.get(current, "daily")
            self.config["splash_mode"] = next_mode
            save_config(self.config)
            self.notify("启动动画：%s" % self._splash_mode_label(),
                        SPLASH_MODE_HINTS.get(next_mode, ""))
            self.refresh_icon()
        except Exception as exc:  # noqa: BLE001 - 菜单操作失败不能拖垮托盘
            log("切换启动动画模式失败：%r" % (exc,))

    def menu(self):
        return pystray.Menu(
            pystray.MenuItem(lambda _: self.status_line(), self.show_status, default=True),
            pystray.MenuItem(lambda _: "在线 %s / %s · 今日已采 %s" % (
                self.data.get("online", "—"), self.data.get("total", "—"),
                self.data.get("today_collected", "—")), self.open_dashboard),
            pystray.MenuItem(lambda _: "异常 %s · 未配对 %s · 7 日变更 %s" % (
                self.data.get("abnormal", "—"), self.data.get("unmatched", "—"),
                self.data.get("changes_7d", "—")), self.open_dashboard),
            pystray.MenuItem(lambda _: "待验收归还 %s 台 · 7 日配件更换 %s 项" % (
                self.data.get("pending_returns", "—"),
                self.data.get("parts_changes_7d", "—")), self.open_dashboard),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("打开资产看板", self.open_dashboard),
            pystray.MenuItem("立即刷新", self.poll_once),
            pystray.MenuItem("导出本月 Excel", self.export_report),
            pystray.MenuItem("查看异常设备", self.open_abnormal),
            pystray.MenuItem(lambda _: (
                "立即更新到 V%s" % self.latest_version
                if self.latest_version else "检查版本更新"
            ), lambda *_: self._update_menu_click()),
            pystray.MenuItem(lambda _: (
                "自动更新：开" if self.config.get("auto_update", True) else "自动更新：关"
            ), self.toggle_auto_update),
            pystray.MenuItem("打开下载页（首次安装）", self.open_download_page),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("连接设置", self.edit_config),
            pystray.MenuItem(lambda _: "启动动画：" + self._splash_mode_label(),
                             self.cycle_splash_mode),
            pystray.MenuItem(lambda _: "关闭开机自启" if self.config.get("autostart", True)
                             else "开启开机自启", self.toggle_autostart),
            pystray.MenuItem("打开日志", self.open_log),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出托盘", self.quit),
        )

    def poll_loop(self):
        while not self.stop_event.wait(1):
            if self.needs_config():
                continue
            if self.poll_event.wait(max(5, int(self.config.get("poll_seconds", 30)))):
                self.poll_event.clear()
            self.poll_once(silent=True)
            if time.time() - self.last_update_check >= UPDATE_CHECK_SECONDS:
                self.check_update(silent=True)

    def poll_once(self, *_ , silent: bool = False):
        if self.needs_config():
            if not silent:
                self.edit_config(first_time=True)
            return
        try:
            token = self.ensure_portal_token()
            try:
                data = self.fetch_overview(token)
            except api_client.ApiError as exc:
                if exc.status != 401:
                    raise
                self.config["portal_token_enc"] = ""
                save_config(self.config)
                token = self.ensure_portal_token()
                data = self.fetch_overview(token)
            self.data = data
            self.last_error = ""
            self.current_status = "服务在线"
            self.alert_changes(data)
            self.refresh_icon()
            self.refresh_web_url()
            log("刷新成功：在线 %s/%s，今日已采 %s" % (
                data.get("online"), data.get("total"), data.get("today_collected")))
        except Exception as exc:  # noqa: BLE001
            if isinstance(exc, api_client.ApiError) and exc.status == 403:
                self.current_status = "无访问权限"
            else:
                self.current_status = "服务离线"
            self.last_error = str(exc)
            self.refresh_icon()
            log("刷新失败：%s" % exc)
            if not silent:
                self.notify("连接失败", self.last_error)

    def alert_changes(self, data):
        signature = (data.get("abnormal", 0), data.get("unmatched", 0))
        if self.last_alert_signature and signature != self.last_alert_signature:
            old_abnormal, old_unmatched = self.last_alert_signature
            notes = []
            if data.get("abnormal", 0) > old_abnormal:
                notes.append("异常设备增加 %d 台" % (data.get("abnormal", 0) - old_abnormal))
            if data.get("unmatched", 0) > old_unmatched:
                notes.append("新增未配对设备 %d 台" % (
                    data.get("unmatched", 0) - old_unmatched))
            if notes:
                self.notify("资产状态变化", "；".join(notes))
        self.last_alert_signature = signature
        if self.online_before is False and data.get("online", 0) > 0:
            self.notify("资产中心已恢复", "在线机器 %s 台" % data.get("online"))
        self.online_before = data.get("total", 0) > 0

    # ------------------------------------------------------------- 自动更新（3.2）
    def _update_log_path(self) -> str:
        return os.path.join(app_dir(), "update.log")

    @staticmethod
    def _install_target() -> tuple[str, str]:
        """返回 (安装目录, 可执行文件名)；打包后为 HCCAdminTray.exe 所在目录。"""
        exe = os.path.abspath(sys.executable)
        return os.path.dirname(exe), os.path.basename(exe) or "HCCAdminTray.exe"

    def _auto_update_allowed(self) -> bool:
        """自动应用开关：配置 auto_update=True 且未设置 HCC_NO_AUTO_UPDATE=1。"""
        flag = os.environ.get("HCC_NO_AUTO_UPDATE", "").strip().lower()
        if flag in ("1", "true", "yes", "on"):
            return False
        return bool(self.config.get("auto_update", True))

    def _stop_tk_ui(self) -> None:
        """更新成功收尾：停掉启动动画并关闭连接设置等 Tk 根窗口（尽力而为）。"""
        splash = getattr(self, "splash", None)
        if splash is not None:
            try:
                splash.stop()
            except Exception as exc:  # noqa: BLE001 - 退出阶段不能再抛异常
                log("停止启动动画失败：%r" % (exc,))
            self.splash = None
        self._release_splash_lock()
        root = getattr(self, "_tk_root", None)
        if root is not None:
            try:
                root.destroy()
            except Exception as exc:  # noqa: BLE001 - 跨线程 Tk 关闭失败由看门狗兜底
                log("关闭设置窗口失败（看门狗将兜底退出）：%r" % (exc,))
            self._tk_root = None

    def _start_exit_watchdog(self, delay: float | None = None) -> None:
        """更新子进程启动后的兜底退出：delay 秒仍未退出则写日志并强制结束进程。"""
        if getattr(self, "_update_watchdog_armed", False):
            return
        flag = os.environ.get("HCC_NO_UPDATE_WATCHDOG", "").strip().lower()
        if flag in ("1", "true", "yes", "on"):
            log("更新退出看门狗已按环境变量禁用（HCC_NO_UPDATE_WATCHDOG）")
            return
        if delay is None and not getattr(sys, "frozen", False):
            # 源码/测试模式默认不武装（避免 pytest 被 os._exit 打断）；
            # 打包版必启用；测试可用 _start_exit_watchdog(delay=...) 显式验证。
            log("非打包环境不启用更新退出看门狗（打包版自动启用）")
            return
        self._update_watchdog_armed = True
        seconds = float(UPDATE_EXIT_WATCHDOG_SECONDS if delay is None else delay)

        def run():
            time.sleep(seconds)
            message = ("更新看门狗：%.0f 秒内管理端托盘仍未退出，"
                       "强制结束进程以完成覆盖并重启" % seconds)
            log(message)
            try:
                updater.append_log(self._update_log_path(), "WARN", message)
            except Exception:  # noqa: BLE001 - 日志失败也必须退出
                pass
            os._exit(0)

        threading.Thread(target=run, daemon=True).start()

    def _finish_after_update(self, watchdog: bool = True) -> bool:
        """更新子进程已启动：退出管理端托盘（幂等），并启动退出看门狗。

        watchdog=True 默认调用看门狗；看门狗在打包版才会真正武装（源码/测试模式仅记录，
        可用 HCC_NO_UPDATE_WATCHDOG=1 或 _start_exit_watchdog(delay=...) 控制）。
        返回 True 表示本次真正执行了收尾。
        """
        if getattr(self, "_update_finished", False):
            return False
        self._update_finished = True
        self.stop_event.set()
        self._stop_tk_ui()
        icon = getattr(self, "icon", None)
        if icon is not None:
            try:
                icon.stop()
            except Exception as exc:  # noqa: BLE001 - 退出阶段不能再抛异常
                log("停止管理端托盘图标失败：%r" % (exc,))
        log("更新子进程已启动，管理端托盘准备退出")
        if watchdog:
            self._start_exit_watchdog()
        return True

    def apply_update_now(self, manifest: dict | None = None) -> tuple[bool, str]:
        """下载、校验并启动更新子进程；成功返回 True（调用方随后退出托盘）。

        3.6.2：本方法只应在后台线程调用（手动/自动/菜单回调都先起线程），
        开始与失败均通过托盘通知反馈，下载期间不阻塞 pystray 回调。
        """
        if getattr(self, "_update_finished", False):
            return False, "托盘正在退出完成更新"
        manifest = manifest or getattr(self, "_update_manifest", None) or {}
        version = str(manifest.get("version") or "").strip()
        if not version:
            self.notify("自动更新失败", "未获取到新版本信息")
            return False, "未获取到新版本信息"
        servers = self.server_candidates()
        if not servers:
            self.notify("自动更新失败", "尚未配置服务器地址")
            return False, "尚未配置服务器地址"
        install_dir, exe_name = self._install_target()
        server = api_client.normalize_server(self.active_server or servers[0])
        self.notify("正在下载 V%s…" % version, "下载并校验安装包后托盘会自动重启。")
        log("开始后台下载更新包 -> V%s" % version)
        try:
            updater.apply_update(
                server, manifest, install_dir, exe_name,
                self._update_log_path(), parent_pid=os.getpid(),
            )
        except updater.UpdateError as exc:
            message = str(exc)
            log("自动更新失败：%s" % message)
            updater.append_log(self._update_log_path(), "ERROR", "自动更新失败：%s" % message)
            self.notify("自动更新失败", message + "，托盘继续使用旧版本。")
            return False, message
        except Exception as exc:  # noqa: BLE001 - 更新失败不能影响托盘运行
            message = "自动更新异常：%s" % exc
            log(message)
            updater.append_log(self._update_log_path(), "ERROR", message)
            self.notify("自动更新失败", message + "，托盘继续使用旧版本。")
            return False, message
        log("已启动自动更新子进程 -> V%s，准备退出管理端托盘" % version)
        try:
            self.config["splash_suppress_once"] = True
            save_config(self.config)
        except Exception:  # noqa: BLE001 - 标记失败只是多播一次动画，不影响更新
            pass
        self.notify("正在重启完成更新", "正在升级到 V%s，托盘会自动重启。" % version)
        return True, version

    def check_update(self, silent: bool = True) -> tuple[bool, str]:
        """检查更新入口（防重入）：启动就绪线程与 poll_loop 可能并发触发。"""
        guard = getattr(self, "_update_guard", None)
        if guard is None:
            guard = threading.Lock()
            self._update_guard = guard
        if not guard.acquire(blocking=False):
            return False, "更新检查进行中"
        try:
            return self._check_update_impl(silent)
        finally:
            guard.release()

    def _check_update_impl(self, silent: bool = True) -> tuple[bool, str]:
        """检查更新：silent=True 为后台自动检查（发现新版默认自动升级），否则手动。"""
        servers = self.server_candidates()
        if not servers:
            if not silent:
                self.notify("无法检查更新", "尚未配置服务器地址。")
            return False, "尚未配置服务器"
        self.last_update_check = time.time()
        manifest, last_error = None, None
        for server in servers:
            try:
                manifest = updater.fetch_manifest(server, "admin")
                self.active_server = server
                break
            except updater.UpdateError as exc:
                last_error = exc
                log("版本检查失败（%s）：%s" % (server, exc))
        if manifest is None:
            log("版本检查失败：%s" % last_error)
            if not silent:
                self.notify("检查更新失败", str(last_error or "无法连接服务器"))
            return False, str(last_error or "无法连接服务器")
        latest = str(manifest.get("version") or "").strip()
        if not latest:
            return False, "服务器未返回版本号"
        available = updater.is_newer(latest, VERSION)
        self._update_manifest = manifest if available else None
        self.latest_version = latest if available else ""
        self.config["latest_version"] = self.latest_version
        self.config["update_download"] = str(manifest.get("download") or "")
        save_config(self.config)
        self.refresh_icon()
        if not available:
            if not silent:
                self.notify("已是最新版本", "当前版本 V%s" % VERSION)
            return False, latest
        if silent:
            if not self._auto_update_allowed():
                # 自动更新关闭（或 HCC_NO_AUTO_UPDATE=1）：只提醒一次，等用户手动更新
                if self.config.get("last_update_notice") != latest:
                    self.config["last_update_notice"] = latest
                    save_config(self.config)
                    self.notify("发现新版本 V%s" % latest,
                                "当前 V%s，可在托盘菜单手动更新。" % VERSION)
                return True, latest
            self.notify("发现新版本 V%s，正在自动更新…" % latest,
                        "下载并校验安装包后托盘会自动重启。")
            ok, _message = self.apply_update_now(manifest)
            if ok:
                self._finish_after_update()
            return True, latest
        # 手动检查：确认后立即更新
        if not messagebox.askyesno(
            TITLE,
            "发现新版本 V%s（当前 V%s）。\n\n将自动下载并重启托盘完成更新，是否继续？"
            % (latest, VERSION),
        ):
            return True, latest
        ok, _message = self.apply_update_now(manifest)
        if ok:
            self._finish_after_update()
        return True, latest

    def _update_menu_click(self):
        """3.6.2：菜单更新项回调只启动后台线程，立即返回（不阻塞托盘 UI）。"""
        if getattr(self, "_update_finished", False):
            self.notify("更新进行中", "托盘正在退出完成更新，请稍候。")
            return
        threading.Thread(target=self._manual_update_task, daemon=True).start()

    def _manual_update_task(self):
        """后台线程：手动检查/立即更新（网络与下载都不在 pystray 回调线程执行）。"""
        try:
            if self.latest_version and getattr(self, "_update_manifest", None):
                self._open_update_task()
            else:
                self.check_update(silent=False)
        except Exception as exc:  # noqa: BLE001 - 后台更新异常不影响托盘
            log("手动检查更新异常：%r" % (exc,))
            self.notify("检查更新失败", "请稍后重试（详见日志）。")

    def _open_update_task(self):
        """后台线程：有已发现的 manifest 时确认后更新，否则转为手动检查。"""
        if getattr(self, "_update_finished", False):
            return
        manifest = getattr(self, "_update_manifest", None)
        if not manifest:
            self.check_update(silent=False)
            return
        latest = str(manifest.get("version") or "")
        if not messagebox.askyesno(
            TITLE,
            "将自动下载并重启托盘完成更新到 V%s，是否继续？" % latest,
        ):
            return
        ok, _message = self.apply_update_now(manifest)
        if ok:
            self._finish_after_update()

    def open_update(self, *_):
        """菜单「立即更新到 Vx」：pystray 回调只起后台线程，确认/下载都在后台执行。"""
        self._update_menu_click()

    def open_download_page(self, *_):
        """兜底：打开浏览器手动下载安装包（首次安装或自动更新不可用时）。"""
        server = api_client.normalize_server(
            self.active_server or self.config.get("server", "")
        )
        download = self.config.get("update_download") or \
            "/api/source/download?target=admin"
        if not server:
            self.edit_config(first_time=True)
            return
        try:
            os.startfile(server + download if download.startswith("/") else download)
        except OSError as exc:
            self.notify("无法打开更新下载", str(exc))

    def toggle_auto_update(self, *_):
        self.config["auto_update"] = not bool(self.config.get("auto_update", True))
        save_config(self.config)
        self.notify("自动更新已开启" if self.config["auto_update"] else "自动更新已关闭",
                    "可在托盘菜单随时切换。")
        self.refresh_icon()

    def refresh_icon(self):
        icon = getattr(self, "icon", None)
        if not icon:
            return
        data = getattr(self, "data", {}) or {}
        status = getattr(self, "current_status", "")
        # 状态色沿用原有语义：绿=服务正常无异常、琥珀=在线但有异常、红=离线/未连接
        if status == "服务在线":
            color = (ui_kit.COLORS["accent"] if not data.get("abnormal")
                     else ui_kit.COLORS["warn"])
        else:
            color = ui_kit.COLORS["danger"]
        try:
            icon.icon = make_icon(color)
            icon.title = "%s · %s" % (TITLE, self.status_line())
            icon.update_menu()
        except Exception:
            pass

    def status_line(self):
        data = getattr(self, "data", {}) or {}
        last_error = getattr(self, "last_error", "")
        current_status = getattr(self, "current_status", "")
        if self.needs_config():
            return "● 待配置门户账号"
        if current_status == "无访问权限":
            return "● 无访问权限 · " + last_error[:40]
        if current_status != "服务在线":
            return "● 服务离线 · " + (last_error[:40] or "正在重试")
        return "● 在线 %s/%s · 今日已采 %s" % (
            data.get("online", 0), data.get("total", 0),
            data.get("today_collected", 0))

    def refresh_web_url(self):
        if self.config.get("web_url"):
            return
        self.config["web_url"] = self.config.get("server", "").rstrip("/")
        save_config(self.config)

    def open_dashboard(self, *_):
        using_fallback = (
            api_client.normalize_server(self.active_server)
            == api_client.normalize_server(self.config.get("server_fallback", ""))
        )
        url = (
            self.config.get("web_url_fallback")
            if using_fallback else self.config.get("web_url")
        ) or self.active_server or self.config.get("server")
        if not url:
            self.edit_config(first_time=True)
            return
        os.startfile(url.rstrip("/") + "/")

    def open_abnormal(self, *_):
        self.open_dashboard()

    def export_report(self, *_):
        try:
            month = dt.date.today().strftime("%Y-%m")
            folder = Path.home() / "Downloads"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / ("主机资产报表_%s.xlsx" % month)
            token = self.ensure_portal_token()
            api_client.download(
                self.active_server or self.config["server"],
                "/api/export/xlsx?month=" + urllib.parse.quote(month),
                str(path),
                token,
            )
            self.notify("报表已导出", str(path))
            os.startfile(str(path))
        except Exception as exc:  # noqa: BLE001
            self.notify("报表导出失败", str(exc))
            log("报表导出失败：%s" % exc)

    def show_status(self, *_):
        self.poll_once(silent=True)
        self.open_dashboard()

    # ------------------------------------------------------------- 连接设置（3.3 设计系统）
    def _status_snapshot(self) -> tuple[str, str]:
        """(状态文案, 设计令牌色调)：沿用原有 current_status 语义。"""
        if self.needs_config():
            return "未连接", "muted"
        status = str(getattr(self, "current_status", "") or "未连接")
        if status == "服务在线":
            return status, "accent"
        if status == "正在连接":
            return status, "warn"
        return status, "danger"

    def edit_config(self, *_ , first_time: bool = False):
        """连接设置：品牌头 + 服务状态（含刷新设置）/ 服务地址 / 企业门户三卡 + 固定底部操作区。

        紧凑布局：首屏（含 1366×768 钳制到 648 高时）即可完整看到全部字段，无需滚动。
        """
        def dialog():
            with self.gui_lock:
                ui_kit.enable_dpi_awareness()
                root = tk.Tk()
                self._tk_root = root
                colors = ui_kit.COLORS
                ui_kit.apply_window(root, 620, 680, title="HCC 管理端连接设置")
                status_text, status_tone = self._status_snapshot()

                head = ui_kit.brand_header(
                    root, "HCC 管理端",
                    "使用企业门户账号登录，实时查看资产状态与异常",
                    version=VERSION)
                head.pack(fill="x", padx=24, pady=(14, 8))
                # 连接状态徽标（颜色跟随状态，而非固定的绿色）
                try:
                    badge_box = head.grid_slaves(row=0, column=2)[0]
                except (IndexError, tk.TclError):
                    badge_box = head
                ui_kit.Badge(badge_box, status_text, status_tone).pack(
                    side="right", padx=(0, 8))

                # ---- 滚动内容区（1366×768 下高度被钳制时仍可完整查看）
                scroll = ui_kit.ScrollArea(root, bg=colors["bg"])
                scroll.pack(fill="both", expand=True, padx=(20, 12), pady=(0, 4))
                content = scroll.body
                card_bg = colors["card"]

                entries = {}

                def add_field(card, key, label, value, *, required=False,
                              show=None, hint="", label_width=88, pady=2):
                    field = ui_kit.Field(card.body, label, value, required=required,
                                         show=show, hint=hint, label_width=label_width)
                    field.pack(fill="x", pady=pady)
                    entries[key] = field
                    return field

                def add_pair(card, left, right):
                    """两列紧凑布局（同一行放两个 Field），节省首屏高度。"""
                    row = tk.Frame(card.body, bg=card_bg)
                    row.pack(fill="x", pady=2)
                    row.columnconfigure(0, weight=1, uniform="field")
                    row.columnconfigure(1, weight=1, uniform="field")
                    for column, spec in ((0, left), (1, right)):
                        field = ui_kit.Field(
                            row, spec["label"], spec.get("value", ""),
                            required=spec.get("required", False),
                            show=spec.get("show"),
                            hint=spec.get("hint", ""),
                            label_width=spec.get("label_width", 60))
                        field.grid(row=0, column=column, sticky="ew",
                                   padx=(0, 5) if column == 0 else (5, 0))
                        entries[spec["key"]] = field

                # ---- 卡：服务状态（刷新设置并入本卡，压缩首屏高度）
                status_card = ui_kit.Card(content, "服务状态",
                                          "按刷新间隔自动轮询", pad=12)
                status_card.pack(fill="x", pady=(0, 10))
                status_row = tk.Frame(status_card.body, bg=card_bg)
                status_row.pack(fill="x")
                ui_kit.status_dot(status_row, status_tone, size=8).pack(
                    side="left", padx=(0, 7))
                tk.Label(status_row, text=status_text, bg=card_bg,
                         fg=colors["text"], font=ui_kit.font(11, "bold")).pack(
                    side="left")
                try:
                    poll_now = max(10, int(self.config.get("poll_seconds", 30) or 30))
                except (TypeError, ValueError):
                    poll_now = 30
                tk.Label(status_row, text="每 %d 秒自动刷新" % poll_now,
                         bg=card_bg, fg=colors["muted"],
                         font=ui_kit.font(8)).pack(side="right")
                server_row = tk.Frame(status_card.body, bg=card_bg)
                server_row.pack(fill="x", pady=(6, 0))
                tk.Label(server_row, text="当前服务器", bg=card_bg,
                         fg=colors["muted"], font=ui_kit.font(9)).pack(side="left")
                current_server = (getattr(self, "active_server", "")
                                  or self.config.get("server", "") or "未配置")
                tk.Label(server_row, text=str(current_server), bg=card_bg,
                         fg=colors["sub"], font=ui_kit.font(9)).pack(
                    side="left", padx=(10, 0))
                add_field(status_card, "poll_seconds", "刷新间隔（秒）",
                          self.config.get("poll_seconds", 30),
                          hint="最小 10 秒，默认 30 秒", label_width=104)
                last_error = str(getattr(self, "last_error", "") or "")
                if last_error:
                    tk.Label(status_card.body, text="最近错误：" + last_error[:120],
                             bg=card_bg, fg=colors["warn"], font=ui_kit.font(8),
                             anchor="w", justify="left", wraplength=470).pack(
                        fill="x", pady=(4, 0))

                # ---- 卡：HCC 服务地址（两列：API+兜底 / 网页+网页兜底）
                server_card = ui_kit.Card(content, "HCC 服务地址",
                                          "采集数据上报与资产看板入口", pad=12)
                server_card.pack(fill="x", pady=(0, 10))
                add_pair(server_card,
                         {"key": "server", "label": "API 地址",
                          "value": self.config.get("server", ""),
                          "required": True},
                         {"key": "server_fallback", "label": "兜底地址",
                          "value": self.config.get("server_fallback", ""),
                          "required": True})
                add_pair(server_card,
                         {"key": "web_url", "label": "网页地址",
                          "value": self.config.get("web_url", "")},
                         {"key": "web_url_fallback", "label": "网页兜底",
                          "value": self.config.get("web_url_fallback", "")})

                # ---- 卡：企业门户（门户 API 独占一行，用户名/密码并排）
                portal_card = ui_kit.Card(content, "企业门户",
                                          "仅授权角色可查看资产数据", pad=12)
                portal_card.pack(fill="x", pady=(0, 6))
                add_field(portal_card, "portal_api_url", "门户 API",
                          self.config.get("portal_api_url", ""),
                          required=True, label_width=74)
                password_hint = ("留空则沿用已保存的密码"
                                 if self.config.get("portal_password_enc")
                                 else "首次配置需要填写门户密码")
                add_pair(portal_card,
                         {"key": "portal_username", "label": "用户名",
                          "value": self.config.get("portal_username", ""),
                          "required": True, "label_width": 58},
                         {"key": "portal_password", "label": "密码",
                          "value": "", "show": "*", "hint": password_hint,
                          "label_width": 58})
                # 底部留白：滚动到底时最后一张卡片的圆角不会被裁掉
                tk.Frame(content, bg=colors["bg"], height=6).pack(fill="x")

                # ---- 底部固定操作区
                footer = tk.Frame(root, bg=colors["bg"])
                footer.pack(side="bottom", fill="x", padx=24, pady=(0, 14))
                tk.Frame(footer, bg=colors["line_soft"], height=1).pack(
                    fill="x", pady=(0, 8))
                banner_holder = tk.Frame(footer, bg=colors["bg"])
                banner_holder.pack(fill="x")
                error_banner = ui_kit.ErrorBanner(banner_holder)
                error_banner.hide()

                def show_error(message, error_fields=()):
                    for field in entries.values():
                        field.set_error(False)
                    for field in error_fields:
                        if field is not None:
                            field.set_error(True)
                    error_banner.show(message)
                    try:
                        root.bell()
                    except tk.TclError:
                        pass

                def save():
                    server = api_client.normalize_server(
                        entries["server"].get().strip())
                    server_fallback = api_client.normalize_server(
                        entries["server_fallback"].get().strip()
                    )
                    web = entries["web_url"].get().strip() or server
                    web_fallback = entries["web_url_fallback"].get().strip() or \
                        server_fallback
                    portal_api = api_client.normalize_server(
                        entries["portal_api_url"].get().strip()
                    )
                    username = entries["portal_username"].get().strip()
                    password = entries["portal_password"].get()
                    try:
                        poll = max(10, int(
                            entries["poll_seconds"].get().strip() or 30))
                    except ValueError:
                        show_error("刷新间隔必须是整数。",
                                   [entries["poll_seconds"]])
                        return
                    if not server:
                        show_error("API 地址不能为空。", [entries["server"]])
                        return
                    if not server_fallback:
                        show_error("HCC 兜底地址不能为空。",
                                   [entries["server_fallback"]])
                        return
                    if not portal_api:
                        show_error("企业门户 API 地址不能为空。",
                                   [entries["portal_api_url"]])
                        return
                    if not username:
                        show_error("门户用户名不能为空。",
                                   [entries["portal_username"]])
                        return
                    if not password and not self.config.get("portal_password_enc"):
                        show_error("首次配置需要填写门户密码。",
                                   [entries["portal_password"]])
                        return
                    self.config.update({
                        "server": server,
                        "server_fallback": server_fallback,
                        "web_url": api_client.normalize_server(web),
                        "web_url_fallback": api_client.normalize_server(web_fallback),
                        "portal_api_url": portal_api,
                        "portal_username": username,
                        "portal_password_enc": (
                            protect(password) if password
                            else self.config.get("portal_password_enc", "")
                        ),
                        "portal_token_enc": "",
                        "poll_seconds": poll,
                        "autostart": True,
                    })
                    self.config.pop("admin_token", None)
                    save_config(self.config)
                    set_autostart(True)
                    self.current_status = "正在连接"
                    self.poll_event.set()
                    root.destroy()
                    threading.Thread(target=lambda: self.poll_once(silent=False),
                                     daemon=True).start()

                actions = tk.Frame(footer, bg=colors["bg"])
                actions.pack(fill="x", pady=(6, 0))
                save_button = ui_kit.Button(actions, "保存并连接", save,
                                            kind="primary")
                save_button.pack(side="right")
                if not first_time:
                    ui_kit.Button(actions, "取消", root.destroy,
                                  kind="secondary").pack(side="right", padx=(0, 10))

                def on_return(_event=None):
                    try:
                        focused = root.focus_get()
                    except tk.TclError:
                        focused = None
                    if isinstance(focused, tk.Entry):
                        save()

                root.bind("<Return>", on_return)
                root.bind("<KP_Enter>", on_return)
                try:
                    root.mainloop()
                finally:
                    if getattr(self, "_tk_root", None) is root:
                        self._tk_root = None
        threading.Thread(target=dialog, daemon=True).start()

    def toggle_autostart(self, *_):
        enabled = not bool(self.config.get("autostart", True))
        ok, note = set_autostart(enabled)
        if ok:
            self.config["autostart"] = enabled
            save_config(self.config)
        self.notify("开机自启", note)
        self.refresh_icon()

    def open_log(self, *_):
        try:
            if os.path.isfile(log_path()):
                subprocess.Popen(["notepad.exe", log_path()])
            else:
                os.startfile(app_dir())
        except OSError as exc:
            self.notify("无法打开日志", str(exc))

    def notify(self, title, message):
        icon = getattr(self, "icon", None)
        if not icon:
            return
        try:
            icon.notify(str(message)[:180], str(title)[:60])
        except Exception:
            pass

    def quit(self, *_):
        log("用户退出管理端托盘")
        try:
            tray_splash.stop(getattr(self, "splash", None))
        except Exception:  # noqa: BLE001 - 退出阶段不能抛异常
            pass
        self.stop_event.set()
        if self.icon:
            self.icon.stop()


def main() -> int:
    if "--check" in sys.argv:
        # 检查模式（计划任务/自检）只做一次接口连通性检查，绝不触发自动更新
        tray = AdminTray()
        tray.poll_once(silent=True)
        return 0 if tray.current_status == "服务在线" else 1
    ok, handle = single_instance()
    if not ok:
        log("已有管理端托盘实例")
        return 0
    try:
        return AdminTray().run()
    finally:
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)


if __name__ == "__main__":
    sys.exit(main())
