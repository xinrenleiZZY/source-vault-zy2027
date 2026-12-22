# -*- coding: utf-8 -*-
"""
浏览器独立启动器
职责：启动一个独立的 Chrome 浏览器实例（持久化 profile），开放 CDP 端口 18800
      供其他脚本通过 CDP 连接复用，浏览器不关闭，直到手动关闭。

使用方式:
    python browser_starter.py                    # 启动浏览器（默认端口18800）
    python browser_starter.py --port 9222        # 指定端口
    python browser_starter.py --no-cleanup       # 不清理残留进程

启动后可以在浏览器里登录系统，然后其他终端运行:
    python main.py --asin B0XXXXX --cdp-port 18800
"""
import asyncio
import sys
import os
import argparse
import subprocess
import socket

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import BROWSER_CDP_PORT, BROWSER_USER_DATA_DIR
from utils.logger import setup_logger, log_info, log_error


def check_port_in_use(port: int) -> bool:
    """检测端口是否已被占用"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        result = sock.connect_ex(('127.0.0.1', port))
        sock.close()
        return result == 0
    except Exception:
        return False


def cleanup_chrome_processes(port: int):
    """清理占用指定端口的 Chrome 进程（避免端口冲突）"""
    try:
        netstat = subprocess.run(
            ['netstat', '-ano'], capture_output=True, text=True, shell=True
        )
        pids = set()
        for line in netstat.stdout.splitlines():
            if str(port) in line and ('LISTENING' in line or 'ESTABLISHED' in line):
                parts = line.strip().split()
                if parts:
                    pid = parts[-1]
                    if pid.isdigit():
                        pids.add(pid)
        if pids:
            for pid in pids:
                subprocess.run(f'taskkill /f /pid {pid} 2>nul',
                               shell=True, capture_output=True, text=True)
            log_info(f"已终止端口 {port} 的 Chrome 进程 (PID: {', '.join(pids)})")
    except Exception:
        pass


async def start_browser(port: int = None, cleanup: bool = True):
    """
    启动独立 Chrome 浏览器，开放 CDP 端口

    参数:
        port: CDP 调试端口（默认 config.BROWSER_CDP_PORT = 18800）
        cleanup: 是否先清理占用端口的残留进程
    """
    from playwright.async_api import async_playwright

    if port is None:
        port = BROWSER_CDP_PORT

    # 检测端口是否已经被占用（有其他浏览器在运行）
    if check_port_in_use(port):
        log_info(f"端口 {port} 已有浏览器在运行，直接连接复用")
        log_info(f"CDP 地址: http://127.0.0.1:{port}")
        log_info(f"使用方式: python main.py --asin B0XXXXX --cdp-port {port}")
        return

    # 清理残留
    if cleanup:
        cleanup_chrome_processes(port)

    log_info(f"正在启动独立 Chrome 浏览器（CDP 端口: {port}）...")
    log_info(f"用户数据目录: {BROWSER_USER_DATA_DIR}")

    pw = await async_playwright().start()

    try:
        # 优先用本地已安装的 Chrome，回退到 Playwright 内置 chromium
        context = await pw.chromium.launch_persistent_context(
            user_data_dir=BROWSER_USER_DATA_DIR,
            channel="chrome",
            headless=False,
            no_viewport=True,
            locale="zh-CN",
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                f"--remote-debugging-port={port}",
            ],
        )
        log_info("使用本地 Chrome 浏览器")
    except Exception:
        log_info("本地 Chrome 不可用，回退到 Playwright 内置 Chromium")
        context = await pw.chromium.launch_persistent_context(
            user_data_dir=BROWSER_USER_DATA_DIR,
            headless=False,
            no_viewport=True,
            locale="zh-CN",
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                f"--remote-debugging-port={port}",
            ],
        )

    page = await context.new_page()
    page.set_default_timeout(30000)

    log_info("=" * 50)
    log_info(f"浏览器已启动！")
    log_info(f"CDP 调试地址: http://127.0.0.1:{port}")
    log_info(f"用户数据目录: {BROWSER_USER_DATA_DIR}")
    log_info(f"")
    log_info(f"请手动登录领星系统，然后在另一个终端运行:")
    log_info(f"  python main.py --asin B0XXXXX --cdp-port {port}")
    log_info(f"")
    log_info(f"按 Ctrl+C 关闭浏览器")
    log_info("=" * 50)

    try:
        # 保持浏览器打开（最长 10 小时）
        await asyncio.sleep(36000)
    except KeyboardInterrupt:
        log_info("收到关闭信号，正在关闭浏览器...")
    finally:
        await context.close()
        await pw.stop()
        log_info("浏览器已关闭")


def main():
    parser = argparse.ArgumentParser(description="独立浏览器启动器")
    parser.add_argument("--port", type=int, default=BROWSER_CDP_PORT,
                        help=f"CDP 调试端口（默认 {BROWSER_CDP_PORT}）")
    parser.add_argument("--no-cleanup", action="store_true",
                        help="不清理占用端口的残留进程")

    args = parser.parse_args()

    asyncio.run(start_browser(
        port=args.port,
        cleanup=not args.no_cleanup,
    ))


if __name__ == "__main__":
    setup_logger()
    main()
