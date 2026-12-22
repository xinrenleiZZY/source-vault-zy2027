"""服务管理：启动 / 停止 / 守护 / 状态自检（由 *.bat 调用）。

注意：刻意用 Python 而不是 PowerShell 启动子进程——Windows PowerShell 5.1 的 `Start-Process`
在环境变量同时存在 `Path` / `PATH` 时会直接报错，曾导致守护进程反复启动失败。

外部调用（健康探针）一律带超时 + 重试（stacks/python-stdlib-sync.md §2.1、§3）。
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from app import __version__
from app.bootstrap import build_container, instance_lock_path
from app.clients.lock import LockUnavailableError, SingleInstanceLock
from app.config import ConfigError, load_settings
from app.logging_setup import LoggingConfig, configure_logging, get_logger, set_run_id
from app.utils.atomic import atomic_write_text
from app.utils.retry import RetryPolicy, call_with_retry

logger = get_logger("logistics.service")

ROOT = Path(__file__).resolve().parent.parent.parent
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
DEFAULT_PORT = 7650
STOP_FILE = ROOT / "data" / "STOP_WATCHDOG"

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000


def _python() -> Path:
    return VENV_PY if VENV_PY.exists() else Path(sys.executable)


def port_listening(port: int, *, timeout: float = 1.5) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def health_ok(port: int) -> bool:
    """健康探针：超时 + 重试（失败返回 False，不抛异常给调用方）。"""

    def probe() -> bool:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
            return bool(resp.status == 200)

    try:
        return call_with_retry(probe, policy=RetryPolicy(attempts=3, base_delay=0.3), description="健康探针")
    except Exception:
        return False


def port_owner_pids(port: int) -> list[int]:
    try:
        completed = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.SubprocessError):
        logger.warning("读取端口占用失败", exc_info=True)
        return []
    pids: list[int] = []
    for raw in completed.stdout.splitlines():
        parts = raw.split()
        if len(parts) >= 5 and parts[3].upper() == "LISTENING" and parts[1].endswith(f":{port}"):
            try:
                pid = int(parts[4])
            except ValueError:
                continue
            if pid not in pids:
                pids.append(pid)
    return pids


def local_ipv4() -> list[str]:
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(2.0)
            sock.connect(("8.8.8.8", 80))
            ips.append(sock.getsockname()[0])
    except OSError:
        logger.debug("探测默认出口网卡失败，回落到主机名解析", exc_info=True)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip not in ips and not ip.startswith("127.") and not ip.startswith("169.254."):
                ips.append(ip)
    except OSError:
        logger.debug("主机名解析失败", exc_info=True)

    def rank(ip: str) -> int:
        if ip.startswith("192.168."):
            return 0
        if ip.startswith("10."):
            return 1
        if ip.startswith("172."):
            try:
                if 16 <= int(ip.split(".")[1]) <= 31:
                    return 2
            except (IndexError, ValueError):
                pass
        return 3

    return sorted(ips, key=rank)


def spawn_watchdog(port: int) -> None:
    base = Path(sys.executable)
    pythonw = base.with_name("pythonw.exe")
    executable = pythonw if pythonw.exists() else base
    subprocess.Popen(
        [str(executable), "-m", "app.handlers.service_cli", "watch", "--port", str(port)],
        cwd=str(ROOT),
        creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )


def wait_healthy(port: int, seconds: int = 45) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        time.sleep(0.8)
        if health_ok(port):
            return True
    return False


def open_browser(port: int) -> None:
    try:
        os.startfile(f"http://localhost:{port}")
    except OSError:
        logger.debug("打开浏览器失败", exc_info=True)


def print_urls(port: int) -> None:
    logger.info("  本机   : http://localhost:%d", port)
    for ip in local_ipv4():
        logger.info("  局域网 : http://%s:%d", ip, port)


def cmd_start(args: argparse.Namespace) -> int:
    port = args.port
    if not VENV_PY.exists():
        logger.error("未找到虚拟环境：%s", VENV_PY)
        logger.error("请先执行：python -m venv .venv 且 .venv\\Scripts\\python.exe -m pip install -r requirements.lock")
        return 1

    if health_ok(port):
        logger.info("服务已经在运行：http://localhost:%d", port)
        print_urls(port)
        if args.open_browser:
            open_browser(port)
        return 0

    STOP_FILE.unlink(missing_ok=True)
    logger.info("正在后台启动守护进程（端口 %d）...", port)
    spawn_watchdog(port)

    if wait_healthy(port):
        logger.info("启动成功（版本 %s）", __version__)
        print_urls(port)
        logger.info("服务由守护进程托管：进程异常退出会自动重启；停止请双击 stop.bat")
        if args.open_browser:
            open_browser(port)
        return 0

    logger.error("启动超时，请查看 data\\logs\\server.log 与 watchdog.log")
    return 1


def cmd_watch(args: argparse.Namespace) -> int:
    port = args.port
    logger.info("守护进程启动（端口 %d，项目目录 %s）", port, ROOT)
    while True:
        if STOP_FILE.exists():
            STOP_FILE.unlink(missing_ok=True)
            logger.info("收到停止信号，守护进程退出")
            return 0

        if port_listening(port):
            time.sleep(10)
            continue

        logger.info("启动服务：python -m app.handlers.cli serve --port %d", port)
        exit_code = -1
        try:
            process = subprocess.Popen(
                [str(_python()), "-m", "app.handlers.cli", "serve", "--port", str(port)],
                cwd=str(ROOT),
            )
            exit_code = process.wait()
        except OSError as exc:
            logger.error("启动服务失败：%s", exc, exc_info=True)

        logger.warning("服务已退出（退出码 %s），%d 秒后自动重启", exit_code, args.restart_delay)
        time.sleep(args.restart_delay)


def cmd_stop(args: argparse.Namespace) -> int:
    port = args.port
    atomic_write_text(STOP_FILE, "stop\n")
    time.sleep(2)
    pids = port_owner_pids(port)
    for pid in pids:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"], capture_output=True, check=False
        )
    time.sleep(1)
    if port_listening(port):
        logger.error("端口 %d 仍在监听，未能完全停止，请稍后重试", port)
        return 1
    logger.info("物流追踪实时库已停止（结束进程 %d 个，端口 %d 已释放）", len(pids), port)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    port = args.port
    try:
        settings = load_settings(require_tokens=False)
    except ConfigError as exc:
        logger.error("配置错误：%s", exc)
        return 2

    logger.info("===== 物流追踪实时库 状态自检（v%s）=====", __version__)
    logger.info("时间     : %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("项目目录 : %s", ROOT)
    logger.info("监听端口 : %d", port)
    logger.info("数据库   : %s", settings.database_public_name)
    logger.info(
        "鉴权模式 : %s",
        "token（需令牌）" if settings.auth_mode == "token" else "open（临时开放，同网段可读写）",
    )

    listening = port_listening(port)
    logger.info("端口状态 : %s", "正在监听（服务进程存在）" if listening else "没有监听（服务未运行）")
    if listening:
        pids = port_owner_pids(port)
        if pids:
            logger.info("服务PID  : %s", ", ".join(str(pid) for pid in pids))

    healthy = health_ok(port)
    logger.info("健康检查 : %s", "正常（/healthz 返回 200）" if healthy else "异常")

    try:
        container = build_container(settings, prepare=False)
        counts = container.repository.counts()
        summary = container.records.summary()
        logger.info("----- 数据概览 -----")
        logger.info("物流表历史行数  : %d", counts.total_file_rows)
        logger.info("当前货件记录数  : %d", counts.total_records)
        logger.info("有到港/到货时间 : %d", counts.records_with_eta)
        logger.info("ASIN 数量       : %d", counts.distinct_asins)
        logger.info("到货时间规则    : 预计到港时间 + %d 天", settings.arrival_offset_days)
        logger.info("结构版本        : %s", summary.schema_version)
        if summary.last_import:
            logger.info(
                "最近一次导入    : %s（%s）",
                summary.last_import.finished_at,
                summary.last_import.status,
            )
        logger.info("最近一次推送    : %s", summary.last_push.received_at if summary.last_push else "暂无")
    except Exception as exc:
        logger.error("读取数据概览失败：%s", exc, exc_info=True)

    probe = SingleInstanceLock(instance_lock_path(settings.db_path))
    try:
        probe.acquire()
        probe.release()
        logger.info("单实例锁        : 空闲")
    except LockUnavailableError:
        logger.info("单实例锁        : 被占用（服务正在运行）")

    logger.info("----- 访问地址 -----")
    print_urls(port)
    return 0 if healthy else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="物流追踪实时库 服务管理")
    parser.add_argument("command", choices=["start", "stop", "status", "watch"])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--restart-delay", type=int, default=5, help="服务退出后多少秒重启（watch 用）")
    parser.add_argument("--quiet", action="store_true", help="安静模式（开机自启用）")
    parser.add_argument("--open-browser", action="store_true", help="启动成功后打开浏览器")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "watch":
        configure_logging(
            LoggingConfig(
                level="INFO",
                log_dir=ROOT / "data" / "logs",
                max_bytes=2 * 1024 * 1024,
                backup_count=3,
                file_name="watchdog.log",
            )
        )
    else:
        configure_logging(LoggingConfig(level="INFO", to_file=False))
    set_run_id()
    handlers = {
        "start": cmd_start,
        "stop": cmd_stop,
        "status": cmd_status,
        "watch": cmd_watch,
    }
    return int(handlers[args.command](args))


if __name__ == "__main__":  # pragma: no cover - 由 .bat 调用
    raise SystemExit(main())


__all__ = ["main"]
