# -*- coding: utf-8 -*-
"""HCC 员工端守护进程（3.7.1 T6）。

用法：
    HostCollector.exe --watchdog --parent-pid <pid> [--interval 30] [--exe <path>]

职责：
- 每 ``interval`` 秒探测父托盘进程是否存活；
- 父进程干净退出（``clean_exit.flag`` 且无 ``update.marker``）→ 守护退出，不重启；
- 更新中（``update.marker`` 存在）→ 守护等待/退出，避免与更新脚本双启；
- 非干净退出 → 等待 ``restart_delay`` 秒重启托盘；1 分钟内最多 ``max_restarts`` 次，
  超限写日志并退出，防止死循环；
- 重启的子进程带 ``HCC_WATCHDOG_CHILD=1``，子进程据此不再拉起新的守护。
"""
from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import time
from collections import deque

VERSION = "3.7.1"
DEFAULT_INTERVAL = 30.0
DEFAULT_RESTART_DELAY = 3.0
DEFAULT_MAX_RESTARTS = 3
DEFAULT_WINDOW = 60.0
_WAIT_TIMEOUT = 0x00000102


def app_dir() -> str:
    """与 collector.config.app_dir 保持一致（不引入 Tk/包依赖）。"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "HostCollector")


def guardian_log_path() -> str:
    return os.path.join(app_dir(), "guardian.log")


def log(message: str) -> None:
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), message)
    try:
        os.makedirs(app_dir(), exist_ok=True)
        with open(guardian_log_path(), "a", encoding="utf-8") as output:
            output.write(line + "\n")
    except OSError:
        pass
    try:
        print(line)
    except Exception:  # noqa: BLE001 - 无控制台环境忽略
        pass


def marker(name: str) -> str:
    return os.path.join(app_dir(), name)


def is_process_alive(pid: int) -> bool:
    """OpenProcess + WaitForSingleObject(0) 判断进程是否存活（不依赖 psutil）。"""
    if not pid:
        return False
    process = None
    try:
        process = ctypes.windll.kernel32.OpenProcess(0x00100000, False, int(pid))
        if not process:
            return False
        return ctypes.windll.kernel32.WaitForSingleObject(process, 0) == _WAIT_TIMEOUT
    except Exception:  # noqa: BLE001 - 非 Windows/权限问题按已退出处理
        return False
    finally:
        if process:
            try:
                ctypes.windll.kernel32.CloseHandle(process)
            except Exception:  # noqa: BLE001
                pass


def _default_exe() -> str:
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project, "main.py")


def _spawn(exe: str, cwd: str | None = None) -> subprocess.Popen:
    env = os.environ.copy()
    env["HCC_WATCHDOG_CHILD"] = "1"
    command = [exe]
    if exe.lower().endswith(".py"):
        command = [sys.executable, exe]
    creationflags = 0
    if os.name == "nt":
        creationflags = 0x00000008 | 0x00000200   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    return subprocess.Popen(command, cwd=cwd or os.path.dirname(exe) or None,
                            env=env, creationflags=creationflags)


def run(parent_pid: int | None = None, exe: str | None = None,
        interval: float = DEFAULT_INTERVAL,
        restart_delay: float = DEFAULT_RESTART_DELAY,
        max_restarts: int = DEFAULT_MAX_RESTARTS,
        window: float = DEFAULT_WINDOW,
        max_cycles: int | None = None) -> int:
    """守护主循环；返回进程退出码（0=正常退出，非 0=异常/超限）。"""
    if os.environ.get("HCC_WATCHDOG_CHILD", "").strip() in ("1", "true", "yes"):
        log("检测到 HCC_WATCHDOG_CHILD=1，守护自身不再嵌套")
        return 0
    exe = exe or _default_exe()
    pid = int(parent_pid or 0)
    log("守护启动：parent_pid=%s exe=%s interval=%s" % (pid, exe, interval))
    history: deque = deque()
    cycles = 0
    while True:
        cycles += 1
        if max_cycles is not None and cycles > max_cycles:
            log("达到 max_cycles，守护退出")
            return 0
        if pid and is_process_alive(pid):
            time.sleep(max(1.0, float(interval)))
            continue
        # 父进程不在：区分正常退出 / 更新 / 崩溃
        clean = os.path.isfile(marker("clean_exit.flag"))
        updating = os.path.isfile(marker("update.marker"))
        if updating:
            log("检测到 update.marker，更新由更新脚本重启，守护退出避免双启")
            return 0
        if clean:
            log("托盘已干净退出（clean_exit.flag），守护不再重启")
            return 0
        now = time.time()
        history = deque(t for t in history if now - t < float(window))
        if len(history) >= int(max_restarts):
            log("异常退出重启超过 %d 次/%s 秒，守护退出防止死循环"
                % (int(max_restarts), window))
            return 1
        history.append(now)
        log("托盘异常退出，%.1f 秒后自动拉起（%.0f 秒内第 %d 次）"
            % (restart_delay, window, len(history)))
        time.sleep(max(0.0, float(restart_delay)))
        try:
            process = _spawn(exe)
        except Exception as exc:  # noqa: BLE001 - 拉起失败写日志退出
            log("拉起托盘失败：%r" % (exc,))
            return 2
        pid = int(process.pid or 0)
        log("已拉起托盘：pid=%s" % pid)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="HCC Agent guardian")
    parser.add_argument("--parent-pid", type=int, default=0)
    parser.add_argument("--exe", default="")
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL)
    parser.add_argument("--restart-delay", type=float, default=DEFAULT_RESTART_DELAY)
    parser.add_argument("--max-restarts", type=int, default=DEFAULT_MAX_RESTARTS)
    parser.add_argument("--window", type=float, default=DEFAULT_WINDOW)
    args = parser.parse_args(argv)
    return run(parent_pid=args.parent_pid or None, exe=args.exe or None,
               interval=args.interval, restart_delay=args.restart_delay,
               max_restarts=args.max_restarts, window=args.window)


if __name__ == "__main__":
    sys.exit(main())
