# -*- coding: utf-8 -*-
"""HCC 员工端托盘：首次配置、每日采集、心跳、断网补传、开机自启。"""
from __future__ import annotations

import ctypes
import datetime as dt
import base64
import faulthandler
import glob
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import winreg
from pathlib import Path
from tkinter import messagebox, ttk

from . import api_client, config, native_collect, profile_store, serial_number, ui_kit, updater

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - source env fallback
    pystray = None
    Image = ImageDraw = None


TITLE = "HCC 主机资产托盘"
VERSION = "3.7.1"
HEARTBEAT_SECONDS = 300
RETRY_SECONDS = 60
UPDATE_CHECK_SECONDS = 6 * 3600
DASHBOARD_PATH = ""

# 3.1：设备回收 / 归还申请相关常量（与服务端契约保持一致）
RETURN_PENDING = "待验收"
RETURN_KIND_NORMAL = "设备归还"
RETURN_KIND_RESIGN = "离职设备归还"
RECYCLED_STATUS = "设备已回收，待重新登录"
RECYCLED_DETAIL = "设备已回收，请重新填写人员信息"
RETURN_SUBMITTED_STATUS = "已提交设备归还申请，等待管理员验收"
RETURN_CONFIRM_SECONDS = 5          # 二次确认按钮的倒计时秒数
RECYCLE_BINDING_STATES = ("设备回收", "离职设备回收", "设备正常归还")

# 3.6：待管理员验收 / 重新登录状态机
WAITING_PENDING_REASON = "待管理员验收归还"
WAITING_RELOGIN_SECONDS = 10        # 设备回收/确认验收后进入重新登录的倒计时
AGENT_STATE_POLL_SECONDS = 10       # /api/agent/state 轮询周期
UPDATE_EXIT_WATCHDOG_SECONDS = 8    # 更新子进程启动后仍未退出则强制结束当前进程
WAITING_REASONS = ("设备回收", "离职设备回收", "设备正常归还", WAITING_PENDING_REASON)

# 3.6.1：回收完成后必须强制重新登录
RELOGIN_DIALOG_ATTEMPTS = 3
RELOGIN_DIALOG_RETRY_SECONDS = 1.0

# 入职时间归一化：实现放在 profile_store，这里重导出方便界面/测试直接引用
normalize_date = profile_store.normalize_date
normalize_onboard_date = profile_store.normalize_onboard_date

# 3.5：部门下拉的内置兜底列表（与 profile_store 同源，供测试/旧代码引用）
DEFAULT_DEPARTMENTS = profile_store.DEFAULT_DEPARTMENTS


def _now() -> dt.datetime:
    return dt.datetime.now()


def _time_text(value: dt.datetime | None = None) -> str:
    return (value or _now()).strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return _now().strftime("%Y-%m-%d")


def _parse_time_text(value) -> dt.datetime | None:
    """解析 %Y-%m-%d %H:%M:%S 文本；失败返回 None（用于等待倒计时）。"""
    try:
        return dt.datetime.strptime(str(value or ""), "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- 单 Tk Root / UI 调度（3.7.1 T4）
class UiDispatcher:
    """UI 调度器：后台线程只投递回调，所有 Tk 操作在 root 主线程执行。"""

    def __init__(self, root):
        self.root = root
        self._queue = queue.Queue()
        self._after_id = None
        self._stopped = False
        self._schedule()

    def _schedule(self):
        if self._stopped:
            return
        try:
            self._after_id = self.root.after(30, self._drain)
        except tk.TclError:
            self._stopped = True

    def _drain(self):
        while True:
            try:
                fn = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - 单个 UI 任务异常不能拖垮主循环
                config.log("UI 任务执行异常：%r" % (exc,))
                traceback.print_exc()
        self._schedule()

    def post(self, fn) -> bool:
        if self._stopped:
            return False
        self._queue.put(fn)
        return True

    def call(self, fn, timeout: float = 10.0):
        """在 root 线程同步执行 fn（后台线程等待；Tk 主线程直接执行）。"""
        if threading.current_thread() is threading.main_thread():
            return fn()
        done = threading.Event()
        box, errors = {}, []

        def wrapper():
            try:
                box["value"] = fn()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                done.set()

        if not self.post(wrapper):
            raise RuntimeError("UI 调度器已停止")
        if not done.wait(max(1.0, float(timeout))):
            raise TimeoutError("UI 回调等待超时")
        if errors:
            raise errors[0]
        return box.get("value")

    def stop(self):
        self._stopped = True


_CRASH_LOG_FILE = None


def crash_log_path() -> str:
    return os.path.join(config.app_dir(), "crash.log")


def _append_crash_log(text: str) -> None:
    try:
        with open(crash_log_path(), "a", encoding="utf-8") as output:
            output.write(text)
    except OSError:
        pass


def enable_crash_logging() -> None:
    """faulthandler + sys.excepthook + threading.excepthook 统一写 crash.log。"""
    global _CRASH_LOG_FILE
    try:
        _CRASH_LOG_FILE = open(crash_log_path(), "a", encoding="utf-8", buffering=1)
        faulthandler.enable(_CRASH_LOG_FILE, all_threads=True)
    except Exception:  # noqa: BLE001 - 崩溃日志失败不影响托盘
        _CRASH_LOG_FILE = None

    def _excepthook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        _append_crash_log("[%s] 主线程未捕获异常 pid=%s tid=%s\n%s\n"
                          % (_time_text(), os.getpid(),
                             threading.get_ident(), text))
        config.log("主线程未捕获异常：%r" % (exc,))

    def _thread_excepthook(args):
        text = "".join(traceback.format_exception(
            args.exc_type, args.exc_value, args.exc_traceback))
        _append_crash_log("[%s] 线程未捕获异常 thread=%s pid=%s\n%s\n"
                          % (_time_text(), getattr(args.thread, "name", "?"),
                             os.getpid(), text))
        config.log("线程未捕获异常：%r" % (args.exc_value,))

    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    config.log("崩溃日志已启用：%s" % crash_log_path())


def _is_recycled(profile: dict) -> bool:
    """本地是否处于「设备已回收，待重新登录」状态。"""
    if str(profile.get("绑定状态") or "") in RECYCLE_BINDING_STATES:
        return True
    return RECYCLED_STATUS in str(profile.get("上次状态") or "")


def _return_pending(profile: dict) -> bool:
    """本地是否存在待验收的归还申请。"""
    return str(profile.get("归还状态") or "") == RETURN_PENDING


def _seconds(delta: float):
    time.sleep(max(0.2, min(delta, 5.0)))


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return '"%s"' % os.path.abspath(sys.executable)
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "main.py")
    return '"%s" "%s" --tray' % (sys.executable, script)


def set_autostart(enabled: bool) -> tuple[bool, str]:
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, "HCCCollector", 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, "HCCCollector")
                except FileNotFoundError:
                    pass
        return True, "已开启开机自启" if enabled else "已关闭开机自启"
    except OSError as exc:
        config.log("设置开机自启失败：%s" % exc)
        return False, "设置开机自启失败：%s" % exc


def single_instance() -> tuple[bool, object]:
    if os.name != "nt":
        return True, None
    kernel32 = ctypes.windll.kernel32
    suffix = os.environ.get("HCC_AGENT_INSTANCE_SUFFIX", "")
    handle = kernel32.CreateMutexW(None, False, "Local\\HCCCollectorAgent" + suffix)
    if not handle:
        return False, None
    if kernel32.GetLastError() == 183:
        kernel32.CloseHandle(handle)
        return False, None
    return True, handle


def make_icon(color: str = "#38d996"):
    """托盘图标：品牌波形 + 右下状态点（统一走 ui_kit 设计系统）。"""
    image = ui_kit.make_tray_icon(color)
    if image is not None:
        return image
    if Image is None:  # pragma: no cover - 缺 PIL 时托盘本身不可用
        return None
    fallback = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(fallback)
    draw.rounded_rectangle((3, 3, 61, 61), radius=17, fill="#122139")
    draw.line((17, 33, 24, 33, 28, 25, 34, 39, 40, 29, 47, 33),
              fill=color, width=3, joint="curve")
    return fallback


def _prepare_pystray_elevated():
    """Skip pystray's optional message-filter call that fails in elevated sessions."""
    try:
        from pystray import _win32 as backend
        backend.win32.ChangeWindowMessageFilterEx = lambda *args: 0
    except Exception as exc:  # noqa: BLE001
        config.log("托盘兼容初始化提示：%r" % exc)


def department_allowed(value, options) -> bool:
    """3.5：部门必须是下拉选项之一（不允许自由文本/非列表旧值）。"""
    text = str(value or "").strip()
    if not text:
        return False
    return text in [str(item) for item in (options or [])]


def _person_fields(profile: dict, rec: dict | None = None) -> dict:
    """人员上报字段：姓名/部门/职务 + 3.1 新增的 入职时间/设备序列号。"""
    rec = rec or {}
    onboard = normalize_date(profile.get("入职时间", ""))
    return {
        "姓名": profile.get("姓名", ""),
        "部门": profile.get("部门", ""),
        "职务": profile.get("职务", ""),
        "入职时间": onboard,
        "设备序列号": str(profile.get("设备序列号") or rec.get("设备序列号") or "").strip(),
    }


def make_payload(profile: dict, rec: dict) -> dict:
    payload = dict(rec)
    payload.update(_person_fields(profile, rec))
    payload.update({
        "上报时间": _time_text(),
        "上报来源": "hcc-agent",
        "托盘版本": VERSION,
    })
    return payload


def register_payload(profile: dict, rec: dict | None = None) -> dict:
    rec = rec or profile.get("上次记录") or {}
    payload = make_payload(profile, rec)
    payload["机器指纹"] = profile.get("机器指纹") or rec.get("机器指纹", "")
    payload["计算机名"] = (profile.get("计算机名") or rec.get("计算机名")
                       or os.environ.get("COMPUTERNAME", ""))
    return payload


class Agent:
    def __init__(self):
        self.profile = profile_store.load()
        self.icon: pystray.Icon | None = None
        self.stop_event = threading.Event()
        self.force_collect = threading.Event()
        self.refresh_menu = threading.Event()
        self.worker_thread: threading.Thread | None = None
        self.gui_lock = threading.Lock()
        self.last_error = ""
        self.configured_this_run = False
        self.remote_removal_started = False
        # 3.1：回收处理每次进程只弹一次资料框，避免无限弹窗
        self.recycled_this_run = False
        # 3.2：最近一次检查到的新版本 manifest（下载/校验信息，供「立即更新」使用）
        self._update_manifest: dict | None = None
        # 3.2：更新检查防重入锁（启动时 worker 与 _on_ready 会同时触发检查，避免重复下载）
        self._update_guard = threading.Lock()
        # 3.3：更新进度窗是否打开（避免重复弹多个更新窗）
        self._update_window_open = False
        # 3.6：等待验收 / 重新登录状态机
        self._waiting_window_state: dict = {}
        self._waiting_open_lock = threading.Lock()
        self._relogin_scheduled = False
        self._relogin_dispatch_pending = False
        self._update_finished = False
        self._update_watchdog_armed = False
        # 3.6.1：回收后重新登录资料框（防叠加/失败重试标记）
        self._relogin_dialog_open = False
        self._relogin_failed = False
        # 3.6.3：启动状态路由（完成前不打开任何窗口，只执行一次）
        self._startup_routing = False
        self._startup_routed = False
        self._startup_route_running = False
        # 3.7.1 T4：单 Tk Root / UI 调度 / 同时最多一个交互窗口
        self.root = None
        self._ui = None
        self._icon_thread = None
        self._active_window = None
        self._active_kind = ""
        # 3.7.1 T5：绑定事务（epoch + 锁 + 保存快照）
        self._bind_epoch = 0
        self._bind_in_progress = False
        self._bind_lock = threading.Lock()
        self._saved_profile_snapshot = None
        self._relogin_deferred = False
        # 3.7.1 T6：仅显式退出（用户退出/更新/远程删除）才写 clean_exit，
        # 主循环意外返回时不能写干净标记，否则守护不会拉起。
        self._exit_requested = False

    # ------------------------------------------------------------- 进程生命周期 / 单 Root
    def run(self) -> int:
        ui_kit.enable_dpi_awareness()
        if pystray is None:
            config.log("缺少 pystray/Pillow，无法启动托盘")
            messagebox.showerror(TITLE, "托盘组件缺失，请重新安装客户端。")
            return 2
        _prepare_pystray_elevated()
        if self.profile.get("开机自启", True):
            set_autostart(True)
        enable_crash_logging()
        self._clear_clean_exit_marker()
        self.root = tk.Tk()
        self.root.withdraw()
        self._ui = UiDispatcher(self.root)
        menu = self._build_menu()
        self.icon = pystray.Icon("HCCCollector", make_icon(self._color()),
                                 "HCC 主机资产托盘", menu)
        self.worker_thread = threading.Thread(target=self._worker, daemon=True,
                                              name="hcc-worker")
        self.worker_thread.start()
        self._icon_thread = threading.Thread(target=self._run_icon_loop, daemon=True,
                                             name="hcc-icon")
        self._icon_thread.start()
        self._ensure_guardian()
        config.log("单 Tk Root 已就绪（主线程 mainloop），图标线程已启动")
        try:
            self.root.mainloop()
        except Exception as exc:  # noqa: BLE001 - 主循环异常必须记录后退出
            config.log("Tk mainloop 异常：%r" % (exc,))
            traceback.print_exc()
        finally:
            self.stop_event.set()
            try:
                if self._ui is not None:
                    self._ui.stop()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.root.destroy()
            except tk.TclError:
                pass
            if getattr(self, "_exit_requested", False):
                self._write_clean_exit_marker("mainloop-exit")
            else:
                config.log("主循环意外退出（未请求退出），不写 clean_exit，等待守护拉起")
            config.log("Tk mainloop 已退出，进程准备结束")
        return 0

    def _run_icon_loop(self) -> None:
        """pystray 图标在 daemon 线程运行；退出时唤醒主线程 mainloop。"""
        try:
            self.icon.run(setup=self._on_ready)
        except Exception as exc:  # noqa: BLE001 - 图标线程异常必须唤醒主线程退出
            config.log("图标线程异常退出：%r" % (exc,))
            traceback.print_exc()
            self._ui_call(lambda: self.root.quit())

    def _ensure_guardian(self) -> None:
        """3.7.1 T6：随托盘启动守护进程（崩溃自动拉起；测试/源码默认不启动）。"""
        if getattr(sys, "frozen", False) is False:
            enabled = os.environ.get("HCC_ENABLE_SOURCE_GUARDIAN", "").strip().lower()
            if enabled not in ("1", "true", "yes", "on"):
                config.log("源码模式默认不启动守护进程（HCC_ENABLE_SOURCE_GUARDIAN=1 可启用）")
                return
        if os.environ.get("HCC_WATCHDOG_CHILD", "").strip() in ("1", "true", "yes"):
            return
        if os.environ.get("HCC_NO_GUARDIAN", "").strip().lower() in ("1", "true", "yes", "on"):
            config.log("HCC_NO_GUARDIAN=1，跳过启动守护进程")
            return
        try:
            if getattr(sys, "frozen", False):
                exe = os.path.abspath(sys.executable)
            else:
                exe = os.path.join(os.path.dirname(os.path.dirname(
                    os.path.abspath(__file__))), "main.py")
            command = ([sys.executable, exe] if exe.lower().endswith(".py") else [exe])
            command += ["--watchdog", "--parent-pid", str(os.getpid())]
            creationflags = 0
            if os.name == "nt":
                creationflags = 0x00000008 | 0x00000200
            subprocess.Popen(command, cwd=os.path.dirname(exe) or None,
                             env=os.environ.copy(), creationflags=creationflags,
                             close_fds=True)
            config.log("守护进程已启动：%s" % " ".join(command))
        except Exception as exc:  # noqa: BLE001 - 守护启动失败不影响托盘
            config.log("启动守护进程失败：%r" % (exc,))

    def _request_process_exit(self, reason: str = "exit") -> None:
        """统一退出：停止图标并让主线程 mainloop 退出。"""
        config.log("请求进程退出：%s" % reason)
        self._exit_requested = True
        self.stop_event.set()
        icon = getattr(self, "icon", None)
        if icon is not None:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                pass
        root = getattr(self, "root", None)
        if root is not None:
            self._ui_call(lambda: root.quit())

    def _marker_path(self, name: str) -> str:
        return os.path.join(config.app_dir(), name)

    def _clear_clean_exit_marker(self) -> None:
        for name in ("clean_exit.flag", "update.marker"):
            try:
                os.remove(self._marker_path(name))
            except OSError:
                pass

    def _write_clean_exit_marker(self, reason: str) -> None:
        try:
            with open(self._marker_path("clean_exit.flag"), "w", encoding="utf-8") as out:
                out.write("%s %s\n" % (_time_text(), reason))
        except OSError:
            pass

    def _write_update_marker(self, version: str) -> None:
        try:
            with open(self._marker_path("update.marker"), "w", encoding="utf-8") as out:
                out.write("%s %s\n" % (_time_text(), version or "update"))
        except OSError:
            pass

    def _ui_call(self, fn, timeout: float = 10.0):
        """在 Tk 主线程执行 fn（后台线程安全）；无 root（单元测试）时直接执行。"""
        ui = getattr(self, "_ui", None)
        if ui is None:
            return fn()
        try:
            return ui.call(fn, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - UI 调度失败不能拖垮调用线程
            config.log("UI 调度失败：%r" % (exc,))
            return None

    def _ui_post(self, fn) -> bool:
        ui = getattr(self, "_ui", None)
        if ui is None:
            fn()
            return True
        return ui.post(fn)

    def _present_window(self, kind: str, build, on_close=None,
                        replace: bool = False) -> bool:
        """在单 root 上创建唯一的交互 Toplevel（后台线程安全）。"""
        ui = getattr(self, "_ui", None)
        root = getattr(self, "root", None)
        if ui is None or root is None:
            config.log("UI: 无 Tk root，跳过窗口 %s（测试/无界面环境）" % kind)
            return False

        def create():
            existing = getattr(self, "_active_window", None)
            if existing is not None:
                try:
                    if existing.winfo_exists():
                        if replace:
                            config.log("UI: 状态变化，替换当前窗口 %s -> %s"
                                       % (getattr(self, "_active_kind", ""), kind))
                            try:
                                existing.destroy()
                            except tk.TclError:
                                pass
                            self._active_window = None
                            self._active_kind = ""
                        else:
                            existing.deiconify()
                            existing.lift()
                            existing.focus_force()
                            config.log("UI: 已有交互窗口 %s，置前并忽略新窗口 %s"
                                       % (getattr(self, "_active_kind", ""), kind))
                            return False
                except tk.TclError:
                    self._active_window = None
            top = tk.Toplevel(root)
            top.withdraw()
            state = {"closed": False, "top": top}
            finalized = {"done": False}

            def finalize(destroy: bool = True):
                if finalized["done"]:
                    return
                finalized["done"] = True
                state["closed"] = True
                if getattr(self, "_active_window", None) is top:
                    self._active_window = None
                    self._active_kind = ""
                if destroy:
                    try:
                        top.destroy()
                    except tk.TclError:
                        pass
                config.log("UI: 关闭窗口 %s" % kind)
                if callable(on_close):
                    try:
                        on_close()
                    except Exception as exc:  # noqa: BLE001
                        config.log("UI: 窗口 %s 关闭回调异常：%r" % (kind, exc))

            def close():
                finalize(destroy=True)

            def on_destroy(event=None):
                if event is not None and getattr(event, "widget", None) is not top:
                    return
                finalize(destroy=False)

            self._active_window = top
            self._active_kind = kind
            top.bind("<Destroy>", on_destroy)
            try:
                build(top, state, close)
            except Exception as exc:  # noqa: BLE001 - 构建失败必须释放窗口
                config.log("UI: 构建窗口 %s 失败：%r" % (kind, exc))
                traceback.print_exc()
                finalize(destroy=True)
                return False
            top.bind("<Escape>", lambda _e: close()) if kind != "update" else None
            try:
                top.deiconify()
                top.lift()
                if kind not in ("waiting",):
                    top.focus_force()
            except tk.TclError:
                pass
            config.log("UI: 打开窗口 %s" % kind)
            return True

        try:
            return bool(self._ui_call(create, timeout=12.0))
        except Exception as exc:  # noqa: BLE001
            config.log("UI: 投递窗口 %s 失败：%r" % (kind, exc))
            return False

    # ------------------------------------------------------------- lifecycle
    def _on_ready(self, icon):
        """图标就绪（3.6.3）：不直接按本地状态开窗，先后台路由服务端绑定状态。"""
        try:
            icon.visible = True
            icon.update_menu()
            if (getattr(self, "_startup_routed", False)
                    or getattr(self, "_startup_route_running", False)):
                return
            if os.environ.get("HCC_NO_STARTUP_ROUTE", "").strip().lower() in (
                    "1", "true", "yes", "on"):
                # 自动化演练/测试：跳过启动状态路由，沿用本地 profile 的旧启动逻辑
                config.log("启动状态路由已按 HCC_NO_STARTUP_ROUTE 跳过")
                self._startup_routed = True
                self._startup_routing = False
                self._fallback_local_startup()
                return
            self._startup_routing = True
            threading.Thread(target=self._startup_route, daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            self._startup_routing = False
            config.log("托盘启动初始化失败：%r" % exc)

    def _fetch_startup_state(self, profile: dict, timeout: int = 8) -> tuple:
        """启动路由查询服务端状态：返回 (state|None, http_status, detail)。

        404/410 原样返回；网络失败/503 返回 (None, 0, detail)，由调用方回退本地逻辑。
        """
        rec = profile.get("上次记录") or {}
        fingerprint = str(profile.get("机器指纹") or rec.get("机器指纹") or "")
        token = str(profile.get("机器令牌") or "")
        if not fingerprint or not token:
            return None, 0, "缺少机器令牌/机器指纹"
        last_error = None
        for server in self._server_candidates(profile):
            try:
                state = api_client.agent_state(server, fingerprint, token,
                                               timeout=timeout)
                if isinstance(state, dict):
                    profile["当前服务器地址"] = server
                    profile_store.save(profile)
                return state, 200, ""
            except api_client.ApiError as exc:
                if exc.status in (404, 410):
                    return None, exc.status, str(exc.detail or exc)
                last_error = exc
                if not self._retry_other_server(exc):
                    break
        return None, 0, str(last_error or "网络异常")

    def _handle_startup_unregistered(self, status: int, detail: str) -> None:
        """启动路由 404/410：清空机器令牌+指纹（保留服务器），打开首次配置。"""
        profile = profile_store.load()
        profile["机器令牌"] = ""
        profile["机器指纹"] = ""
        profile["绑定状态"] = "未绑定"
        profile_store.save(profile)
        self.profile = profile
        self._refresh_icon()
        title = "设备已被删除" if status == 410 else "设备未登记"
        message = ("设备已从资产系统删除，请重新填写资料。"
                   if status == 410 else "设备未在系统登记，请重新填写资料。")
        config.log("启动路由：%s（HTTP %s）-> 清空令牌/指纹，首次配置" % (title, status))
        self.notify(title, message)
        self.edit_profile(first_time=True)

    def _fallback_local_startup(self) -> None:
        """启动路由网络失败时的回退：沿用本地 profile 状态决定界面。"""
        profile = profile_store.load()
        self.profile = profile
        if self._waiting_active():
            self._open_waiting_window()
            return
        if self._relogin_required():
            self._scrub_old_info_for_relogin()
            self._open_relogin_dialog()
            return
        if self._needs_config():
            self.edit_profile(first_time=True)
            return
        self._refresh_icon()
        self.notify_status()
        if _is_recycled(profile) and profile.get("姓名"):
            self.force_collect.set()
        threading.Thread(target=self.check_update, kwargs={"silent": True},
                         daemon=True).start()

    def _apply_startup_state(self, state: dict) -> None:
        """启动路由：按服务端 /api/agent/state 决定进入哪个界面（只开一个窗口）。"""
        binding = str(state.get("绑定状态") or "").strip()
        return_state = str(state.get("归还状态") or "").strip()
        pending = (bool(state.get("待验收")) or return_state == RETURN_PENDING
                   or bool(state.get("需要等待验收")))
        need_relogin = (bool(state.get("需要重新登录"))
                        or binding in RECYCLE_BINDING_STATES)
        profile = profile_store.load()
        if binding:
            profile["绑定状态"] = binding
        profile_store.save(profile)
        self.profile = profile
        if need_relogin:
            # 回收类：清理旧信息后直接打开重新登录资料框（不再等 10 秒）
            config.log("启动路由：设备已回收（%s）-> 清理旧信息并重新登录"
                       % (binding or "需要重新登录"))
            if binding in RECYCLE_BINDING_STATES:
                profile["绑定状态"] = binding
            self._clear_recycled_profile(profile)
            profile_store.save(profile)
            self.profile = profile
            self._clear_outbox_snapshots()
            self._refresh_icon()
            self.notify("设备已回收", "请重新填写人员信息完成重新登录。")
            self._open_relogin_dialog()
            return
        if pending:
            # 待验收：设置本地等待状态并打开等待窗口
            profile["归还状态"] = RETURN_PENDING
            profile["归还类型"] = str(state.get("归还类型")
                                      or profile.get("归还类型") or RETURN_KIND_NORMAL)
            profile["归还申请时间"] = str(state.get("归还申请时间")
                                          or profile.get("归还申请时间") or "")
            profile["等待验收状态"] = "是"
            profile["等待原因"] = WAITING_PENDING_REASON
            profile["等待开始时间"] = profile.get("等待开始时间") or _time_text()
            profile["暂停采集"] = True
            profile["上次状态"] = RETURN_SUBMITTED_STATUS
            profile_store.save(profile)
            self.profile = profile
            self._refresh_icon()
            self._open_waiting_window()
            return
        if binding == "已绑定":
            if self._needs_config():
                config.log("启动路由：服务端已绑定但本地资料缺失 -> 首次配置")
                self.edit_profile(first_time=True)
                return
            # 正常启动：刷新图标/通知/按需补采/后台检查更新
            self._refresh_icon()
            self.notify_status()
            if self._daily_due():
                self.force_collect.set()
            threading.Thread(target=self.check_update, kwargs={"silent": True},
                             daemon=True).start()
            return
        # 其他/未绑定：按新登记处理
        config.log("启动路由：绑定状态=%r -> 首次配置" % binding)
        self.edit_profile(first_time=True)

    def _startup_route(self) -> None:
        """3.6.3：启动状态路由（只执行一次，完成前不打开任何窗口）。"""
        if getattr(self, "_bind_in_progress", False):
            config.log("启动路由：绑定事务进行中，1 秒后重试")
            threading.Timer(1.0, self._startup_route).start()
            return
        if (getattr(self, "_startup_routed", False)
                or getattr(self, "_startup_route_running", False)):
            return
        self._startup_route_running = True
        try:
            profile = profile_store.load()
            self.profile = profile
            if not str(profile.get("服务器地址") or "").strip():
                config.log("启动路由：未配置服务器地址 -> 首次配置")
                self.edit_profile(first_time=True)
                return
            if not self._has_agent_credentials(profile):
                config.log("启动路由：缺少机器令牌/机器指纹 -> 首次配置")
                self.edit_profile(first_time=True)
                return
            state, status, detail = self._fetch_startup_state(profile)
            if state is None and status in (404, 410):
                self._handle_startup_unregistered(status, detail)
                return
            if not isinstance(state, dict):
                config.log("启动路由：服务端状态不可用（%s），回退本地状态并等待 10 秒轮询修正"
                           % detail)
                self._fallback_local_startup()
                return
            self._apply_startup_state(state)
        except Exception as exc:  # noqa: BLE001 - 路由失败必须回退本地逻辑
            config.log("启动路由异常：%r，回退本地状态" % (exc,))
            try:
                self._fallback_local_startup()
            except Exception as fallback_exc:  # noqa: BLE001
                config.log("启动路由回退失败：%r" % (fallback_exc,))
        finally:
            self._startup_route_running = False
            self._startup_routed = True
            self._startup_routing = False
            try:
                self._refresh_icon()
            except Exception:  # noqa: BLE001
                pass

    def _startup_state_sync(self) -> None:
        """启动后同步一次服务端状态（失败静默），必要时打开等待窗口。"""
        try:
            self.refresh_agent_state(timeout=5)
        except Exception as exc:  # noqa: BLE001
            config.log("启动状态同步失败：%r" % exc)

    def _needs_config(self) -> bool:
        p = self.profile
        # 3.1：入职时间也是必填项（设备序列号可空，由采集自动补齐）
        return not all(p.get(k) for k in ("服务器地址", "姓名", "部门", "入职时间"))

    def _worker(self):
        last_heartbeat = 0.0
        last_update_check = 0.0
        last_state_check = 0.0
        while not self.stop_event.wait(1):
            try:
                self.profile = profile_store.load()
                if getattr(self, "_startup_routing", False):
                    # 3.6.3：启动状态路由完成前不做任何采集/心跳/轮询，避免抢开窗口
                    continue
                now_ts = time.time()
                # 3.7.1：等待/回收状态本地资料可能为空（needs_config=True），
                # 但必须继续轮询服务端状态，否则管理员验收后无法自动感知。
                if (now_ts - last_state_check >= AGENT_STATE_POLL_SECONDS
                        and self._has_agent_credentials(self.profile)):
                    last_state_check = now_ts
                    self.refresh_agent_state()
                if self._needs_config():
                    continue
                # 3.2：更新检查与采集暂停无关（托盘启动后 / 每 6 小时）
                if now_ts - last_update_check >= UPDATE_CHECK_SECONDS:
                    if not self._waiting_active():
                        self.check_update(silent=True)
                    last_update_check = now_ts
                if self._waiting_active():
                    # 3.6：等待管理员验收 / 重新登录期间不做采集、心跳（状态由轮询驱动）
                    continue
                if self.profile.get("暂停采集"):
                    continue
                if self._daily_due() or self.force_collect.is_set():
                    self.force_collect.clear()
                    self.collect_now(background=True)
                if now_ts - last_heartbeat >= HEARTBEAT_SECONDS:
                    self.heartbeat()
                    self.flush_outbox()
                    last_heartbeat = now_ts
            except Exception as exc:  # noqa: BLE001
                self.last_error = str(exc)
                config.log("后台循环异常：%r" % exc)
                self._refresh_icon()
                _seconds(RETRY_SECONDS)

    def _daily_due(self) -> bool:
        p = self.profile
        if not p.get("自动采集", True):
            return False
        if p.get("最后采集日期") == _today():
            return False
        raw = str(p.get("采集时间") or "09:30")
        try:
            hour, minute = [int(x) for x in raw.split(":", 1)]
            scheduled = _now().replace(hour=hour, minute=minute, second=0, microsecond=0)
        except (ValueError, TypeError):
            scheduled = _now().replace(hour=9, minute=30, second=0, microsecond=0)
        return _now() >= scheduled

    # ------------------------------------------------------------- actions
    def collect_now(self, background: bool = False) -> tuple[bool, str]:
        if getattr(self, "_startup_routing", False):
            message = "正在检查设备状态，请稍候再采集"
            self.notify("正在检查设备状态", message)
            return False, message
        if self._waiting_active():
            reason = self._waiting_reason(self.profile) or WAITING_PENDING_REASON
            message = ("当前处于「%s」，请等待管理员验收后再采集" % reason
                       if reason != WAITING_PENDING_REASON
                       else "已提交归还申请，等待管理员验收后再采集")
            self.notify("等待管理员验收", message)
            return False, message
        if self._relogin_required():
            # 3.6.1：回收后未重新登录：只提示，不退出、不采集
            message = "设备已回收，请先重新填写人员信息完成重新登录"
            self.notify("需要重新登录", message)
            return False, message
        if self._needs_config():
            if not background:
                self.edit_profile(first_time=True)
            return False, "请先完成姓名、部门、入职时间与服务器配置"
        # 3.1：采集前先确认设备没有被管理员回收，避免 register 把回收状态覆盖掉
        if self._probe_binding_before_collect():
            self._refresh_icon()
            return False, RECYCLED_DETAIL
        self._begin_bind_transaction("collect")
        self._set_status("正在采集", "Windows 原生 CIM 采集中")
        try:
            rec, meta = native_collect.collect()
            profile = profile_store.load()
            # 设备序列号：资料里没存过就取本次采集到的，保证后续上报都带上
            if not profile.get("设备序列号") and rec.get("设备序列号"):
                profile["设备序列号"] = rec.get("设备序列号", "")
            # 3.7.1 T5：register 只用保存资料时冻结的快照，避免并发清空资料
            bind_profile = self._profile_with_snapshot(profile)
            if not str(bind_profile.get("姓名") or "").strip():
                message = "人员资料不完整（姓名为空），已取消本次采集上报"
                config.log(message)
                self.notify("人员资料不完整", "请先填写姓名后再采集/上报。")
                return False, message
            payload = make_payload(bind_profile, rec)
            profile["上次采集时间"] = rec.get("采集时间", _time_text())
            profile["最后采集日期"] = _today()
            profile["上次记录"] = rec
            profile["机器指纹"] = rec.get("机器指纹", "")
            profile["计算机名"] = rec.get("计算机名", "")
            profile["上次异常"] = rec.get("异常说明", "")
            profile_store.save(profile)
            self.profile = profile
            config.log("采集完成：%s %s，耗时 %.1fs" % (
                rec.get("计算机名", ""), rec.get("处理器", ""), meta.get("seconds", 0)
            ))
            ok, note = self._register_and_push(payload)
            if ok:
                self._mark_success()
                self._set_status("今日已采集", "最近采集 %s" % _time_text())
                self._refresh_icon()
                self.notify("采集成功", "%s · %s" % (
                    rec.get("计算机名", ""), rec.get("处理器", "")))
            else:
                if _is_recycled(profile_store.load()):
                    # 设备已被回收：_handle_recycled 已写好状态，不再覆盖成“待补传”
                    self._refresh_icon()
                    return ok, note
                self._set_status("待补传", note)
                self._refresh_icon()
                self.notify("已保存，等待补传", note)
            return ok, note
        except Exception as exc:  # noqa: BLE001
            config.log("立即采集失败：%r" % exc)
            self._set_status("采集失败", str(exc))
            self._refresh_icon()
            if not background:
                messagebox.showerror(TITLE, "采集失败：\n%s\n\n日志：%s"
                                     % (exc, config.log_path()))
            return False, str(exc)
        finally:
            self._end_bind_transaction()

    def _register_and_push(self, payload: dict) -> tuple[bool, str]:
        if not str(payload.get("姓名") or "").strip():
            message = "人员资料不完整（姓名为空），已取消 register/上报"
            config.log(message)
            self.notify("人员资料不完整", "请先填写姓名后再采集/上报。")
            return False, message
        profile = profile_store.load()
        try:
            response = self._publish(profile, payload)
            self._set_status("上报成功", "服务器时间 %s" % response.get("服务器时间", ""))
            return True, "已上报：%s" % response.get("采集日", "")
        except api_client.ApiError as exc:
            if exc.status == 410:
                self._handle_remote_delete()
                return False, "管理员已删除该机器"
            if exc.status == 409:
                # 3.6：设备已被管理员回收 → 先进入「待管理员验收归还」等待窗（10 秒后重登），
                # 不把旧员工的快照放进补传队列，也不立刻清空资料
                self._begin_recycled_wait()
                return False, RECYCLED_DETAIL
            self._queue(payload, kind="snapshot")
            detail = exc.detail or str(exc)
            self._set_status("待补传", "已进入本地队列：" + detail)
            return False, detail

    @staticmethod
    def _server_candidates(profile: dict) -> list[str]:
        values = [
            profile.get("服务器地址", ""),
            profile.get("兜底服务器地址", ""),
        ]
        output, seen = [], set()
        for value in values:
            server = api_client.normalize_server(value)
            if server and server not in seen:
                seen.add(server)
                output.append(server)
        return output

    @staticmethod
    def _retry_other_server(exc: api_client.ApiError) -> bool:
        return exc.status in (0, 404, 502, 503)

    def refresh_departments(self, profile: dict | None = None,
                            timeout: int = 3) -> list:
        """从 /api/public/departments 刷新部门列表并写入本地缓存；失败返回 []。

        资料对话框在后台线程调用（最多等 timeout 秒），失败静默回退到缓存/内置默认。
        """
        profile = dict(profile or profile_store.load())
        names = []
        for server in self._server_candidates(profile):
            try:
                names = api_client.public_departments(server, timeout=timeout)
            except api_client.ApiError as exc:
                config.log("部门列表获取失败（%s）：%s" % (server, exc))
                continue
            if names:
                break
        if not names:
            return []
        latest = profile_store.load()
        latest["部门列表"] = list(names)
        latest["部门列表更新时间"] = _time_text()
        profile_store.save(latest)
        self.profile = latest
        config.log("部门列表已刷新：%d 个" % len(names))
        return list(names)

    def _probe_binding(self, server: str, profile: dict, payload: dict) -> bool:
        """采集前先心跳确认绑定状态，返回是否发现「设备已回收」。

        服务端 register 对已回收设备是允许重新绑定的，若直接 register+push 会
        把管理员刚做的「设备回收」覆盖掉；所以采集前先用已有令牌心跳一次，
        收到 409 就按回收处理（清空人员信息、要求重新登录）。
        """
        token = str(profile.get("机器令牌") or "")
        fingerprint = str(payload.get("机器指纹") or profile.get("机器指纹") or "")
        if not token or not fingerprint:
            return False
        try:
            response = api_client.heartbeat(server, {
                "机器指纹": fingerprint,
                "计算机名": payload.get("计算机名") or profile.get("计算机名", ""),
                "网络": payload.get("网络") or {},
                "托盘版本": VERSION,
                "数据状态": "待采集",
            }, token)
        except api_client.ApiError as exc:
            if exc.status == 409:
                self._begin_recycled_wait()
                return True
            # 403 交给 register 恢复令牌；网络错误继续正常采集流程
            return False
        binding = str((response or {}).get("绑定状态") or "")
        if binding and binding != profile.get("绑定状态"):
            profile["绑定状态"] = binding
            profile_store.save(profile)
            self.profile = profile
        return False

    def _probe_binding_before_collect(self) -> bool:
        """采集前探测（只在有机器令牌时执行），返回是否已按回收处理。

        注意：如果本地已经处于「设备回收，待重新登录」状态（绑定状态 ∈
        设备回收/离职设备回收/设备正常归还，或上次状态就是待重新登录），
        说明这次采集本身就是员工重新登录后的重绑流程 —— 此时必须跳过探测、
        直接走 register 重新绑定；否则心跳一直 409，register 永远不会被调用，
        员工将永远绑不回来（QA 报告的阻塞 bug）。
        """
        profile = profile_store.load()
        rec = profile.get("上次记录") or {}
        token = str(profile.get("机器令牌") or "")
        fingerprint = str(profile.get("机器指纹") or rec.get("机器指纹") or "")
        servers = self._server_candidates(profile)
        if not token or not fingerprint or not servers:
            return False
        if _is_recycled(profile):
            config.log("本地处于设备回收待重登态，跳过采集前心跳探测，直接 register 重绑")
            return False
        return self._probe_binding(servers[0], profile, {
            "机器指纹": fingerprint,
            "计算机名": profile.get("计算机名") or rec.get("计算机名", ""),
            "网络": rec.get("网络") or {},
        })

    def _publish(self, profile: dict, payload: dict) -> dict:
        last_error = None
        for server in self._server_candidates(profile):
            try:
                # register 之前先记下是否处于回收重登态：重绑成功后要清掉归还/回收标记
                was_recycled = _is_recycled(profile)
                reg = api_client.register(
                    server,
                    register_payload(profile, payload),
                    profile.get("机器令牌", ""),
                    profile.get("注册令牌", ""),
                )
                token = reg.get("agent_token", "")
                if token:
                    profile["机器令牌"] = token
                profile["绑定状态"] = str(reg.get("绑定状态") or "已绑定")
                if was_recycled or str(profile.get("归还状态") or "") == "已验收":
                    # 重新登录绑定成功：归还/回收标记归零、恢复自动采集
                    profile["归还申请时间"] = ""
                    profile["归还类型"] = ""
                    profile["归还状态"] = ""
                    profile["暂停采集"] = False
                    profile["上次状态"] = "已重新绑定"
                    config.log("设备重新登录绑定成功：%s" % (
                        profile.get("机器指纹") or profile.get("计算机名", "")))
                profile_store.save(profile)
                self.profile = profile
                response = api_client.push(server, payload, token)
                profile["当前服务器地址"] = server
                # push 成功说明设备处于正常绑定状态
                profile["绑定状态"] = str(response.get("绑定状态") or "已绑定")
                profile_store.save(profile)
                self.profile = profile
                return response
            except api_client.ApiError as exc:
                if exc.status == 410:
                    self._handle_remote_delete()
                    raise
                if exc.status == 409:
                    # 3.6：设备已回收 → 先进等待窗（10 秒）再重登
                    self._begin_recycled_wait()
                    raise
                last_error = exc
                if not self._retry_other_server(exc):
                    break
        raise last_error or api_client.ApiError("没有可用的上报服务器")

    def _recover_token(self, profile: dict, server: str) -> str:
        reg = api_client.register(
            server,
            register_payload(profile),
            profile.get("机器令牌", ""),
            profile.get("注册令牌", ""),
        )
        token = str(reg.get("agent_token") or "")
        if not token:
            raise api_client.ApiError("服务器未返回新的机器令牌", status=403)
        profile["机器令牌"] = token
        profile["当前服务器地址"] = server
        profile_store.save(profile)
        self.profile = profile
        return token

    def _mark_success(self):
        profile = profile_store.load()
        profile["最后成功日期"] = _today()
        profile["最后上传时间"] = _time_text()
        profile["上次状态"] = "今日已采集"
        profile_store.save(profile)
        self.profile = profile
        self._remove_today_snapshots()

    def heartbeat(self) -> tuple[bool, str]:
        profile = profile_store.load()
        if not profile.get("服务器地址") or not profile.get("机器令牌"):
            return False, "尚未注册"
        rec = profile.get("上次记录") or {}
        payload = {
            "机器指纹": profile.get("机器指纹") or rec.get("机器指纹", ""),
            "计算机名": profile.get("计算机名") or rec.get("计算机名", ""),
            "网络": rec.get("网络") or {},
            "托盘版本": VERSION,
            "数据状态": "已采集" if profile.get("最后成功日期") == _today() else "待采集",
        }
        last_error = None
        for server in self._server_candidates(profile):
            try:
                response = api_client.heartbeat(server, payload, profile.get("机器令牌", ""))
                profile["最后心跳时间"] = _time_text()
                profile["当前服务器地址"] = server
                binding = str((response or {}).get("绑定状态") or "")
                if binding:
                    profile["绑定状态"] = binding
                profile_store.save(profile)
                self.profile = profile
                return True, "心跳成功"
            except api_client.ApiError as exc:
                if exc.status == 410:
                    self._handle_remote_delete()
                    return False, "管理员已删除该机器"
                if exc.status == 409:
                    if _is_recycled(profile) and profile.get("姓名"):
                        # 员工已重新填写资料、但还没完成 register 重绑：先安排一次采集
                        # 去重绑，不要用心跳 409 再把刚填的资料清掉（避免死循环）
                        self.force_collect.set()
                        return False, "设备回收待重新绑定"
                    # 3.6：设备已回收 → 先进入等待窗（10 秒后自动重登）
                    self._begin_recycled_wait()
                    return False, RECYCLED_DETAIL
                if exc.status == 403:
                    try:
                        token = self._recover_token(profile, server)
                        api_client.heartbeat(server, payload, token)
                        profile["最后心跳时间"] = _time_text()
                        profile["当前服务器地址"] = server
                        profile_store.save(profile)
                        self.profile = profile
                        return True, "心跳成功（已恢复机器令牌）"
                    except api_client.ApiError as retry_exc:
                        if retry_exc.status == 409:
                            if _is_recycled(profile) and profile.get("姓名"):
                                self.force_collect.set()
                                return False, "设备回收待重新绑定"
                            self._begin_recycled_wait()
                            return False, RECYCLED_DETAIL
                        exc = retry_exc
                last_error = exc
                if not self._retry_other_server(exc):
                    break
        config.log("心跳失败：%s" % last_error)
        return False, str(last_error or "没有可用的心跳服务器")

    def _queue(self, payload: dict, kind: str = "snapshot"):
        stamp = _now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(config.outbox_dir(), "%s_%s.json" % (kind, stamp))
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as output:
            json.dump({"kind": kind, "payload": payload}, output,
                      ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        config.log("已进入补传队列：%s" % path)
        return path

    def flush_outbox(self) -> tuple[int, int]:
        profile = profile_store.load()
        if not profile.get("服务器地址") or self._needs_config():
            return 0, len(glob.glob(os.path.join(config.outbox_dir(), "*.json")))
        success = failed = 0
        while True:
            paths = sorted(glob.glob(os.path.join(config.outbox_dir(), "*.json")))
            if not paths:
                break
            path = paths[0]
            try:
                with open(path, "r", encoding="utf-8") as source:
                    entry = json.load(source)
                payload = entry.get("payload") or {}
                self._publish(profile, payload)
                os.remove(path)
                success += 1
                self._mark_success()
            except (OSError, ValueError, api_client.ApiError) as exc:
                failed += 1
                config.log("补传失败 %s：%s" % (path, exc))
                if isinstance(exc, api_client.ApiError):
                    if exc.status == 410:
                        self._handle_remote_delete()
                    elif exc.status == 409:
                        # 3.6：设备已回收：停止补传，先进入等待窗（10 秒后重登）
                        self._begin_recycled_wait()
                break
        if success:
            self._set_status("补传完成", "已补传 %d 条" % success)
            self._refresh_icon()
            self.notify("断网数据已补传", "成功补传 %d 条采集记录" % success)
        return success, failed

    def _remove_today_snapshots(self):
        prefix = _today().replace("-", "")
        # 队列文件名保留毫秒，且仅成功当天快照可安全清理；其他日期由服务端幂等覆盖。
        for path in glob.glob(os.path.join(config.outbox_dir(), "snapshot_*.json")):
            try:
                with open(path, "r", encoding="utf-8") as source:
                    entry = json.load(source)
                collected = str((entry.get("payload") or {}).get("采集时间", ""))
                if collected.startswith(_today()):
                    os.remove(path)
            except (OSError, ValueError):
                pass

    def _handle_remote_delete(self):
        if self.remote_removal_started:
            return
        self.remote_removal_started = True
        config.log("服务端已删除该机器，开始卸载员工端托盘")
        self._set_status("已由管理员删除", "正在卸载托盘")
        self.notify("HCC 员工端已移除", "管理员已从资产系统删除该设备。")
        try:
            if not getattr(sys, "frozen", False):
                self._request_process_exit("remote-delete")
                return

            install_dir = os.path.dirname(os.path.abspath(sys.executable))
            profile_dir = config.app_dir()
            script = """
Start-Sleep -Seconds 2
Get-Process -Name 'HostCollector' -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run' -Name 'HCCCollector' -ErrorAction SilentlyContinue
$desktop = [Environment]::GetFolderPath('Desktop')
$programs = [Environment]::GetFolderPath('Programs')
Remove-Item -LiteralPath (Join-Path $desktop 'HCC Host Collector.lnk') -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath (Join-Path $programs 'HCC Host Collector.lnk') -Force -ErrorAction SilentlyContinue
Remove-Item -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\HCCCollector' -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath '__INSTALL_DIR__' -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath '__PROFILE_DIR__' -Recurse -Force -ErrorAction SilentlyContinue
""".replace("__INSTALL_DIR__", install_dir.replace("'", "''")) \
   .replace("__PROFILE_DIR__", profile_dir.replace("'", "''"))
            encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
            powershell = shutil.which("powershell.exe") or "powershell.exe"
            subprocess.Popen(
                [powershell, "-NoProfile", "-WindowStyle", "Hidden",
                 "-EncodedCommand", encoded],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as exc:  # noqa: BLE001
            config.log("远程卸载启动失败：%r" % exc)
        self._request_process_exit("remote-delete")

    # ------------------------------------------------------------- 设备回收（409）
    def _clear_outbox_snapshots(self) -> int:
        """清空补传队列里的旧快照：设备回收后旧员工数据不再补传。"""
        removed = 0
        for path in glob.glob(os.path.join(config.outbox_dir(), "snapshot_*.json")):
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
        if removed:
            config.log("设备已回收，清理旧快照队列 %d 条" % removed)
        return removed

    @staticmethod
    def _clear_recycled_profile(profile: dict) -> dict:
        """3.6.1：回收清理（人员 + 旧采集信息），保留机器指纹/令牌/服务器/绑定状态。"""
        binding = str(profile.get("绑定状态") or "")
        for key in ("姓名", "部门", "职务", "入职时间", "设备序列号"):
            profile[key] = ""
        profile["上次记录"] = {}
        profile["上次采集时间"] = ""
        profile["最后上传时间"] = ""
        profile["最后成功日期"] = ""
        profile["上次异常"] = ""
        profile["暂停采集"] = True
        # 保留服务端给出的回收类绑定状态；缺失时按「设备回收」处理
        profile["绑定状态"] = (binding if binding in RECYCLE_BINDING_STATES
                               else "设备回收")
        profile["归还申请时间"] = ""
        profile["归还类型"] = ""
        profile["归还状态"] = ""
        profile["上次状态"] = RECYCLED_STATUS
        profile["等待验收状态"] = "否"
        profile["等待开始时间"] = ""
        profile["等待原因"] = ""
        return profile

    def _handle_recycled(self, force: bool = False) -> None:
        """服务端 409（设备已回收）：清空人员与旧采集信息、暂停采集、要求重新登录。

        3.6.1：force=True 时同样清理旧信息（上次记录/采集/上传/成功日期/异常/序列号），
        避免状态窗展示上一任员工数据；force=True 只负责清理，资料框由调用方打开。
        """
        profile = profile_store.load()
        if getattr(self, "_bind_in_progress", False):
            # 3.7.1 T5：采集/register 进行中禁止清空人员资料（否则 register 会发空姓名）
            self._relogin_deferred = True
            config.log("绑定事务进行中，暂缓回收清理（等待 register 完成）")
            return
        if not force and _is_recycled(profile) and profile.get("姓名"):
            # 员工已经重新填写资料、正在等待 register 重绑：这时再清空会造成
            # 「填了资料又被清掉」的死循环，只恢复可采集状态等待重绑即可。
            config.log("设备回收待重绑，保留已重新填写的人员资料")
            profile["暂停采集"] = False
            profile_store.save(profile)
            self.profile = profile
            return
        # 3.6.1：清空旧人员 + 旧采集信息，确保回收后任何界面都不展示旧数据
        config.log("服务端标记设备已回收，清空本人资料与旧采集信息并暂停采集")
        self._clear_recycled_profile(profile)
        profile_store.save(profile)
        self.profile = profile
        self._bump_bind_epoch("设备回收清理")
        self._clear_outbox_snapshots()
        self._refresh_icon()
        if force:
            # 由 _perform_relogin 统一负责打开强制重新登录资料框
            notify = getattr(self, "notify", None)
            if callable(notify):
                notify("设备已回收", "请重新填写人员信息完成重新登录。")
            return
        if self.recycled_this_run:
            return
        self.recycled_this_run = True
        self.notify("设备已被管理员回收", "请重新填写人员信息后继续采集。")
        # 弹资料框要求重新登录；后台线程避免阻塞采集循环
        threading.Thread(target=self.edit_profile, kwargs={"first_time": True},
                         daemon=True).start()

    # ------------------------------------------------------------- 待管理员验收 / 重新登录（3.6）
    @staticmethod
    def _waiting_reason(profile: dict) -> str:
        return str((profile or {}).get("等待原因") or "")

    def _waiting_active(self) -> bool:
        profile = getattr(self, "profile", None) or {}
        return str(profile.get("等待验收状态") or "") == "是"

    def _relogin_required(self) -> bool:
        """3.6.1：设备已回收且人员信息为空 → 必须先重新登录，禁止显示旧状态窗。"""
        profile = getattr(self, "profile", None) or {}
        binding = str(profile.get("绑定状态") or "")
        return (binding in RECYCLE_BINDING_STATES
                and not str(profile.get("姓名") or "").strip())

    @staticmethod
    def _has_agent_credentials(profile: dict) -> bool:
        if not profile:
            return False
        rec = profile.get("上次记录") or {}
        fingerprint = profile.get("机器指纹") or rec.get("机器指纹")
        return bool(profile.get("服务器地址") and profile.get("机器令牌")
                    and fingerprint)

    @staticmethod
    def _relogin_wait_due(profile: dict) -> bool:
        """当前等待是否属于「10 秒后重新登录」类型（设备回收/已验收）。"""
        reason = str((profile or {}).get("等待原因") or "")
        if reason == WAITING_PENDING_REASON:
            return False
        if reason in RECYCLE_BINDING_STATES or "回收" in reason:
            return True
        binding = str((profile or {}).get("绑定状态") or "")
        return binding in RECYCLE_BINDING_STATES

    def _begin_waiting(self, reason: str, start_countdown: bool = False) -> dict:
        """进入等待状态并打开「待管理员验收归还」窗口（幂等）。"""
        profile = profile_store.load()
        profile["等待验收状态"] = "是"
        profile["等待原因"] = str(reason or WAITING_PENDING_REASON)
        if start_countdown or not profile.get("等待开始时间"):
            profile["等待开始时间"] = _time_text()
        profile["暂停采集"] = True
        profile_store.save(profile)
        self.profile = profile
        self._bump_bind_epoch("进入等待验收/回收")
        self._refresh_icon()
        self._open_waiting_window()
        return profile

    def _begin_recycled_wait(self) -> dict:
        """409（设备已回收）：先进入等待窗口，10 秒倒计时后再清空并重新登录。"""
        if not hasattr(self, "gui_lock"):
            # 无 UI 的精简实例（单元测试/命令行）：兼容旧的立即回收语义
            self._handle_recycled()
            return profile_store.load()
        profile = profile_store.load()
        if not str(profile.get("绑定状态") or ""):
            profile["绑定状态"] = "设备回收"
            profile_store.save(profile)
        if (self._waiting_active()
                and self._waiting_reason(profile) in RECYCLE_BINDING_STATES):
            # 已在回收倒计时中：不重置倒计时、不重复弹窗
            return profile
        return self._begin_waiting("设备回收", start_countdown=True)

    def _begin_pending_wait(self) -> dict:
        """手动提交归还成功 / 轮询到待验收：进入等待管理员验收状态。"""
        return self._begin_waiting(WAITING_PENDING_REASON, start_countdown=False)

    def _clear_waiting_profile(self, restore_collect: bool = True) -> dict:
        profile = profile_store.load()
        profile["等待验收状态"] = "否"
        profile["等待开始时间"] = ""
        profile["等待原因"] = ""
        if restore_collect:
            profile["暂停采集"] = False
        profile_store.save(profile)
        self.profile = profile
        return profile

    # ------------------------------------------------------------- 绑定事务（3.7.1 T5）
    def _bump_bind_epoch(self, reason: str = "") -> int:
        """资料保存/重登/回收事件递增绑定纪元，旧倒计时据此作废。"""
        self._bind_epoch = int(getattr(self, "_bind_epoch", 0)) + 1
        config.log("绑定纪元 -> %d（%s）" % (self._bind_epoch, reason or "事件"))
        return self._bind_epoch

    def _snapshot_current_profile(self, profile: dict) -> dict:
        """保存资料时冻结人员字段，register 只使用该快照，避免并发被清空。"""
        snapshot = {key: str(profile.get(key) or "").strip()
                    for key in ("姓名", "部门", "职务", "入职时间", "设备序列号")}
        self._saved_profile_snapshot = snapshot
        return snapshot

    def _profile_with_snapshot(self, profile: dict) -> dict:
        snapshot = getattr(self, "_saved_profile_snapshot", None)
        if not isinstance(snapshot, dict):
            return profile
        merged = dict(profile)
        for key, value in snapshot.items():
            if value:
                merged[key] = value
        return merged

    def _begin_bind_transaction(self, reason: str = "collect") -> None:
        self._bind_in_progress = True
        config.log("绑定事务开始（%s），期间禁止清空人员资料" % reason)

    def _end_bind_transaction(self) -> None:
        self._bind_in_progress = False
        if getattr(self, "_relogin_deferred", False):
            self._relogin_deferred = False
            config.log("绑定事务结束，补执行推迟的重新登录")
            self._schedule_relogin_background()

    def _recheck_before_relogin(self) -> str:
        """3.7：进入最终清空前二次确认服务端状态（最多 2 次，间隔 2 秒）。

        返回 relogin（仍回收/已验收）/ clear（已恢复已绑定，取消重登）/
        pending（仍待验收，恢复等待窗口）/ local（网络失败按本地继续）。
        """
        for attempt in (1, 2):
            profile = profile_store.load()
            if not self._has_agent_credentials(profile):
                return "local"
            state, status, detail = self._fetch_startup_state(profile, timeout=5)
            if isinstance(state, dict):
                binding = str(state.get("绑定状态") or "").strip()
                return_state = str(state.get("归还状态") or "").strip()
                pending = (bool(state.get("待验收")) or return_state == RETURN_PENDING
                           or bool(state.get("需要等待验收")))
                need_relogin = (bool(state.get("需要重新登录"))
                                or binding in RECYCLE_BINDING_STATES)
                if need_relogin:
                    config.log("重登前二次确认：服务端仍为回收态（%s）" % binding)
                    return "relogin"
                if pending:
                    config.log("重登前二次确认：服务端仍为待验收，恢复等待窗口")
                    return "pending"
                if binding == "已绑定":
                    config.log("重登前二次确认：服务端已恢复已绑定，取消本次重新登录")
                    return "clear"
                config.log("重登前二次确认：绑定状态=%r，按本地继续" % binding)
                return "local"
            if status in (404, 410):
                config.log("重登前二次确认：设备未登记/已删除（HTTP %s），按本地继续"
                           % status)
                return "local"
            config.log("重登前二次确认失败（%s）%s"
                       % (detail, "，2 秒后重试" if attempt == 1 else "，按本地继续"))
            if attempt == 1:
                time.sleep(2.0)
        return "local"

    def _cancel_relogin_restore(self) -> None:
        """3.7：服务端已恢复已绑定，取消本次重登并恢复正常状态。"""
        self._close_waiting_window()
        profile = profile_store.load()
        profile["等待验收状态"] = "否"
        profile["等待开始时间"] = ""
        profile["等待原因"] = ""
        profile["暂停采集"] = False
        profile["归还状态"] = ""
        if str(profile.get("绑定状态") or "") in RECYCLE_BINDING_STATES:
            profile["绑定状态"] = "已绑定"
        if profile.get("最后成功日期") == _today():
            profile["上次状态"] = "今日已采集"
        profile_store.save(profile)
        self.profile = profile
        self._refresh_icon()
        self.notify("已恢复正常", "服务端确认设备已重新绑定，无需重新登录。")
        config.log("已取消本次重新登录，恢复已绑定状态")

    def _cancel_relogin_to_pending(self) -> None:
        """3.7：服务端仍为待验收，取消重登并恢复「待管理员验收归还」窗口。"""
        self._close_waiting_window()
        self._begin_pending_wait()

    def _schedule_relogin_background(self) -> None:
        """3.7：在后台线程执行重登（绝不在等待窗口 Tk 线程同步执行）。"""
        if getattr(self, "_relogin_dispatch_pending", False):
            return
        self._relogin_dispatch_pending = True

        def run():
            try:
                self._perform_relogin()
            finally:
                self._relogin_dispatch_pending = False

        threading.Thread(target=run, daemon=True).start()

    def _perform_relogin(self) -> None:
        """倒计时结束：二次确认服务端状态后清旧信息并强制打开重登资料框。

        3.7：禁止在等待窗口 Tk 线程内同步执行（会 destroy 自身 root + 抢不可重入
        gui_lock 导致 tcl86t APPCRASH）；必须由后台线程调用。
        """
        waiting_state = getattr(self, "_waiting_window_state", None) or {}
        if waiting_state.get("thread") is threading.current_thread():
            config.log("检测到在等待窗口 Tk 线程内调用重登，改为后台线程调度")
            self._schedule_relogin_background()
            return
        if getattr(self, "_relogin_scheduled", False):
            return
        self._relogin_scheduled = True
        epoch_at_start = int(getattr(self, "_bind_epoch", 0))
        try:
            config.log("等待验收/回收倒计时结束，进入重新登录流程")
            decision = self._recheck_before_relogin()
            if decision == "clear":
                self._cancel_relogin_restore()
                return
            if decision == "pending":
                self._cancel_relogin_to_pending()
                return
            if getattr(self, "_bind_in_progress", False):
                self._relogin_deferred = True
                config.log("绑定事务进行中，推迟重新登录清理，待绑定结束后重试")
                return
            if int(getattr(self, "_bind_epoch", 0)) != epoch_at_start:
                config.log("绑定纪元已变化（资料已保存），取消旧倒计时触发的重新登录")
                self._close_waiting_window()
                self._clear_waiting_profile(restore_collect=True)
                self._refresh_icon()
                return
            self._close_waiting_window()
            self._clear_waiting_profile(restore_collect=False)
            self.recycled_this_run = False   # 本轮重登需要资料框
            self._handle_recycled(force=True)
            # 3.6.1：必须弹出资料框；gui_lock 被占用时内部最多重试 3 次（间隔 1 秒）
            self._open_relogin_dialog()
        finally:
            self._relogin_scheduled = False

    def _scrub_old_info_for_relogin(self) -> None:
        """3.6.1：升级/异常残留的旧人员或旧采集信息，在打开重登框前清掉。"""
        profile = profile_store.load()
        stale = bool(
            profile.get("姓名") or profile.get("上次记录")
            or profile.get("设备序列号") or profile.get("上次采集时间")
            or profile.get("最后上传时间") or profile.get("最后成功日期")
            or profile.get("上次异常")
        )
        if not stale:
            return
        config.log("检测到回收态仍残留旧信息，重登前先清理")
        self._clear_recycled_profile(profile)
        profile_store.save(profile)
        self.profile = profile
        try:
            self._refresh_icon()
        except Exception:  # noqa: BLE001 - 清理阶段图标刷新失败不影响重登
            pass

    def _open_relogin_dialog(self) -> bool:
        """打开（或复用）强制重新登录资料框；返回是否新发起打开（防叠加）。

        3.7.1 T4：单 Tk Root 架构下不再需要 gui_lock/重试；由 UI 队列保证
        同一时刻只有一个交互窗口，关闭后 on_close 复位防叠加标志。
        """
        if getattr(self, "_relogin_dialog_open", False):
            return False
        # 3.7.1：等待窗尚未关闭时不要同时创建资料框；关闭等待窗后由
        # _on_waiting_closed 再调度重登，避免双窗口/重复倒计时。
        if (self._waiting_active()
                or getattr(self, "_active_kind", "") == "waiting"):
            config.log("等待窗口尚未关闭，延迟打开重新登录资料框")
            self._close_waiting_window()
            return False
        try:
            self._scrub_old_info_for_relogin()
        except Exception as exc:  # noqa: BLE001 - 清理失败不阻止弹出重登框
            config.log("清理回收旧信息失败：%r" % exc)
        self._relogin_dialog_open = True
        self._relogin_failed = False

        def on_close():
            self._relogin_dialog_open = False
            self._relogin_failed = False
            config.log("重新登录资料框已关闭")

        self.edit_profile(first_time=True, _on_close=on_close)
        return True

    def merge_agent_state(self, state: dict | None) -> str:
        """把服务端 /api/agent/state 合并到本地，返回动作标识（供界面/测试判断）。

        动作：wait_pending（待验收）/ wait_relogin（10 秒后重登）/ clear（恢复正常）/ none。
        """
        if not isinstance(state, dict):
            return "none"
        profile = profile_store.load()
        binding = str(state.get("绑定状态") or "").strip()
        return_state = str(state.get("归还状态") or "").strip()
        pending = bool(state.get("待验收")) or return_state == RETURN_PENDING
        need_relogin = (bool(state.get("需要重新登录"))
                        or binding in RECYCLE_BINDING_STATES)
        if binding:
            profile["绑定状态"] = binding
        if need_relogin:
            # 3.7.1：重登已调度/资料框已打开时，轮询不再重复创建等待窗，
            # 避免出现「等待窗 + 重登框」双窗口或重复倒计时。
            if (getattr(self, "_relogin_scheduled", False)
                    or getattr(self, "_relogin_dialog_open", False)):
                profile_store.save(profile)
                self.profile = profile
                return "none"
            if (not profile.get("姓名")
                    and not self._waiting_active()
                    and _is_recycled(profile)):
                # 已清空人员、正在等待员工重新登录：不重复倒计时/弹窗
                profile_store.save(profile)
                self.profile = profile
                return "none"
            was_pending = (self._waiting_active()
                           and self._waiting_reason(profile) == WAITING_PENDING_REASON)
            reason = (binding if binding in RECYCLE_BINDING_STATES
                      else (self._waiting_reason(profile) or "设备回收"))
            profile["等待验收状态"] = "是"
            profile["等待原因"] = reason
            if was_pending or not profile.get("等待开始时间"):
                profile["等待开始时间"] = _time_text()
            profile["暂停采集"] = True
            profile["上次状态"] = RECYCLED_STATUS
            profile_store.save(profile)
            self.profile = profile
            self._refresh_icon()
            self._open_waiting_window()
            return "wait_relogin"
        if pending:
            profile["等待验收状态"] = "是"
            profile["等待原因"] = WAITING_PENDING_REASON
            if not profile.get("等待开始时间"):
                profile["等待开始时间"] = _time_text()
            profile["归还状态"] = RETURN_PENDING
            profile["归还类型"] = str(
                state.get("归还类型") or profile.get("归还类型") or RETURN_KIND_NORMAL)
            profile["归还申请时间"] = str(
                state.get("归还申请时间") or profile.get("归还申请时间") or "")
            profile["暂停采集"] = True
            profile["上次状态"] = RETURN_SUBMITTED_STATUS
            profile_store.save(profile)
            self.profile = profile
            self._refresh_icon()
            self._open_waiting_window()
            return "wait_pending"
        # 服务端回到「已绑定」：清理等待状态（如待验收申请被取消/恢复）
        if self._waiting_active() or _return_pending(profile):
            profile["等待验收状态"] = "否"
            profile["等待开始时间"] = ""
            profile["等待原因"] = ""
            profile["归还状态"] = return_state
            profile["暂停采集"] = False
            if profile.get("最后成功日期") == _today():
                profile["上次状态"] = "今日已采集"
            profile_store.save(profile)
            self.profile = profile
            self._close_waiting_window()
            self._refresh_icon()
            return "clear"
        profile_store.save(profile)
        self.profile = profile
        return "none"

    def refresh_agent_state(self, timeout: int = 6) -> dict | None:
        """轮询 /api/agent/state 并合并到本地（仅已配置且有令牌；失败静默）。"""
        profile = profile_store.load()
        if not self._has_agent_credentials(profile):
            return None
        rec = profile.get("上次记录") or {}
        fingerprint = str(profile.get("机器指纹") or rec.get("机器指纹") or "")
        token = str(profile.get("机器令牌") or "")
        state = None
        for server in self._server_candidates(profile):
            try:
                state = api_client.agent_state(server, fingerprint, token,
                                               timeout=timeout)
                break
            except api_client.ApiError as exc:
                if exc.status == 410:
                    self._handle_remote_delete()
                    break
                if exc.status in (401, 403, 404):
                    config.log("状态查询结束（%s）：%s" % (server, exc))
                    break
                config.log("状态查询失败（%s）：%s" % (server, exc))
                continue
        if not isinstance(state, dict):
            return None
        self.merge_agent_state(state)
        return state

    def _open_waiting_window(self) -> None:
        """打开「待管理员验收归还」窗口（单 root Toplevel；已打开则置前）。"""
        state = getattr(self, "_waiting_window_state", None) or {}
        if state:
            state["bring_front"] = True
            return
        self._waiting_window_state = {}
        opened = self._present_window("waiting", self._build_waiting_window,
                                      on_close=self._on_waiting_closed,
                                      replace=True)
        if not opened:
            self._waiting_window_state = {}

    def _close_waiting_window(self) -> None:
        state = getattr(self, "_waiting_window_state", None) or {}
        top = state.get("root")
        state["closed"] = True
        if top is None:
            self._waiting_window_state = {}
            return

        def destroy():
            try:
                top.destroy()
            except tk.TclError:
                pass

        self._ui_post(destroy)

    def _on_waiting_closed(self) -> None:
        state = getattr(self, "_waiting_window_state", None) or {}
        self._waiting_window_state = {}
        if state.get("relogin_due") and not state.get("relogin_dispatched"):
            state["relogin_dispatched"] = True
            config.log("等待窗口已关闭，后台线程开始重新登录流程")
            self._schedule_relogin_background()

    def _waiting_dialog_thread(self, root=None, state=None, close=None) -> None:
        """兼容入口：直接构建等待窗；无 UI root（单元测试）时安全降级。"""
        root = root if root is not None else getattr(self, "root", None)
        if root is None:
            self._waiting_window_state = {}
            return
        self._build_waiting_window(root, state if state is not None else {},
                                   close or (lambda: root.destroy()))

    def _build_waiting_window(self, root, state, close) -> None:
        profile = profile_store.load()
        colors = ui_kit.COLORS
        ui_kit.apply_window(root, 560, 420, title="待管理员验收归还")
        state.update({"root": root, "closed": False,
                      "thread": threading.current_thread(),
                      "epoch": int(getattr(self, "_bind_epoch", 0))})
        self._waiting_window_state = state

        head = ui_kit.brand_header(root, "待管理员验收归还",
                                   "请等待管理员在资产系统中处理",
                                   badge="归还流程", version=VERSION)
        head.pack(fill="x", padx=26, pady=(16, 8))

        status_card = ui_kit.Card(root, pad=12)
        status_card.pack(fill="x", padx=24, pady=(0, 8))
        status_row = tk.Frame(status_card.body, bg=colors["card"])
        status_row.pack(fill="x")
        ui_kit.status_dot(status_row, "warn", size=10).pack(
            side="left", padx=(2, 10), pady=2)
        status_label = tk.Label(status_row, text="等待管理员验收",
                                bg=colors["card"], fg=colors["text"],
                                font=ui_kit.font(14, "bold"), anchor="w")
        status_label.pack(side="left")
        note_label = tk.Label(status_card.body, text="", bg=colors["card"],
                              fg=colors["sub"], font=ui_kit.font(9),
                              anchor="w", justify="left", wraplength=470)
        note_label.pack(fill="x", pady=(6, 0))
        countdown_box = tk.Frame(status_card.body, bg=colors["card"])
        countdown_bar = ui_kit.ProgressBar(countdown_box)
        countdown_bar.pack(fill="x", pady=(8, 2))
        countdown_label = tk.Label(countdown_box, text="", bg=colors["card"],
                                   fg=colors["warn"], font=ui_kit.font(8),
                                   anchor="w")
        countdown_label.pack(fill="x")

        device_card = ui_kit.Card(root, "设备与归还信息", pad=12)
        device_card.pack(fill="x", padx=24, pady=(0, 8))
        rec = profile.get("上次记录") or {}
        self._status_rows(device_card, (
            ("计算机名", profile.get("计算机名") or rec.get("计算机名") or "—"),
            ("使用人", self._person_line(profile)),
            ("部门", profile.get("部门") or "—"),
            ("机器指纹", profile.get("机器指纹") or rec.get("机器指纹") or "—"),
            ("归还类型", profile.get("归还类型") or RETURN_KIND_NORMAL),
            ("提交时间", profile.get("归还申请时间") or "—"),
        ), columns=2)

        buttons = tk.Frame(root, bg=colors["bg"])
        buttons.pack(fill="x", padx=24, pady=(4, 12), side="bottom")

        def close_window():
            close()

        ui_kit.Button(buttons, "关闭", close_window, kind="secondary").pack(
            side="right")

        def refresh():
            if state.get("closed"):
                return
            try:
                if state.pop("bring_front", False):
                    try:
                        root.deiconify()
                        root.lift()
                    except tk.TclError:
                        pass
                if int(state.get("epoch", self._bind_epoch)) != int(
                        getattr(self, "_bind_epoch", 0)):
                    config.log("等待窗 epoch 变化（资料已保存/绑定事务），取消旧倒计时")
                    close_window()
                    return
                p = profile_store.load()
                self.profile = p
                if str(p.get("等待验收状态") or "") != "是":
                    close_window()
                    return
                reason = self._waiting_reason(p)
                kind = p.get("归还类型") or RETURN_KIND_NORMAL
                relogin = self._relogin_wait_due(p)
                if relogin:
                    status_label.config(text="需要重新登录")
                    if reason in ("离职设备回收", "设备正常归还"):
                        note_label.config(
                            text="管理员已确认验收（%s），系统将自动进入重新登录界面。"
                                 % kind)
                    else:
                        note_label.config(
                            text="设备已由管理员回收，系统将自动进入重新登录界面。")
                    if not countdown_box.winfo_ismapped():
                        countdown_box.pack(fill="x")
                    start = _parse_time_text(p.get("等待开始时间"))
                    if start is None:
                        p["等待开始时间"] = _time_text()
                        profile_store.save(p)
                        self.profile = p
                        start = _now()
                    elapsed = ((_now() - start).total_seconds()
                               if start else 0.0)
                    total = float(WAITING_RELOGIN_SECONDS or 10)
                    remaining = max(0.0, total - elapsed)
                    bar_value = min(1.0, elapsed / total) if total else 1.0
                    countdown_bar.set(bar_value,
                                      "%d 秒后进入重新登录" % int(remaining + 0.999))
                    countdown_label.config(
                        text="如需保留设备请尽快联系管理员；倒计时结束后需要重新填写人员信息")
                    if remaining <= 0:
                        if getattr(self, "_bind_in_progress", False):
                            config.log("绑定事务进行中，倒计时暂缓，绑定结束后再重登")
                            root.after(500, refresh)
                            return
                        # 3.7.1 T4：只在 UI 线程关闭自身窗口，重登由 on_close 后台调度；
                        # 绝不在 Tk 回调里执行 destroy 别的窗口/抢锁。
                        if not state.get("relogin_due"):
                            state["relogin_due"] = True
                            config.log("回收倒计时结束，关闭等待窗口并请求后台重新登录")
                        root.after(0, close_window)
                        return
                else:
                    status_label.config(text="等待管理员验收")
                    note_label.config(
                        text="已提交%s申请，等待管理员验收；验收前自动采集暂停。"
                             % (kind if kind.startswith(("离职", "设备")) else "归还"))
                    if countdown_box.winfo_ismapped():
                        countdown_box.pack_forget()
                root.after(500, refresh)
            except tk.TclError:
                state["closed"] = True

        root.protocol("WM_DELETE_WINDOW", close_window)
        root.after(300, refresh)

    # ------------------------------------------------------------- UI
    def _set_status(self, title: str, detail: str = ""):
        self.profile = profile_store.load()
        self.profile["上次状态"] = title
        if detail:
            self.last_error = detail
        profile_store.save(self.profile)
        icon = getattr(self, "icon", None)
        if icon:
            try:
                icon.title = "%s · %s" % (TITLE, title)
                icon.notify(detail, title) if False else None
            except Exception:
                pass

    def _color(self) -> str:
        status = str(self.profile.get("上次状态", ""))
        if self._waiting_active():
            if self._relogin_wait_due(self.profile):
                return "#ff7187"
            return "#f6bb54"
        if _is_recycled(self.profile) or self._needs_config() or "失败" in status:
            return "#ff7187"
        if _return_pending(self.profile):
            return "#f6bb54"
        if self.profile.get("最后成功日期") == _today():
            return "#3ddc97"
        return "#f6bb54"

    def _refresh_icon(self):
        icon = getattr(self, "icon", None)
        if not icon:
            return
        try:
            self.profile = profile_store.load()
            icon.icon = make_icon(self._color())
            icon.title = "%s · %s" % (TITLE, self.profile.get("上次状态", "运行中"))
            icon.update_menu()
        except Exception as exc:  # noqa: BLE001
            config.log("刷新托盘图标失败：%s" % exc)

    def notify(self, title: str, message: str):
        icon = getattr(self, "icon", None)
        if not icon:
            return
        try:
            icon.notify(message[:180], title[:60])
        except Exception:
            pass

    def notify_status(self):
        p = self.profile
        if self._waiting_active():
            if self._relogin_wait_due(p):
                self.notify("等待验收 / 重新登录",
                            "设备已回收或已确认验收，稍后会自动进入重新登录。")
            else:
                self.notify("待管理员验收归还",
                            "归还申请等待管理员验收，验收前自动采集暂停。")
        elif _is_recycled(p):
            self.notify("设备已被回收", "请重新填写人员信息后继续采集。")
        elif _return_pending(p):
            self.notify("归还申请待验收", "管理员验收前自动采集保持暂停。")
        elif self._needs_config():
            self.notify("需要完成首次配置", "请在托盘菜单填写姓名、部门、入职时间。")
        elif p.get("最后成功日期") == _today():
            self.notify("HCC 已在运行", "今日信息已采集并上报。")
        else:
            self.notify("HCC 已在运行", "今日将在 %s 自动采集。" %
                        p.get("采集时间", "09:30"))

    # ------------------------------------------------------------- 自动更新（3.2）
    def _update_log_path(self) -> str:
        return os.path.join(config.app_dir(), "update.log")

    @staticmethod
    def _install_target() -> tuple[str, str]:
        """返回 (安装目录, 可执行文件名)；打包后为 exe 所在目录。"""
        exe = os.path.abspath(sys.executable)
        return os.path.dirname(exe), os.path.basename(exe) or "HostCollector.exe"

    def _auto_update_allowed(self) -> bool:
        """自动应用开关：profile 自动更新=True 且未设置 HCC_NO_AUTO_UPDATE=1。"""
        flag = os.environ.get("HCC_NO_AUTO_UPDATE", "").strip().lower()
        if flag in ("1", "true", "yes", "on"):
            return False
        profile = getattr(self, "profile", None) or profile_store.load()
        return bool(profile.get("自动更新", True))

    def _finish_after_update(self, watchdog: bool = False) -> bool:
        """更新子进程已启动：退出当前托盘，等子进程重启新版本（3.6 幂等）。

        返回 True 表示本次真正完成了收尾；重复调用（进度窗+调用方各一次）直接返回 False。
        watchdog=True 时启动看门狗：8 秒后进程仍未退出则写日志并 os._exit(0)，
        避免 icon.stop() 在 Tk/后台线程中调用不生效导致安装包无法覆盖。
        """
        if getattr(self, "_update_finished", False):
            return False
        self._update_finished = True
        version = str((getattr(self, "_update_manifest", None) or {}).get("version") or "")
        self._write_update_marker(version)
        self._request_process_exit("update")
        if watchdog:
            self._start_exit_watchdog()
        return True

    def _start_exit_watchdog(self, delay: float | None = None) -> None:
        """更新成功后的兜底退出：delay 秒仍未退出则强制结束当前进程。"""
        if getattr(self, "_update_watchdog_armed", False):
            return
        flag = os.environ.get("HCC_NO_UPDATE_WATCHDOG", "").strip().lower()
        if flag in ("1", "true", "yes", "on"):
            config.log("看门狗已按环境变量禁用（HCC_NO_UPDATE_WATCHDOG）")
            return
        self._update_watchdog_armed = True
        seconds = float(UPDATE_EXIT_WATCHDOG_SECONDS if delay is None else delay)

        def run():
            time.sleep(seconds)
            config.log("更新看门狗：%.0f 秒内托盘仍未退出，强制结束进程以完成覆盖并重启"
                       % seconds)
            try:
                os._exit(0)
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------- 更新进度窗（3.3）
    def _apply_update_core(self, manifest: dict, progress=None) -> None:
        """真正执行更新（下载→校验→启动子进程），供进度窗的后台线程调用。"""
        profile = profile_store.load()
        server = api_client.normalize_server(
            profile.get("当前服务器地址") or profile.get("服务器地址", "")
        )
        if not server:
            raise updater.UpdateError("尚未配置服务器地址")
        install_dir, exe_name = self._install_target()
        updater.apply_update(
            server, manifest, install_dir, exe_name,
            self._update_log_path(), parent_pid=os.getpid(), progress=progress,
        )

    def _open_update_window(self, state: dict, auto_start: bool = True) -> None:
        """更新进度窗：下载百分比/大小/阶段 + 失败重试；单 root Toplevel。"""
        def build(root, _ui_state, close):
            version = str(state.get("version") or "")
            colors = ui_kit.COLORS
            ui_kit.apply_window(root, 560, 340,
                                title=("发现新版本 V%s" % version) if version
                                else "HCC 托盘自动更新")
            running = {"on": False, "closed": False}
            self._update_window_open = True
            if True:
                head = ui_kit.brand_header(
                    root,
                    ("发现新版本 V%s" % version) if version else "发现新版本",
                    "托盘会自动下载并完成升级", badge="自动更新",
                    version=VERSION)
                head.pack(fill="x", padx=26, pady=(14, 8))

                info = ui_kit.Card(root, "版本信息", hint="下载完成后自动重启托盘", pad=14)
                info.pack(fill="x", padx=24, pady=(0, 6))
                row = tk.Frame(info.body, bg=colors["card"])
                row.pack(fill="x", pady=(0, 6))
                tk.Label(row, text="当前版本", bg=colors["card"], fg=colors["sub"],
                         font=ui_kit.font(9)).pack(side="left")
                ui_kit.Badge(row, "V%s" % VERSION, "muted").pack(
                    side="left", padx=(8, 12))
                tk.Label(row, text="→", bg=colors["card"], fg=colors["muted"],
                         font=ui_kit.font(10)).pack(side="left")
                ui_kit.Badge(row, "V%s" % version, "primary").pack(
                    side="left", padx=(12, 0))
                notes = str(state.get("notes") or "").strip()
                tk.Label(info.body, text="更新内容", bg=colors["card"],
                         fg=colors["muted"], font=ui_kit.font(8), anchor="w").pack(
                    fill="x", pady=(0, 1))
                tk.Label(info.body, text=notes or "修复问题并优化体验",
                         bg=colors["card"], fg=colors["sub"], font=ui_kit.font(9),
                         justify="left", anchor="w", wraplength=470).pack(
                    fill="x", pady=(0, 4))
                progress = ui_kit.ProgressBar(info.body)
                progress.pack(fill="x", pady=(2, 3))
                progress.set(0.0, "准备下载安装包…")
                stage = tk.Label(info.body, text="等待开始", bg=colors["card"],
                                 fg=colors["muted"], font=ui_kit.font(8),
                                 anchor="w")
                stage.pack(fill="x")
                tk.Label(info.body, text="更新会自动重启托盘，期间请勿手动关闭本窗口",
                         bg=colors["card"], fg=colors["muted"],
                         font=ui_kit.font(8), anchor="w").pack(fill="x", pady=(2, 0))

                banner = ui_kit.ErrorBanner(root)
                banner.pack(fill="x", padx=24, pady=(0, 4))
                banner.hide()

                buttons = tk.Frame(root, bg=colors["bg"])
                buttons.pack(fill="x", padx=24, pady=(4, 12), side="bottom")

                def close_window():
                    running["closed"] = True
                    self._update_window_open = False
                    close()

                def finish_after_success():
                    close_window()
                    # 3.6：更新子进程已启动 → 幂等收尾 + 8 秒退出看门狗
                    self._finish_after_update(watchdog=True)

                def cancel():
                    if running["on"]:
                        return          # 下载中不允许关闭，避免把安装包改坏
                    state["cancelled"] = True
                    state["done"].set()
                    close_window()

                def on_later():
                    cancel()

                def make_progress():
                    def callback(downloaded, total):
                        state["downloaded"] = int(downloaded or 0)
                        if total:
                            state["total"] = int(total)
                        total_bytes = int(state.get("total") or 0)
                        state["ratio"] = (float(downloaded) / total_bytes) if total_bytes else 0.0
                    return callback

                def start_update():
                    if running["on"] or state.get("ok"):
                        return
                    running["on"] = True
                    state["error"] = ""
                    banner.hide()
                    later.set_enabled(False)
                    later.set_text("下载中…")
                    action.set_enabled(False)
                    action.set_text("更新中…")
                    stage.configure(text="开始下载安装包…")

                    def worker():
                        try:
                            self._apply_update_core(state["manifest"],
                                                    progress=make_progress())
                        except updater.UpdateError as exc:
                            state["error"] = str(exc)
                            state["done"].set()
                        except Exception as exc:  # noqa: BLE001 - 失败要回显
                            state["error"] = "更新异常：%s" % exc
                            state["done"].set()
                        else:
                            state["ok"] = True
                            state["ratio"] = 1.0
                            state["stage"] = "更新完成，正在重启托盘…"
                            state["done"].set()

                    threading.Thread(target=worker, daemon=True).start()

                later = ui_kit.Button(buttons, "稍后", on_later, kind="ghost")
                later.pack(side="right", padx=(10, 0))
                action = ui_kit.Button(buttons, "立即更新", start_update, kind="primary")
                action.pack(side="right")

                def poll():
                    if running["closed"]:
                        return
                    try:
                        if state.get("ok"):
                            progress.set(1.0, "更新完成 · 100%")
                            stage.configure(text=state.get("stage") or "正在重启托盘…")
                            later.set_enabled(False)
                            action.set_enabled(False)
                            root.after(1000, finish_after_success)
                            return
                        error = str(state.get("error") or "")
                        if error:
                            banner.show("更新失败：%s" % error)
                            progress.set(float(state.get("ratio") or 0.0), "更新失败")
                            stage.configure(text="下载/安装失败，托盘继续使用旧版本")
                            running["on"] = False
                            later.set_enabled(True)
                            later.set_text("关闭")
                            action.set_enabled(True)
                            action.set_text("重试")
                            return
                        ratio = max(0.0, min(1.0, float(state.get("ratio") or 0.0)))
                        downloaded = int(state.get("downloaded") or 0)
                        total = int(state.get("total") or 0)
                        if ratio >= 1.0:
                            label = "下载完成 · 正在校验并安装…"
                        elif ratio > 0:
                            label = "下载中 %d%% · %.1f MB / %.1f MB" % (
                                int(ratio * 100), downloaded / 1048576.0,
                                total / 1048576.0 if total else 0.0)
                        else:
                            label = "准备下载安装包…"
                        progress.set(ratio, label)
                        stage.configure(text="请稍候，托盘会在更新完成后自动重启")
                        root.after(150, poll)
                    except tk.TclError:
                        running["closed"] = True
                        self._update_window_open = False

                def on_close_request():
                    if running["on"]:
                        return
                    state["cancelled"] = True
                    state["done"].set()
                    close_window()

                root.protocol("WM_DELETE_WINDOW", on_close_request)
                root.bind("<Escape>", lambda _e: on_close_request())
                if auto_start:
                    root.after(700, start_update)
                else:
                    stage.configure(text="点击「立即更新」开始下载")
                root.after(120, poll)
        presented = self._present_window("update", build)
        if not presented:
            self._update_window_open = False
            if not state.get("done").is_set():
                state["error"] = "请稍后重试：已有窗口正在打开"
                state["done"].set()
                self.notify("更新暂不可用", "另一个窗口正在打开，请稍后重试更新。")

    def _apply_update_with_window(self, manifest: dict,
                                  auto_start: bool = True) -> tuple[bool, str]:
        """打包模式下带进度窗的更新：等窗口里的下载/校验完成后再返回。"""
        state = {
            "manifest": manifest,
            "version": str(manifest.get("version") or "").strip(),
            "notes": str(manifest.get("notes") or ""),
            "total": 0,
            "downloaded": 0,
            "ratio": 0.0,
            "stage": "",
            "error": "",
            "ok": False,
            "cancelled": False,
            "done": threading.Event(),
        }
        try:
            total = int(manifest.get("size") or 0)
            state["total"] = total
        except (TypeError, ValueError):
            pass
        self._open_update_window(state, auto_start=auto_start)
        try:
            state["done"].wait(timeout=1800)
        except Exception:  # noqa: BLE001
            pass
        if state.get("ok"):
            time.sleep(1.0)         # 让进度窗展示“更新完成”再退出托盘
            return True, state["version"]
        if state.get("cancelled"):
            return False, "已取消更新"
        return False, str(state.get("error") or "更新失败")

    def apply_update_now(self, manifest: dict | None = None, *,
                         auto_start: bool = True,
                         progress_window: bool = True) -> tuple[bool, str]:
        """下载、校验并启动更新子进程；成功返回 True（调用方随后退出托盘）。

        打包模式（PyInstaller）下展示 3.3 更新进度窗；源码模式保持旧行为：
        同步调用 updater.apply_update（非打包会抛「仅打包版支持自动更新」）。
        """
        if self._waiting_active():
            self.notify("验收后再更新", "等待管理员验收期间不更新。")
            return False, "等待管理员验收中，暂不更新"
        if self._relogin_required():
            self.notify("需要完成重新登录", "重新登录完成前不更新。")
            return False, "需要重新登录，暂不更新"
        manifest = manifest or getattr(self, "_update_manifest", None) or {}
        version = str(manifest.get("version") or "").strip()
        if not version:
            message = "未获取到新版本信息"
            self._set_status("更新失败", message)
            self.notify("自动更新失败", message + "，托盘继续使用旧版本。")
            return False, message
        profile = profile_store.load()
        server = api_client.normalize_server(
            profile.get("当前服务器地址") or profile.get("服务器地址", "")
        )
        if not server:
            message = "尚未配置服务器地址"
            self._set_status("更新失败", message)
            return False, message
        if getattr(sys, "frozen", False) and progress_window:
            if getattr(self, "_update_window_open", False):
                return False, "更新窗口已打开"
            ok, message = self._apply_update_with_window(manifest, auto_start=auto_start)
            if ok:
                config.log("更新进度窗完成 -> V%s" % message)
                return True, message
            if message == "已取消更新":
                config.log("用户稍后更新 -> V%s" % version)
                return False, message
            config.log("自动更新失败：%s" % message)
            updater.append_log(self._update_log_path(), "ERROR",
                               "自动更新失败：%s" % message)
            self._set_status("更新失败", message)
            self.notify("自动更新失败", message + "，托盘继续使用旧版本。")
            return False, message
        install_dir, exe_name = self._install_target()
        try:
            updater.apply_update(
                server, manifest, install_dir, exe_name,
                self._update_log_path(), parent_pid=os.getpid(),
            )
        except updater.UpdateError as exc:
            message = str(exc)
            config.log("自动更新失败：%s" % message)
            updater.append_log(self._update_log_path(), "ERROR", "自动更新失败：%s" % message)
            self._set_status("更新失败", message)
            self.notify("自动更新失败", message + "，托盘继续使用旧版本。")
            return False, message
        except Exception as exc:  # noqa: BLE001 - 更新失败不能影响托盘运行
            message = "自动更新异常：%s" % exc
            config.log(message)
            updater.append_log(self._update_log_path(), "ERROR", message)
            self._set_status("更新失败", message)
            self.notify("自动更新失败", message + "，托盘继续使用旧版本。")
            return False, message
        config.log("已启动自动更新子进程 -> V%s，准备退出托盘" % version)
        self.notify("正在重启完成更新", "正在升级到 V%s，托盘会自动重启。" % version)
        return True, version

    def check_update(self, silent: bool = True) -> tuple[bool, str]:
        """检查更新入口（防重入）：启动时 worker 与 _on_ready 可能并发触发。"""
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
        if self._waiting_active():
            if not silent:
                self.notify("验收后再更新", "等待管理员验收期间不检查更新。")
            return False, "等待管理员验收中，暂不更新"
        if self._relogin_required():
            if not silent:
                self.notify("需要完成重新登录", "重新登录完成前不检查/应用更新。")
            return False, "需要重新登录，暂不更新"
        profile = profile_store.load()
        self.profile = profile
        servers = self._server_candidates(profile)
        if not servers:
            if not silent:
                self.notify("无法检查更新", "尚未配置服务器地址。")
            return False, "尚未配置服务器"
        manifest, last_error = None, None
        for server in servers:
            try:
                manifest = updater.fetch_manifest(server, "agent")
                profile["当前服务器地址"] = server
                break
            except updater.UpdateError as exc:
                last_error = exc
                config.log("版本检查失败（%s）：%s" % (server, exc))
        if manifest is None:
            if not silent:
                self.notify("检查更新失败", str(last_error or "无法连接服务器"))
            return False, str(last_error or "无法连接服务器")
        latest = str(manifest.get("version") or "").strip()
        if not latest:
            return False, "服务器未返回版本号"
        available = updater.is_newer(latest, VERSION)
        self._update_manifest = manifest if available else None
        profile["可用新版本"] = latest if available else ""
        profile["更新下载地址"] = str(manifest.get("download") or "")
        profile_store.save(profile)
        self.profile = profile
        self._refresh_icon()
        if not available:
            if not silent:
                self.notify("已是最新版本", "当前版本 V%s" % VERSION)
            return False, latest
        if silent:
            if not self._auto_update_allowed():
                # 自动更新关闭（或 HCC_NO_AUTO_UPDATE=1）：只提醒一次，等用户手动更新
                if profile.get("已提醒版本") != latest:
                    profile["已提醒版本"] = latest
                    profile_store.save(profile)
                    self.notify("发现新版本 V%s" % latest,
                                "当前 V%s，可在托盘菜单手动更新。" % VERSION)
                return True, latest
            self.notify("发现新版本 V%s，正在自动更新…" % latest,
                        "下载并校验安装包后托盘会自动重启。")
            ok, message = self.apply_update_now(manifest)
            if ok:
                self._finish_after_update()
            return True, latest
        # 手动检查：3.6 打包版在后台 fetch 后直接打开更新进度窗（无 messagebox 模态框）；
        # 源码模式保留旧的确认框（便于开发/测试）。
        if getattr(sys, "frozen", False):
            self.notify("发现新版本 V%s" % latest,
                        "请在更新窗口中确认「立即更新」或「稍后」。")
            threading.Thread(
                target=self.apply_update_now, args=(manifest,),
                kwargs={"auto_start": False}, daemon=True).start()
            return True, latest
        if not messagebox.askyesno(
            TITLE,
            "发现新版本 V%s（当前 V%s）。\n\n将自动下载并重启托盘完成更新，是否继续？"
            % (latest, VERSION),
        ):
            return True, latest
        ok, message = self.apply_update_now(manifest)
        if ok:
            self._finish_after_update()
        return True, latest

    def open_update(self, *_):
        """菜单「立即更新到 Vx」：在后台线程打开更新进度窗（点「立即更新」开始）。"""
        if self._waiting_active():
            self.notify("验收后再更新", "等待管理员验收期间不更新。")
            return
        manifest = getattr(self, "_update_manifest", None)
        if not manifest:
            threading.Thread(target=self._manual_update_task,
                             daemon=True).start()
            return
        latest = str(manifest.get("version") or "")
        if getattr(sys, "frozen", False):
            # 3.3：用更新进度窗代替系统确认框，用户可点「立即更新」或「稍后」
            threading.Thread(
                target=self.apply_update_now, args=(manifest,),
                kwargs={"auto_start": False}, daemon=True).start()
            return
        if not messagebox.askyesno(
            TITLE,
            "将自动下载并重启托盘完成更新到 V%s，是否继续？" % latest,
        ):
            return
        ok, message = self.apply_update_now(manifest)
        if ok:
            self._finish_after_update()

    def open_download_page(self, *_):
        """兜底：打开浏览器手动下载安装包（首次安装或自动更新不可用时）。"""
        profile = profile_store.load()
        server = api_client.normalize_server(
            profile.get("当前服务器地址") or profile.get("服务器地址", "")
        )
        download = profile.get("更新下载地址") or "/api/source/download?target=agent"
        if not server:
            messagebox.showinfo(TITLE, "请先配置服务器地址。")
            return
        try:
            os.startfile(server + download if download.startswith("/") else download)
        except OSError as exc:
            messagebox.showerror(TITLE, "无法打开更新下载：%s" % exc)

    def toggle_auto_update(self, *_):
        p = profile_store.load()
        p["自动更新"] = not bool(p.get("自动更新", True))
        profile_store.save(p)
        self.profile = p
        self.notify("自动更新已开启" if p["自动更新"] else "自动更新已关闭",
                    "可在托盘菜单随时切换。")
        self._refresh_icon()

    def _build_menu(self):
        waiting = self._waiting_active
        return pystray.Menu(
            pystray.MenuItem(lambda _: self._status_line(), lambda *_: self._status_entry(),
                             default=True),
            pystray.MenuItem(lambda _: "员工：" + self._person_line(self.profile),
                             self.edit_profile,
                             enabled=lambda _: not waiting()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("立即采集并上报", self.collect_now,
                             enabled=lambda _: not waiting()),
            pystray.MenuItem("打开资产看板", self.open_dashboard),
            pystray.MenuItem("查看上次采集数据", self.show_last,
                             enabled=lambda _: not self._relogin_required()),
            pystray.MenuItem("修改本人资料", self.edit_profile,
                             enabled=lambda _: not waiting()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda _: self._return_menu_text(RETURN_KIND_NORMAL),
                             lambda *_: self.request_return(RETURN_KIND_NORMAL),
                             enabled=lambda _: not self._return_disabled()),
            pystray.MenuItem(lambda _: self._return_menu_text(RETURN_KIND_RESIGN),
                             lambda *_: self.request_return(RETURN_KIND_RESIGN),
                             enabled=lambda _: not self._return_disabled()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda _: "暂停自动采集" if not self.profile.get("暂停采集")
                             else "恢复自动采集", self.toggle_pause),
            pystray.MenuItem(lambda _: "关闭开机自启" if self.profile.get("开机自启", True)
                             else "开启开机自启", self.toggle_autostart),
            pystray.MenuItem(lambda _: (
                "立即更新到 V%s" % self.profile.get("可用新版本")
                if self.profile.get("可用新版本") else "检查版本更新"
            ), lambda *_: self._update_menu_click(),
                enabled=lambda _: not waiting() and not self._relogin_required()),
            pystray.MenuItem(lambda _: (
                "自动更新：开" if self.profile.get("自动更新", True) else "自动更新：关"
            ), self.toggle_auto_update),
            pystray.MenuItem("打开下载页（首次安装）", self.open_download_page),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("打开日志目录", self.open_logs),
            pystray.MenuItem("退出托盘", self.quit),
        )

    def _status_entry(self):
        """托盘默认点击 / 「状态」入口：等待验收→等待窗口；回收待重登→资料框；否则状态窗。"""
        if getattr(self, "_startup_routing", False):
            self.notify("正在检查设备状态", "启动状态检查完成后会自动打开对应界面。")
            return
        if self._waiting_active():
            self._open_waiting_window()
            return
        if self._relogin_required():
            # 3.6.1：回收完成后直接强制重新登录，绝不显示旧状态窗/旧记录
            self._scrub_old_info_for_relogin()
            self._open_relogin_dialog()
            return
        self.show_status()

    def _update_menu_click(self):
        """3.6：菜单更新项回调只启动后台线程（绝不在 pystray 回调线程里做网络/模态框）。"""
        if getattr(self, "_startup_routing", False):
            self.notify("正在检查设备状态", "启动状态检查完成后再检查更新。")
            return
        if self._waiting_active():
            self.notify("验收后再更新", "等待管理员验收期间不检查/应用更新。")
            return
        if self._relogin_required():
            self.notify("需要完成重新登录", "重新登录完成前不检查/应用更新。")
            return
        threading.Thread(target=self._manual_update_task, daemon=True).start()

    def _manual_update_task(self):
        try:
            if getattr(self, "_update_manifest", None) and self.profile.get("可用新版本"):
                self.open_update()
            else:
                self.check_update(silent=False)
        except Exception as exc:  # noqa: BLE001 - 后台更新检查失败不影响托盘
            config.log("手动检查更新异常：%r" % exc)
            self.notify("检查更新失败", "请稍后重试（详见日志）。")

    @staticmethod
    def _person_line(profile: dict) -> str:
        parts = [profile.get("姓名"), profile.get("部门"), profile.get("职务")]
        return " / ".join(x for x in parts if x) or "未配置"

    def _return_pending(self) -> bool:
        return _return_pending(self.profile)

    def _return_disabled(self) -> bool:
        """归还按钮是否置灰：等待验收、已有待验收申请或设备已回收。"""
        p = self.profile
        return (self._waiting_active() or _return_pending(p) or _is_recycled(p))

    def _return_menu_text(self, kind: str) -> str:
        text = "设备归还…" if kind == RETURN_KIND_NORMAL else "离职设备归还…"
        if _return_pending(self.profile):
            return text + "（待验收）"
        if _is_recycled(self.profile):
            return text + "（设备已回收）"
        return text

    def _status_line(self):
        p = self.profile
        if self._waiting_active():
            if self._relogin_wait_due(p):
                return "● 设备已回收 · 准备重新登录"
            return "● 待管理员验收归还"
        if _is_recycled(p):
            return "● " + RECYCLED_STATUS
        if _return_pending(p):
            return "● 归还申请待验收"
        if self._needs_config():
            return "● 待配置"
        if p.get("暂停采集"):
            return "● 已暂停自动采集"
        if p.get("最后成功日期") == _today():
            return "● 今日已采集 " + str(p.get("最后上传时间", ""))[11:16]
        if p.get("上次状态") == "待补传":
            return "● 待补传"
        return "● %s · 待采集" % str(p.get("采集时间", "09:30"))

    def toggle_pause(self, *_):
        p = profile_store.load()
        p["暂停采集"] = not bool(p.get("暂停采集"))
        profile_store.save(p)
        self.profile = p
        self.notify("自动采集已暂停" if p["暂停采集"] else "自动采集已恢复",
                    "可在托盘菜单随时恢复。")
        self._refresh_icon()

    def toggle_autostart(self, *_):
        p = profile_store.load()
        enabled = not bool(p.get("开机自启", True))
        ok, note = set_autostart(enabled)
        if ok:
            p["开机自启"] = enabled
            profile_store.save(p)
            self.profile = p
        self.notify("开机自启", note)
        self._refresh_icon()

    # ------------------------------------------------------------- 设备归还（3.1）
    def request_return(self, kind: str = RETURN_KIND_NORMAL, *_):
        """托盘菜单 / 状态窗入口：检查待验收状态后弹二次确认窗。"""
        if getattr(self, "_startup_routing", False):
            self.notify("正在检查设备状态", "启动状态检查完成后再操作归还。")
            return
        if kind not in (RETURN_KIND_NORMAL, RETURN_KIND_RESIGN):
            kind = RETURN_KIND_NORMAL
        profile = profile_store.load()
        self.profile = profile
        if self._waiting_active():
            self.notify("等待管理员验收", "当前处于等待验收/重新登录状态，暂不能再次申请归还。")
            return
        if _return_pending(profile):
            self.notify("已有待验收的归还申请", "请等待管理员验收后再操作。")
            return
        if _is_recycled(profile):
            self.notify("设备已回收", "请先在“修改本人资料”中重新填写人员信息。")
            return
        if self._needs_config():
            self.edit_profile(first_time=True)
            return
        threading.Thread(target=self._prepare_return, args=(kind,),
                         daemon=True).start()

    def _prepare_return(self, kind: str) -> None:
        """先问服务端有没有待验收申请，避免本地状态过期时重复提交。

        离线时最多等 3 秒，连续不上就直接弹二次确认窗，不让界面迟迟不响应。
        """
        result: dict = {}

        def query():
            try:
                result["item"] = self.fetch_return_request()
            except Exception as exc:  # noqa: BLE001 - 查询失败继续走确认流程
                config.log("归还申请预检查失败：%r" % exc)

        thread = threading.Thread(target=query, daemon=True)
        thread.start()
        thread.join(timeout=3.0)
        item = result.get("item")
        if item and self._return_item_state(item) == RETURN_PENDING:
            profile = self.apply_return_item(item)
            if not profile.get("暂停采集"):
                profile["暂停采集"] = True
                profile["上次状态"] = RETURN_SUBMITTED_STATUS
                profile_store.save(profile)
                self.profile = profile
            self.notify("已有待验收的归还申请", "请等待管理员验收后再操作。")
            self._refresh_icon()
            return
        self._return_confirm_dialog(kind)

    def _return_confirm_dialog(self, kind: str):
        """归还二次确认窗（3.3）：警示卡 + 5 秒倒计时进度条，确认按钮禁用→启用。"""
        def build(root, state, close):
            if True:
                colors = ui_kit.COLORS
                ui_kit.apply_window(root, 520, 470, title="确认%s" % kind)
                p = profile_store.load()
                rec = p.get("上次记录") or {}
                machine = str(p.get("计算机名") or rec.get("计算机名") or "未采集")
                fingerprint = str(p.get("机器指纹") or rec.get("机器指纹") or "未采集")

                # 顶部：警示三角图标 + 标题
                head = tk.Frame(root, bg=colors["bg"])
                head.pack(fill="x", padx=28, pady=(18, 8))
                icon = tk.Canvas(head, width=40, height=40, bg=colors["bg"],
                                 highlightthickness=0)
                icon.pack(side="left", padx=(0, 12))
                ui_kit.round_rect(icon, 2, 2, 38, 38, 10,
                                  fill=colors["warn_dim"], outline=colors["warn"])
                icon.create_polygon(20, 9, 32, 31, 8, 31, fill=colors["warn"],
                                    outline=colors["warn"])
                icon.create_text(20, 25, text="!", fill=colors["bg"],
                                 font=ui_kit.font(11, "bold"))
                title_box = tk.Frame(head, bg=colors["bg"])
                title_box.pack(side="left", fill="x", expand=True)
                tk.Label(title_box, text="确认提交%s？" % kind, bg=colors["bg"],
                         fg=colors["text"], font=ui_kit.font(15, "bold"),
                         anchor="w").pack(fill="x")
                tk.Label(title_box, text="请确认设备信息无误后再提交",
                         bg=colors["bg"], fg=colors["muted"],
                         font=ui_kit.font(9), anchor="w").pack(fill="x", pady=(2, 0))

                warn = ui_kit.Card(root, pad=12)
                warn.pack(fill="x", padx=24, pady=(0, 8))
                tk.Label(warn.body,
                         text=("提交后本机进入待验收状态，自动采集暂停；\n"
                               "管理员验收后设备解除绑定，需要重新登录才能继续采集。"),
                         justify="left", bg=colors["card"], fg=colors["warn"],
                         font=ui_kit.font(9), anchor="w").pack(fill="x")

                info = ui_kit.Card(root, "归还信息", pad=14)
                info.pack(fill="x", padx=24, pady=(0, 8))
                self._status_rows(info, (
                    ("类型", kind),
                    ("使用人", self._person_line(p)),
                    ("计算机名", machine),
                    ("机器指纹", fingerprint),
                ))
                tk.Frame(info.body, bg=colors["line_soft"], height=1).grid(
                    row=4, column=0, columnspan=2, sticky="ew", pady=(6, 8))
                bar = ui_kit.ProgressBar(info.body)
                bar.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(0, 4))
                bar.set(0.0, "为防误触，%d 秒后才能确认" % RETURN_CONFIRM_SECONDS)
                tip = tk.Label(info.body,
                               text="倒计时结束后确认按钮才可用",
                               bg=colors["card"], fg=colors["muted"],
                               font=ui_kit.font(8), anchor="w")
                tip.grid(row=6, column=0, columnspan=2, sticky="ew")

                buttons = tk.Frame(root, bg=colors["bg"])
                buttons.pack(fill="x", padx=24, pady=(6, 14), side="bottom")
                ui_state = {"left": RETURN_CONFIRM_SECONDS}

                def on_confirm():
                    close()
                    threading.Thread(target=self._submit_return_and_report,
                                     args=(kind,), daemon=True).start()

                confirm = ui_kit.Button(buttons, "确认归还（%d）" % RETURN_CONFIRM_SECONDS,
                                        on_confirm, kind="danger", enabled=False)
                confirm.pack(side="right")
                cancel = ui_kit.Button(buttons, "取消", close, kind="secondary")
                cancel.pack(side="right", padx=(0, 10))

                def tick():
                    ui_state["left"] -= 1
                    left = ui_state["left"]
                    total = float(RETURN_CONFIRM_SECONDS)
                    if left > 0:
                        bar.set((total - left) / total,
                                "为防误触，%d 秒后才能确认" % left)
                        confirm.set_text("确认归还（%d）" % left)
                        if state.get("closed"):
                            return
                        root.after(1000, tick)
                        return
                    bar.set(1.0, "现在可以确认归还")
                    tip.configure(text="点击「确认归还」提交申请",
                                  fg=colors["accent"])
                    confirm.set_text("确认归还")
                    confirm.set_enabled(True)

                root.after(1000, tick)
                root.protocol("WM_DELETE_WINDOW", close)
        self._present_window("return-confirm", build)

    def _submit_return_and_report(self, kind: str) -> None:
        ok, message = self.submit_return(kind)
        if ok:
            self.notify("归还申请已提交", message)
        else:
            self._notice_dialog("归还申请提交失败", message)

    def _collect_hardware_snapshot_for_return(self, profile: dict) -> dict:
        """3.7：离职归还前取当前硬件快照；采集失败回退当天较新的上次记录，再失败返回 {}。"""
        try:
            rec, _meta = native_collect.collect()
            if isinstance(rec, dict) and rec:
                config.log("离职归还：已采集当前硬件快照")
                return rec
        except Exception as exc:  # noqa: BLE001 - 采集失败回退上次记录，不影响归还
            config.log("离职归还：原生采集失败，尝试使用上次记录（%r）" % (exc,))
        rec = profile.get("上次记录") or {}
        collected = str(profile.get("上次采集时间")
                        or profile.get("最后上传时间")
                        or profile.get("最后成功日期") or "")
        if isinstance(rec, dict) and rec and collected.startswith(_today()):
            config.log("离职归还：使用当天上次采集记录作为硬件快照")
            return dict(rec)
        config.log("离职归还：无可用硬件快照，回退不带快照提交")
        return {}

    def submit_return(self, kind: str) -> tuple[bool, str]:
        """调用服务端归还申请接口；成功才改本地状态，失败保持原状态。"""
        profile = profile_store.load()
        self.profile = profile
        if self._waiting_active():
            return False, "等待管理员验收期间不能再次提交归还申请"
        rec = profile.get("上次记录") or {}
        servers = self._server_candidates(profile)
        if not servers:
            return False, "尚未配置服务器地址"
        token = str(profile.get("机器令牌") or "")
        if not token:
            return False, "本机尚未注册，请先完成一次采集上报"
        fingerprint = str(profile.get("机器指纹") or rec.get("机器指纹") or "")
        if not fingerprint:
            return False, "缺少机器指纹，请先完成一次采集"
        # 3.7：离职设备归还附带当前硬件快照（供服务端生成离职硬件差异报告）
        hardware_snapshot = {}
        if kind == RETURN_KIND_RESIGN:
            hardware_snapshot = self._collect_hardware_snapshot_for_return(profile)
        payload = {
            "机器指纹": fingerprint,
            "类型": kind,
            "姓名": str(profile.get("姓名") or ""),
            "部门": str(profile.get("部门") or ""),
            "计算机名": str(profile.get("计算机名") or rec.get("计算机名")
                            or os.environ.get("COMPUTERNAME", "")),
        }
        if hardware_snapshot:
            payload["硬件快照"] = hardware_snapshot
        last_error = None
        for server in servers:
            try:
                response = api_client.submit_return_request(server, payload, token)
            except api_client.ApiError as exc:
                if exc.status == 409:
                    self._begin_recycled_wait()
                    return False, exc.detail or RECYCLED_DETAIL
                last_error = exc
                if not self._retry_other_server(exc):
                    break
                continue
            self.mark_return_submitted(kind, response or {})
            # 3.6：提交成功立即进入「待管理员验收归还」窗口（不再只发通知）
            self._begin_pending_wait()
            config.log("已提交归还申请：%s / %s" % (kind, fingerprint))
            return True, RETURN_SUBMITTED_STATUS
        detail = str(getattr(last_error, "detail", "") or last_error or "提交失败")
        config.log("归还申请提交失败：%s" % detail)
        return False, detail

    def mark_return_submitted(self, kind: str, response: dict) -> dict:
        """提交成功后的本地状态：申请时间/类型/状态=待验收，并暂停采集。"""
        response = response or {}
        profile = profile_store.load()
        profile["归还申请时间"] = str(
            response.get("提交时间") or response.get("submitted_at") or _time_text())
        profile["归还类型"] = str(response.get("类型") or response.get("kind") or kind)
        profile["归还状态"] = str(
            response.get("状态") or response.get("status") or RETURN_PENDING)
        profile["暂停采集"] = True
        profile["上次状态"] = RETURN_SUBMITTED_STATUS
        # 3.6：本地等待状态（重启后也能恢复等待窗口）
        profile["等待验收状态"] = "是"
        profile["等待原因"] = WAITING_PENDING_REASON
        profile["等待开始时间"] = profile.get("等待开始时间") or _time_text()
        profile_store.save(profile)
        self.profile = profile
        self._refresh_icon()
        return profile

    # ------------------------------------------------------------- 归还状态同步
    @staticmethod
    def _return_item_state(item: dict) -> str:
        return str(item.get("状态") or item.get("status") or "")

    def fetch_return_request(self, profile: dict | None = None) -> dict | None:
        """查询服务端最近一条归还申请（待验收/已验收）；失败返回 None。"""
        profile = profile or profile_store.load()
        rec = profile.get("上次记录") or {}
        fingerprint = str(profile.get("机器指纹") or rec.get("机器指纹") or "")
        token = str(profile.get("机器令牌") or "")
        if not fingerprint or not token:
            return None
        for server in self._server_candidates(profile):
            try:
                response = api_client.get_return_request(server, fingerprint, token)
            except api_client.ApiError as exc:
                config.log("查询归还申请失败：%s" % exc)
                continue
            item = (response or {}).get("item")
            return item if isinstance(item, dict) and item else None
        return None

    def apply_return_item(self, item: dict) -> dict:
        """把服务端归还申请写回本地状态（暂停/恢复由调用方决定）。"""
        item = item or {}
        profile = profile_store.load()
        state = self._return_item_state(item)
        if state:
            profile["归还状态"] = state
        kind = str(item.get("类型") or item.get("kind") or "")
        if kind:
            profile["归还类型"] = kind
        stamp = str(item.get("提交时间") or item.get("submitted_at") or "")
        if stamp:
            profile["归还申请时间"] = stamp
        profile_store.save(profile)
        self.profile = profile
        return profile

    def refresh_return_state(self) -> tuple[bool, str]:
        """同步服务端归还状态：待验收保持暂停；已验收则进入回收重登流程。"""
        item = self.fetch_return_request()
        if not item:
            return False, "未查询到归还申请"
        state = self._return_item_state(item)
        profile = self.apply_return_item(item)
        if state == RETURN_PENDING:
            if not profile.get("暂停采集"):
                profile["暂停采集"] = True
                profile["上次状态"] = RETURN_SUBMITTED_STATUS
                profile_store.save(profile)
                self.profile = profile
                self._refresh_icon()
            return True, RETURN_PENDING
        if state == "已验收":
            # 3.6：验收后设备已解绑 → 先进等待窗（10 秒）再重新登录
            self._begin_recycled_wait()
            return True, "归还申请已验收"
        return False, state or "未知状态"

    def _notice_dialog(self, title: str, message: str, accent: str = "#ff7187"):
        """通用提示窗（3.3）：按 accent 换图标（成功/失败/提示），标题 + 正文 + 主按钮。"""
        def build(root, state, close):
            if True:
                colors = ui_kit.COLORS
                ui_kit.apply_window(root, 480, 300, title=title)
                accent_value = str(accent or "").lower()
                if accent_value in (colors["accent"], "#3ddc97", "accent", "green"):
                    tone, symbol = "accent", "✓"
                elif accent_value in (colors["warn"], "#f6bb54", "warn", "warning"):
                    tone, symbol = "warn", "!"
                elif accent_value in (colors["primary"], "#3277e8", "primary", "info"):
                    tone, symbol = "primary", "i"
                else:
                    tone, symbol = "danger", "!"
                head = tk.Frame(root, bg=colors["bg"])
                head.pack(fill="x", padx=28, pady=(24, 8))
                icon = tk.Canvas(head, width=46, height=46, bg=colors["bg"],
                                 highlightthickness=0)
                icon.pack(side="left", padx=(0, 14))
                dim_key = {"accent": "accent_dim", "warn": "warn_dim",
                           "danger": "danger_dim", "primary": "primary_dim"}[tone]
                ui_kit.round_rect(icon, 1, 1, 45, 45, 12,
                                  fill=colors[dim_key], outline=colors[tone])
                icon.create_text(23, 24, text=symbol, fill=colors[tone],
                                 font=ui_kit.font(15, "bold"))
                text_box = tk.Frame(head, bg=colors["bg"])
                text_box.pack(side="left", fill="both", expand=True)
                tk.Label(text_box, text=str(title), bg=colors["bg"],
                         fg=colors[tone], font=ui_kit.font(14, "bold"),
                         anchor="w").pack(fill="x", pady=(6, 0))
                tk.Label(text_box, text="HCC 主机资产中心", bg=colors["bg"],
                         fg=colors["muted"], font=ui_kit.font(8),
                         anchor="w").pack(fill="x", pady=(2, 0))

                card = ui_kit.Card(root, pad=16)
                card.pack(fill="x", padx=24, pady=(4, 6))
                tk.Label(card.body, text=str(message), justify="left",
                         wraplength=392, bg=colors["card"], fg=colors["sub"],
                         font=ui_kit.font(10), anchor="w").pack(fill="x")

                buttons = tk.Frame(root, bg=colors["bg"])
                buttons.pack(fill="x", padx=24, pady=(10, 18), side="bottom")
                ok = ui_kit.Button(buttons, "知道了", close, kind="primary")
                ok.pack(side="right")
                root.bind("<Return>", lambda _e: close())
                root.protocol("WM_DELETE_WINDOW", close)
        self._present_window("notice", build)

    def open_dashboard(self, *_):
        server = api_client.normalize_server(
            self.profile.get("当前服务器地址") or self.profile.get("服务器地址", "")
        )
        if not server:
            messagebox.showinfo(TITLE, "请先配置服务器地址。")
            return
        try:
            os.startfile(server)
        except OSError as exc:
            messagebox.showerror(TITLE, "无法打开浏览器：%s" % exc)

    def open_logs(self, *_):
        try:
            if os.path.isfile(config.log_path()):
                subprocess.Popen(["notepad.exe", config.log_path()])
            else:
                os.startfile(config.app_dir())
        except OSError as exc:
            messagebox.showerror(TITLE, "无法打开日志：%s" % exc)

    def show_last(self, *_):
        if getattr(self, "_startup_routing", False):
            self.notify("正在检查设备状态", "启动状态检查完成后再查看采集数据。")
            return
        self.profile = profile_store.load()
        if self._relogin_required():
            # 3.6.1：回收后未重新登录：不得展示上一任员工的旧采集记录
            self.notify("请先重新登录", "设备回收后需重新填写人员信息，旧采集数据已清理。")
            return
        rec = self.profile.get("上次记录") or {}
        if not rec:
            messagebox.showinfo(TITLE, "还没有采集记录。")
            return
        self.show_status()

    @staticmethod
    def _binding_text(profile: dict) -> str:
        """状态窗/菜单显示的绑定与归还状态。"""
        if _is_recycled(profile):
            return "设备已回收，待重新登录"
        if _return_pending(profile):
            return "归还申请待验收（%s）" % (profile.get("归还类型") or RETURN_KIND_NORMAL)
        state = str(profile.get("归还状态") or "")
        if state:
            return state
        binding = str(profile.get("绑定状态") or "")
        if binding:
            return binding
        return "已绑定" if profile.get("姓名") else "未绑定"

    def show_status(self, *_):
        """状态窗（3.3）：品牌头 → 状态 Hero → 三张卡片 → 操作条 → 版本页脚。"""
        if getattr(self, "_startup_routing", False):
            self.notify("正在检查设备状态", "启动状态检查完成后会自动打开对应界面。")
            return
        if self._waiting_active():
            # 3.6：等待验收时「状态」入口打开等待窗口
            self._open_waiting_window()
            return
        if self._relogin_required():
            # 3.6.1：回收待重登时禁止显示普通状态窗（先清理残留旧信息避免泄露）
            self._scrub_old_info_for_relogin()
            self._open_relogin_dialog()
            return

        def build(root, state, close):
            if True:
                colors = ui_kit.COLORS
                ui_kit.apply_window(root, 680, 640, title=TITLE)
                p = profile_store.load()
                rec = p.get("上次记录") or {}
                person = self._person_line(p)
                if person == "未配置":
                    person = "尚未配置人员信息"
                recycled = _is_recycled(p)
                pending = _return_pending(p)

                head = ui_kit.brand_header(
                    root, "HCC 主机资产中心", "员工端 · 主机资产采集",
                    badge="已连接" if not self._needs_config() else "待配置",
                    version=VERSION)
                head.pack(fill="x", padx=28, pady=(16, 8))

                # 先占住底部操作区，保证页脚与按钮永远可见（内容多时压缩中间卡片）
                bottom = tk.Frame(root, bg=colors["bg"])
                bottom.pack(fill="x", padx=24, pady=(0, 10), side="bottom")

                # 状态 Hero
                hero = ui_kit.Card(root, pad=12)
                hero.pack(fill="x", padx=24, pady=(0, 8))
                hero_row = tk.Frame(hero.body, bg=colors["card"])
                hero_row.pack(fill="x", pady=(2, 0))
                dot_tone = "danger" if recycled else ("warn" if pending else "accent")
                ui_kit.status_dot(hero_row, dot_tone, size=10).pack(
                    side="left", padx=(2, 10), pady=2)
                status_text = self._status_line().lstrip("●").strip()
                tk.Label(hero_row, text=status_text, bg=colors["card"],
                         fg=colors["text"], font=ui_kit.font(14, "bold"),
                         anchor="w").pack(side="left")
                binding = self._binding_text(p)
                binding_tone = "danger" if recycled else ("warn" if pending else "accent")
                ui_kit.Badge(hero_row, binding, binding_tone).pack(
                    side="left", padx=(12, 0))
                uploaded = p.get("最后上传时间") or "从未上报"
                tk.Label(hero_row, text="最近上报 %s" % str(uploaded)[:16],
                         bg=colors["card"], fg=colors["muted"],
                         font=ui_kit.font(8)).pack(side="right", padx=(0, 2))
                if recycled or pending:
                    tip = ("设备已回收：请重新填写人员信息后继续采集"
                           if recycled else "归还申请待验收：验收前自动采集暂停")
                    tk.Label(hero.body, text=tip, bg=colors["card"],
                             fg=colors["warn"] if not recycled else colors["danger"],
                             font=ui_kit.font(9), anchor="w").pack(
                        fill="x", pady=(8, 0))

                person_card = ui_kit.Card(root, "人员信息", hint="人员配对与设备领用", pad=12)
                person_card.pack(fill="x", padx=24, pady=(0, 6))
                self._status_rows(person_card, (
                    ("姓名", p.get("姓名") or "未配置"),
                    ("入职时间", normalize_date(p.get("入职时间", "")) or "—"),
                    ("部门 / 职务", " · ".join(x for x in (
                        p.get("部门"), p.get("职务")) if x) or "—", "full"),
                    ("设备序列号",
                     p.get("设备序列号") or rec.get("设备序列号") or "—", "full"),
                ), columns=2)

                collect_card = ui_kit.Card(root, "采集状态", hint="每天自动采集并上报", pad=12)
                collect_card.pack(fill="x", padx=24, pady=(0, 6))
                self._status_rows(collect_card, (
                    ("服务器", p.get("服务器地址") or "未配置"),
                    ("自动采集", "每天 %s" % p.get("采集时间", "09:30")),
                    ("最近采集", p.get("上次采集时间") or "从未"),
                    ("最近上报", p.get("最后上传时间") or "从未"),
                ), columns=2)

                machine_card = ui_kit.Card(root, "设备信息", hint="硬件与网络", pad=12)
                machine_card.pack(fill="x", padx=24, pady=(0, 6))
                self._status_rows(machine_card, (
                    ("计算机名", rec.get("计算机名") or p.get("计算机名") or "—"),
                    ("IP 地址", "、".join(rec.get("IP地址") or []) or "—"),
                    ("处理器", rec.get("处理器") or "—", "full"),
                    ("内存", rec.get("内存") or "—", "full"),
                ), columns=2)

                buttons = tk.Frame(bottom, bg=colors["bg"])
                buttons.pack(fill="x")
                ui_kit.Button(
                    buttons, "立即采集",
                    lambda: (close(), self.collect_now()),
                    kind="primary").pack(side="left", padx=(0, 8))
                ui_kit.Button(
                    buttons, "修改资料",
                    lambda: (close(), self.edit_profile()),
                    kind="secondary").pack(side="left", padx=(0, 8))
                for label, kind in (("设备归还…", RETURN_KIND_NORMAL),
                                    ("离职设备归还…", RETURN_KIND_RESIGN)):
                    button = ui_kit.Button(
                        buttons, label,
                        lambda k=kind: (close(), self.request_return(k)),
                        kind="ghost", small=True)
                    button.pack(side="left", padx=(0, 8))
                    if recycled or pending:
                        button.set_enabled(False)
                ui_kit.Button(buttons, "关闭", close,
                              kind="ghost", small=True).pack(side="right")

                tk.Frame(bottom, bg=colors["line_soft"], height=1).pack(
                    fill="x", pady=(6, 5))
                tk.Label(bottom,
                         text="HCC Agent V%s · 数据仅用于资产登记" % VERSION,
                         bg=colors["bg"], fg=colors["muted"],
                         font=ui_kit.font(8)).pack(anchor="w")
        self._present_window("status", build)

    # ------------------------------------------------------------- 资料对话框（3.3 设计系统重做）
    def edit_profile(self, *_ , first_time: bool = False, _sync: bool = False,
                     _lock_wait: float | None = None, _lock_held: bool = False,
                     _on_close=None):
        """首次配置 / 人员资料：品牌头 + 滚动表单三卡 + 固定操作区 + ErrorBanner。"""
        if getattr(self, "_startup_routing", False) and not first_time:
            self.notify("正在检查设备状态", "启动状态检查完成后会自动打开对应界面。")
            return
        if self._waiting_active() and not first_time:
            self.notify("等待管理员验收", "验收完成前不能修改本人资料。")
            return
        if not first_time and self._relogin_required():
            # 3.6.1：设备已回收待重登时，「修改本人资料」也只打开强制重新登录资料框
            self._open_relogin_dialog()
            return

        def build(root, state, close):
            if True:
                colors = ui_kit.COLORS
                ui_kit.apply_window(
                    root, 660, 640,
                    title="HCC 首次配置" if first_time else "HCC 人员资料")
                p = profile_store.load()
                rec = p.get("上次记录") or {}
                badge_text = "首次配置" if first_time else "人员资料"
                head = ui_kit.brand_header(
                    root, "HCC 主机资产中心",
                    "首次登录请填写本人资料，后续采集自动带上入职时间与设备序列号"
                    if first_time else "人员资料会随每日采集一起上报",
                    badge=badge_text, version=VERSION)
                head.pack(fill="x", padx=26, pady=(14, 7))

                scroll = ui_kit.ScrollArea(root, bg=colors["bg"])
                scroll.pack(fill="both", expand=True, padx=(24, 18), pady=(0, 4))
                content = scroll.body
                card_bg = colors["card"]

                entries = {}
                serial_state = {
                    "value": str(p.get("设备序列号") or rec.get("设备序列号") or "").strip(),
                    "reading": False,
                    "pending": None,
                }
                auto_collect_var = tk.BooleanVar(value=bool(p.get("自动采集", True)))
                autostart_var = tk.BooleanVar(value=bool(p.get("开机自启", True)))

                # ---- 卡：上报服务器
                server_card = ui_kit.Card(content, "上报服务器",
                                          "员工端把采集数据上报到 HCC", pad=13)
                server_card.pack(fill="x", pady=(0, 10))
                server_field = ui_kit.Field(server_card.body, "服务器地址",
                                            p.get("服务器地址", ""), required=True,
                                            label_width=100)
                server_field.pack(fill="x", pady=3)
                fallback_field = ui_kit.Field(server_card.body, "兜底服务器地址",
                                              p.get("兜底服务器地址", ""),
                                              label_width=100)
                fallback_field.pack(fill="x", pady=3)
                entries["服务器地址"] = server_field
                entries["兜底服务器地址"] = fallback_field

                # ---- 卡：本人资料（姓名/部门、职务/入职时间 双列，压缩纵向高度）
                person_card = ui_kit.Card(content, "本人资料",
                                          "用于人员配对与设备领用档案", pad=13)
                person_card.pack(fill="x", pady=(0, 10))

                def pair_row(left_key, right_key, right_value=None,
                             right_placeholder=""):
                    row = tk.Frame(person_card.body, bg=card_bg)
                    row.pack(fill="x", pady=2)
                    row.columnconfigure(0, weight=1)
                    row.columnconfigure(1, weight=1)
                    left = ui_kit.Field(row, left_key, p.get(left_key, ""),
                                        required=True, label_width=72)
                    left.grid(row=0, column=0, sticky="ew", padx=(0, 8))
                    right = ui_kit.Field(row, right_key,
                                         p.get(right_key, "") if right_value is None
                                         else right_value, required=True,
                                         label_width=72,
                                         placeholder=right_placeholder)
                    right.grid(row=0, column=1, sticky="ew", padx=(8, 0))
                    entries[left_key] = left
                    entries[right_key] = right
                    return left, right

                # 3.5：部门改为下拉选择（选项来自服务端主数据，失败用缓存/内置默认）
                dept_options = profile_store.department_options(p)
                current_dept = str(p.get("部门") or "").strip()
                if current_dept and current_dept not in dept_options:
                    dept_options.insert(0, current_dept)   # 旧值临时加入，避免下拉空白

                first_row = tk.Frame(person_card.body, bg=card_bg)
                first_row.pack(fill="x", pady=2)
                first_row.columnconfigure(0, weight=1)
                first_row.columnconfigure(1, weight=1)
                name_field = ui_kit.Field(first_row, "姓名", p.get("姓名", ""),
                                          required=True, label_width=72)
                name_field.grid(row=0, column=0, sticky="ew", padx=(0, 8))
                dept_select = ui_kit.Select(first_row, "部门", dept_options,
                                            current_dept, required=True,
                                            label_width=72)
                dept_select.grid(row=0, column=1, sticky="ew", padx=(8, 0))
                entries["姓名"] = name_field
                entries["部门"] = dept_select

                dept_state = {"pending": None, "loading": False}

                def fetch_departments():
                    # 后台拉取（最多 3 秒），不阻塞对话框；失败静默用缓存/默认
                    if dept_state["loading"]:
                        return
                    dept_state["loading"] = True
                    try:
                        names = self.refresh_departments(timeout=3)
                    except Exception as exc:  # noqa: BLE001 - 部门刷新失败不影响填表
                        config.log("部门列表刷新异常：%r" % exc)
                        names = []
                    finally:
                        dept_state["loading"] = False
                    if names:
                        dept_state["pending"] = list(names)

                threading.Thread(target=fetch_departments, daemon=True).start()

                def poll_departments():
                    try:
                        if dept_state["pending"] is not None:
                            names = dept_state["pending"]
                            dept_state["pending"] = None
                            current = dept_select.get()
                            options = list(names)
                            if current and current not in options:
                                options.insert(0, current)
                            dept_select.set_options(options, current or None)
                        root.after(200, poll_departments)
                    except tk.TclError:
                        pass

                root.after(200, poll_departments)

                pair_row("职务", "入职时间",
                         right_value=normalize_date(p.get("入职时间", ""))
                         or p.get("入职时间", ""),
                         right_placeholder="YYYY-MM-DD")

                # 设备序列号：只读输入框 + 「自动读取」徽标 + 「重新读取」幽灵按钮
                serial_row = tk.Frame(person_card.body, bg=card_bg)
                serial_row.pack(fill="x", pady=(2, 0))
                reread_button = ui_kit.Button(serial_row, "重新读取", lambda: None,
                                              kind="ghost", small=True)
                reread_button.pack(side="right", padx=(8, 0))
                ui_kit.Badge(serial_row, "自动读取", "primary").pack(
                    side="right", padx=(8, 0), pady=2)
                serial_field = ui_kit.Field(serial_row, "设备序列号",
                                            serial_state["value"], readonly=True,
                                            label_width=72)
                serial_field.pack(side="left", fill="x", expand=True)

                def set_serial_text(text):
                    try:
                        serial_field.set(text)
                    except tk.TclError:
                        pass

                def apply_serial(value):
                    if value:
                        serial_state["value"] = value
                    serial_state["reading"] = False
                    set_serial_text(serial_state["value"]
                                    or "未读取到（可由管理员补录）")
                    try:
                        reread_button.set_enabled(True)
                        reread_button.set_text("重新读取")
                    except tk.TclError:
                        pass

                def start_read():
                    if serial_state["reading"]:
                        return
                    serial_state["reading"] = True
                    serial_state["pending"] = None
                    try:
                        if not serial_state["value"]:
                            set_serial_text("读取中…")
                        reread_button.set_enabled(False)
                        reread_button.set_text("读取中…")
                    except tk.TclError:
                        return

                    def worker():
                        # 后台线程只写共享状态，所有 Tk 操作都在对话框线程里做
                        try:
                            value = serial_number.read_serial()
                        except Exception:  # noqa: BLE001 - 读不到就留空
                            value = ""
                        serial_state["pending"] = value or ""

                    threading.Thread(target=worker, daemon=True).start()

                def poll_serial():
                    try:
                        if serial_state["pending"] is not None:
                            value = serial_state["pending"]
                            serial_state["pending"] = None
                            apply_serial(value)
                        root.after(150, poll_serial)
                    except tk.TclError:
                        pass

                reread_button._command = start_read
                start_read()

                # ---- 卡：采集设置
                setting_card = ui_kit.Card(content, "采集设置",
                                           "每天按设定时间自动采集并上报", pad=13)
                setting_card.pack(fill="x", pady=(0, 6))
                collect_field = ui_kit.Field(setting_card.body, "每日采集时间",
                                             p.get("采集时间", "09:30"),
                                             required=True, label_width=100)
                collect_field.pack(fill="x", pady=3)
                entries["采集时间"] = collect_field
                option_row = tk.Frame(setting_card.body, bg=card_bg)
                option_row.pack(fill="x", pady=(2, 0), padx=(0, 2))
                ui_kit.Checkbox(option_row, "自动采集", auto_collect_var).pack(
                    side="left", padx=(0, 20))
                ui_kit.Checkbox(option_row, "开机自启", autostart_var).pack(side="left")
                # 说明文字 + 底部留白：填满首屏空白，滚动到底也不裁圆角
                tk.Label(content, text="采集范围仅包括硬件配置、系统信息、IP/MAC 与本人资料；"
                                       "保存后会立即采集一次，之后由托盘每天自动上报。",
                         bg=colors["bg"], fg=colors["muted"], font=ui_kit.font(8),
                         justify="left", anchor="w", wraplength=560).pack(
                    fill="x", pady=(8, 2))
                tk.Frame(content, bg=colors["bg"], height=2).pack(fill="x")

                # ---- 底部固定操作区
                footer = tk.Frame(root, bg=colors["bg"])
                footer.pack(fill="x", padx=26, pady=(0, 12), side="bottom")
                tk.Frame(footer, bg=colors["line_soft"], height=1).pack(
                    fill="x", pady=(0, 6))
                error_banner = ui_kit.ErrorBanner(footer)
                error_banner.pack(fill="x", pady=(0, 8))
                error_banner.hide()

                def show_error(message, error_fields=()):
                    for field in entries.values():
                        field.set_error(False)
                    for field in error_fields:
                        field.set_error(True)
                    error_banner.show(message)
                    try:
                        root.bell()
                    except tk.TclError:
                        pass

                def save():
                    values = {key: field.get() for key, field in entries.items()}
                    labels = {"服务器地址": "服务器地址", "姓名": "姓名", "部门": "部门",
                              "职务": "职务", "入职时间": "入职时间"}
                    missing = [label for key, label in labels.items()
                               if not values.get(key)]
                    if missing:
                        show_error("带 * 的为必填项：%s" % "、".join(missing),
                                   [entries[key] for key in labels
                                    if not values.get(key)])
                        return
                    # 3.5：部门只能从下拉列表中选择（不允许自由文本/旧值不在列表）
                    dept_value = str(values.get("部门") or "").strip()
                    if not department_allowed(dept_value, dept_select.options):
                        show_error("请从下拉列表中选择部门", [dept_select])
                        return
                    if not api_client.normalize_server(values["服务器地址"]):
                        show_error("服务器地址格式不正确，例如 http://192.168.0.193:7700",
                                   [entries["服务器地址"]])
                        return
                    onboard = normalize_date(values["入职时间"])
                    if not onboard:
                        show_error("入职时间应为 YYYY-MM-DD，例如 2026-11-16"
                                   "（也支持 2026/11/16、2026.11.16）",
                                   [entries["入职时间"]])
                        return
                    try:
                        dt.datetime.strptime(values["采集时间"], "%H:%M")
                    except ValueError:
                        show_error("每日采集时间格式应为 HH:MM，例如 09:30",
                                   [entries["采集时间"]])
                        return
                    values["入职时间"] = onboard
                    values["设备序列号"] = str(serial_state["value"] or "").strip()
                    values["服务器地址"] = api_client.normalize_server(
                        values["服务器地址"])
                    values["兜底服务器地址"] = api_client.normalize_server(
                        values["兜底服务器地址"]) or "http://192.168.40.194:7700"
                    current = profile_store.load()
                    current.update(values)
                    current["自动采集"] = bool(auto_collect_var.get())
                    current["开机自启"] = bool(autostart_var.get())
                    # 设备被回收后重新登录：保存即恢复自动采集（待验收则继续保持暂停）
                    if first_time or self.recycled_this_run or _is_recycled(current):
                        current["暂停采集"] = False
                    # 3.7.1 T5：保存资料即清等待、冻结快照并递增绑定纪元（作废旧倒计时）
                    current["等待验收状态"] = "否"
                    current["等待开始时间"] = ""
                    current["等待原因"] = ""
                    profile_store.save(current)
                    self.profile = current
                    self._saved_profile_snapshot = self._snapshot_current_profile(current)
                    self._bump_bind_epoch("保存人员资料")
                    set_autostart(current["开机自启"])
                    config.log("人员资料已保存：%s / %s / %s / 入职 %s / 序列号 %s" % (
                        values["姓名"], values["部门"], values["职务"],
                        values["入职时间"], values["设备序列号"] or "（空）"))
                    close()
                    self.configured_this_run = True
                    self._refresh_icon()
                    threading.Thread(target=self.collect_now,
                                     kwargs={"background": True}, daemon=True).start()

                actions = tk.Frame(footer, bg=colors["bg"])
                actions.pack(fill="x")
                save_button = ui_kit.Button(actions, "保存并开始采集", save,
                                            kind="primary")
                save_button.pack(side="right")
                if not first_time:
                    ui_kit.Button(actions, "取消", close,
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
                poll_serial()
        presented = self._present_window("profile", build, on_close=_on_close,
                                         replace=bool(first_time))
        if not presented and callable(_on_close):
            try:
                _on_close()
            except Exception:  # noqa: BLE001
                pass
        return presented

    # ------------------------------------------------------------- 兼容旧接口（测试/旧调用）
    @staticmethod
    def _card(parent, title=None):
        """兼容旧调用：返回 ui_kit 圆角卡片（内容区用 .body）。"""
        return ui_kit.Card(parent, title=title)

    @staticmethod
    def _status_rows(card, rows, columns=1):
        """在卡片里排版「标签: 值」行。

        每项可为 (label, value) 或 (label, value, "full")：
        full 行占满整行并对长值自动换行，避免两列布局把长文本截断成“bug”。
        """
        container = getattr(card, "body", card)
        try:
            bg = container.cget("bg")
        except Exception:  # noqa: BLE001
            bg = ui_kit.COLORS["card"]
        columns = max(1, int(columns or 1))
        color_muted = ui_kit.COLORS["muted"]
        color_text = ui_kit.COLORS["text"]
        wrap_rows = []          # (label_widget, kind)
        state = {"row": 0}
        pending = []

        def make_label(text, color, stretch=False):
            label = tk.Label(container, text=str(text), bg=bg, fg=color,
                             font=ui_kit.font(9), anchor="w", justify="left")
            return label

        def add_full(label, value):
            row = state["row"]
            make_label(label, color_muted).grid(
                row=row, column=0, sticky="nw", pady=3, padx=(0, 10))
            value_label = make_label(value, color_text)
            # 静态换行宽度：避免窗口重排时反复改 wraplength 导致高度抖动
            value_label.configure(wraplength=430)
            value_label.grid(row=row, column=1, columnspan=max(1, columns * 2 - 1),
                             sticky="w", pady=3, padx=(0, 6))
            state["row"] += 1

        def add_pair(pairs):
            row = state["row"]
            for index, (label, value) in enumerate(pairs):
                col = index * 2
                make_label(label, color_muted).grid(
                    row=row, column=col, sticky="nw", pady=3, padx=(0, 8))
                value_label = make_label(value, color_text)
                value_label.configure(wraplength=160)
                value_label.grid(row=row, column=col + 1, sticky="nw",
                                 pady=3, padx=(0, 20))
            state["row"] += 1

        for item in rows:
            label, value = item[0], item[1]
            is_full = len(item) > 2 and str(item[2]) == "full"
            if is_full:
                if pending:
                    add_pair(pending)
                    pending = []
                add_full(label, value)
                continue
            pending.append((label, value))
            if len(pending) >= columns:
                add_pair(pending)
                pending = []
        if pending:
            add_pair(pending)

        if columns > 1:
            try:
                container.columnconfigure(3, weight=1)
            except tk.TclError:
                pass

    @staticmethod
    def _hover_button(parent, text, command, primary=True, small=False):
        """兼容旧调用：统一走 ui_kit.Button（primary/secondary）。"""
        return ui_kit.Button(parent, text, command,
                             kind="primary" if primary else "secondary",
                             small=small)

    @staticmethod
    def _entry(parent, value="", textvariable=None, readonly=False):
        """兼容旧调用：深色圆角风格输入框（无外框，建议改用 ui_kit.Field）。"""
        entry = tk.Entry(
            parent, textvariable=textvariable, bd=0, relief="flat",
            bg=ui_kit.COLORS["bg_soft"],
            fg=ui_kit.COLORS["sub"] if readonly else ui_kit.COLORS["text"],
            insertbackground=ui_kit.COLORS["accent"],
            readonlybackground=ui_kit.COLORS["bg_soft"],
            disabledbackground=ui_kit.COLORS["bg_soft"],
            font=ui_kit.font(10), highlightthickness=0)
        if value and textvariable is None:
            entry.insert(0, value)
        if readonly:
            entry.configure(state="readonly")
        return entry

    @staticmethod
    def _form_section(parent, title, hint=""):
        """兼容旧调用：返回卡片内容区（body），可直接 grid 表单行。"""
        card = ui_kit.Card(parent, title=title, hint=hint or None)
        card.pack(fill="x", pady=(0, 12))
        try:
            card.body.columnconfigure(1, weight=1)
        except tk.TclError:
            pass
        return card.body

    @staticmethod
    def _form_entry(grid, row, label, value, entries, key,
                    required=False, hint=""):
        """兼容旧调用：标签 + 输入框（新界面请直接用 ui_kit.Field）。"""
        try:
            bg = grid.cget("bg")
        except Exception:  # noqa: BLE001
            bg = ui_kit.COLORS["card"]
        label_box = tk.Frame(grid, bg=bg)
        label_box.grid(row=row, column=0, sticky="w", padx=(0, 14), pady=4)
        tk.Label(label_box, text=label, bg=bg, fg=ui_kit.COLORS["sub"],
                 font=ui_kit.font(9)).pack(side="left")
        if required:
            tk.Label(label_box, text=" *", bg=bg, fg=ui_kit.COLORS["warn"],
                     font=ui_kit.font(9, "bold")).pack(side="left")
        if hint:
            tk.Label(label_box, text=hint, bg=bg, fg=ui_kit.COLORS["muted"],
                     font=ui_kit.font(8)).pack(side="left", padx=(6, 0))
        entry = Agent._entry(grid, value)
        entry.grid(row=row, column=1, columnspan=2, sticky="ew",
                   pady=4, ipady=6)
        entries[key] = entry
        return entry

    @staticmethod
    def _style(root):
        """兼容旧调用：统一底色（3.3 新窗口请优先用 ui_kit.apply_window）。"""
        try:
            root.configure(bg=ui_kit.COLORS["bg"])
        except tk.TclError:
            pass
        try:
            root.tk.call("tk", "scaling", 1.2)
        except tk.TclError:
            pass

    def quit(self, *_):
        config.log("用户退出托盘")
        self._write_clean_exit_marker("user-quit")
        self._request_process_exit("user-quit")


def run() -> int:
    ok, handle = single_instance()
    if not ok:
        config.log("已有 HCC 托盘实例在运行")
        return 0
    try:
        return Agent().run()
    finally:
        if handle:
            try:
                ctypes.windll.kernel32.CloseHandle(handle)
            except Exception:
                pass
