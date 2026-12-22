"""按 08:00-10:00 启停飞书长连接工作进程。"""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from typing import Any

from .config import RuntimeConfig, load_config

logger = logging.getLogger("feishu-listener.supervisor")


def _write_heartbeat(
    config: RuntimeConfig,
    process: subprocess.Popen[Any] | None,
    state: str,
    **extra: Any,
) -> None:
    config.data_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "state": state,
        "updated_at": datetime.now(config.timezone).isoformat(),
        "pid": os.getpid(),
        "worker_pid": process.pid if process and process.poll() is None else None,
        "window": f"{config.start_hour:02d}:00-{config.end_hour:02d}:00",
        "timezone": config.timezone_name,
        "bot_app_id": config.bot_app_id,
        "target_chat_ids": sorted(config.target_chat_ids),
        **extra,
    }
    temp_file = config.heartbeat_file.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temp_file.replace(config.heartbeat_file)


def _stop_worker(process: subprocess.Popen[Any]) -> None:
    if process.poll() is not None:
        return
    logger.info("停止长连接工作进程 pid=%s", process.pid)
    process.terminate()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        logger.warning("工作进程未在 15 秒内退出，执行强制终止")
        process.kill()
        process.wait(timeout=5)


def run(config: RuntimeConfig, stop_event: threading.Event) -> int:
    worker: subprocess.Popen[Any] | None = None
    last_exit_code: int | None = None
    restart_after = 0.0

    while not stop_event.is_set():
        now = datetime.now(config.timezone)
        business_window = config.is_active(now)
        active = business_window or config.always_connected

        if worker is not None and worker.poll() is not None:
            last_exit_code = worker.returncode
            logger.warning(
                "长连接工作进程已退出 code=%s，将在窗口内按重试间隔重启",
                last_exit_code,
            )
            worker = None
            restart_after = time.monotonic() + config.restart_seconds

        if not active and worker is not None:
            _stop_worker(worker)
            worker = None
            last_exit_code = 0

        if active and worker is None and time.monotonic() >= restart_after:
            if not config.settings_file.exists():
                logger.error("未找到机器人配置: %s", config.settings_file)
            else:
                logger.info("进入连接窗口，启动长连接工作进程")
                worker = subprocess.Popen(
                    [sys.executable, "-m", "app.worker"],
                    cwd=os.getcwd(),
                    env=os.environ.copy(),
                )

        state = (
            "connected-window"
            if worker is not None
            else "idle"
            if not active
            else "waiting-restart"
        )
        _write_heartbeat(
            config,
            worker,
            state,
            active=business_window,
            always_connected=config.always_connected,
            last_exit_code=last_exit_code,
        )
        stop_event.wait(config.poll_seconds)

    if worker is not None:
        _stop_worker(worker)
    _write_heartbeat(
        config,
        None,
        "stopped",
        active=False,
        always_connected=config.always_connected,
        last_exit_code=last_exit_code,
    )
    return 0


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config = load_config()
    stop_event = threading.Event()

    def trigger_shutdown(_signum: int, _frame: Any) -> None:
        logger.info("收到停止信号")
        stop_event.set()

    signal.signal(signal.SIGTERM, trigger_shutdown)
    signal.signal(signal.SIGINT, trigger_shutdown)
    logger.info(
        "飞书监听调度器启动: window=%02d:00-%02d:00 timezone=%s bot=%s chats=%s",
        config.start_hour,
        config.end_hour,
        config.timezone_name,
        config.bot_app_id,
        ",".join(sorted(config.target_chat_ids)),
    )
    return run(config, stop_event)


if __name__ == "__main__":
    sys.exit(main())
