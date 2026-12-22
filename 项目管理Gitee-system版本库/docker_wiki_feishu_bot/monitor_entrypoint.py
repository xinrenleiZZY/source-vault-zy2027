"""
群监控守护进程入口包装器（容器 PID 1）

通过 .monitor_stop 文件信号控制 record_product.py 的启停：
- 存在 .monitor_stop  -> 容器保持存活并空转（不运行监控），
  避免 record_product.py 退出后 restart: unless-stopped 立即重启导致的“停止无效”
- 不存在 .monitor_stop -> 运行 record_product.py；若进程异常退出则自动重启

这样“停止”是真正的停止（容器仍 Up，但不再运行监控），
“启动”只需删除 stop 文件即可恢复运行。
"""

import os
import signal
import subprocess
import sys
import time
from datetime import datetime

import jxspace_storage

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MONITOR_DATA_DIR = os.getenv("MONITOR_DATA_DIR", BASE_DIR)
STOP_FILE = jxspace_storage.path(
    "monitor",
    ".monitor_stop",
    local_root=MONITOR_DATA_DIR,
)
HEARTBEAT_FILE = jxspace_storage.path(
    "monitor",
    ".monitor_heartbeat",
    local_root=MONITOR_DATA_DIR,
)
SCRIPT = os.path.join(BASE_DIR, "record_product.py")

_child = None
_stopping = False


def _log(msg: str) -> None:
    print(f"[ENTRYPOINT] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def _clear_heartbeat() -> None:
    try:
        HEARTBEAT_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def _handle_signal(signum, frame) -> None:
    global _stopping
    _stopping = True
    _log(f"收到信号 {signum}，正在退出容器...")
    if _child is not None and _child.poll() is None:
        try:
            _child.terminate()
            _child.wait(timeout=10)
        except Exception:
            try:
                _child.kill()
            except Exception:
                pass
    sys.exit(0)


def main() -> None:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    _log("监控入口包装器启动")

    while True:
        if STOP_FILE.exists():
            # 已收到停止信号：保持容器存活并空转，等待启动（删除 stop 文件）
            _clear_heartbeat()
            time.sleep(2)
            continue

        _log("启动监控进程 record_product.py")
        _child = subprocess.Popen([sys.executable, SCRIPT], cwd=BASE_DIR)
        _child.wait()
        _log(f"监控进程已退出 (exit={_child.returncode})")

        if STOP_FILE.exists():
            _clear_heartbeat()
            time.sleep(1)
            continue

        # 非停止原因退出（如异常崩溃），稍后自动重启
        _log("监控进程意外退出，3 秒后自动重启")
        time.sleep(3)


if __name__ == "__main__":
    main()
