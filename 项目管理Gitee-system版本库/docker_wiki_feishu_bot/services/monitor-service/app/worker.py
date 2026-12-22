"""群监控工作进程。

在 monitor-service 容器内启动 record_product.py，并保留原来的
.monitor_stop / .monitor_heartbeat 控制方式。
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from datetime import datetime

from .config import (
    HEARTBEAT_FILE,
    MONITOR_DATA_DIR,
    MONITOR_LOCAL_DATA_DIR,
    PROJECT_DIR,
    STOP_FILE,
)

_stop_event = threading.Event()
_child: subprocess.Popen | None = None
_lock = threading.Lock()


def _log(message: str) -> None:
    print(
        f"[MONITOR-WORKER] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {message}",
        flush=True,
    )


def _clear_heartbeat() -> None:
    try:
        HEARTBEAT_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def _start_child() -> subprocess.Popen:
    env = os.environ.copy()
    env["MONITOR_DATA_DIR"] = str(MONITOR_LOCAL_DATA_DIR)
    env["JXSPACE_MONITOR_LOCAL_DATA_DIR"] = str(MONITOR_LOCAL_DATA_DIR)
    script = PROJECT_DIR / "record_product.py"
    _log(f"启动工作进程: {script}")
    return subprocess.Popen(
        [sys.executable, str(script)],
        cwd=str(PROJECT_DIR),
        env=env,
    )


def _worker_loop() -> None:
    global _child
    MONITOR_DATA_DIR.mkdir(parents=True, exist_ok=True)

    while not _stop_event.is_set():
        if STOP_FILE.exists():
            _clear_heartbeat()
            _stop_event.wait(2)
            continue

        with _lock:
            _child = _start_child()
        child = _child

        while not _stop_event.is_set():
            return_code = child.poll()
            if return_code is not None:
                break
            time.sleep(1)

        if _stop_event.is_set():
            _terminate_child(child)
            break

        _log(f"工作进程退出 (exit={child.returncode})，3 秒后重启")
        _stop_event.wait(3)


def _terminate_child(child: subprocess.Popen) -> None:
    if child.poll() is not None:
        return
    try:
        child.terminate()
        child.wait(timeout=10)
    except Exception:  # noqa: BLE001
        try:
            child.kill()
        except Exception:  # noqa: BLE001
            pass


def start_worker() -> None:
    thread = threading.Thread(
        target=_worker_loop,
        name="monitor-worker",
        daemon=True,
    )
    thread.start()


def stop_worker() -> None:
    _stop_event.set()
    with _lock:
        child = _child
    if child:
        _terminate_child(child)
    _clear_heartbeat()
