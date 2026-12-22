"""谷歌浏览器 CDP 端口开发测试工具

功能：
1. 检测指定端口是否已有 Chrome 调试服务（无则自动启动 Chrome 并开启该端口）
2. 通过 CDP 连接 Chrome，列出标签页，导航到指定页面
3. 测试领星 UPC 管理页（可验证是否已登录）
4. 浏览器保持打开，退出时只断开连接、不关浏览器

用法：
    python scripts/chrome_cdp.py                     # 默认端口 9222，打开领星 UPC 管理页
    python scripts/chrome_cdp.py --port 9223         # 自定义端口
    python scripts/chrome_cdp.py --url https://www.baidu.com
    python scripts/chrome_cdp.py --check-only        # 仅检测端口连通性
    python scripts/chrome_cdp.py --no-nav            # 只连接，不导航
"""

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 领星调试浏览器统一使用 ~/.chrome-with-login（与外部长期登录态一致；
# 可用环境变量 LX_PROFILE_DIR 覆盖）。勿再用项目内 data/browser_profile，
# 否则两套 profile 抢同一 CDP 端口会触发 Chrome 单例自退。
PROFILE_DIR = Path(
    os.environ.get("LX_PROFILE_DIR")
    or os.path.expandvars(r"%USERPROFILE%\.chrome-with-login")
)


def find_chrome() -> str:
    """查找 Chrome 可执行文件路径"""
    candidates = [
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for cand in candidates:
        if cand and os.path.exists(cand):
            return cand
    raise FileNotFoundError("未找到谷歌浏览器，请指定 CHROME_PATH 或安装 Chrome")


def port_in_use(port: int) -> bool:
    """检测端口是否已被占用"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def is_chrome_debug_port(port: int) -> bool:
    """检测端口是否已是 Chrome DevTools 服务"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as resp:
            data = json.loads(resp.read().decode())
            return "Browser" in data and "webSocketDebuggerUrl" in data
    except Exception:
        return False


def start_chrome(port: int, profile_dir: Path = None, urls: list[str] = None) -> subprocess.Popen:
    """启动带远程调试端口的 Chrome（独立用户目录，不影响日常浏览器）

    注意：本环境（无桌面交互会话）需要 --no-sandbox --disable-gpu 等参数，
    否则 Chrome 启动后立即退出、调试端口不会生效。

    Args:
        port: CDP 调试端口
        profile_dir: 用户目录，默认 PROFILE_DIR（~/.chrome-with-login）
        urls: 启动时一并打开的 URL 列表
    """
    chrome = os.environ.get("CHROME_PATH") or find_chrome()
    profile_dir = profile_dir or PROFILE_DIR
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        chrome,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-popup-blocking",
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--start-maximized",
        "--new-window",
    ]
    if urls:
        args += list(urls)
    print(f"[启动] Chrome: {chrome}")
    print(f"[启动] 调试端口: {port} | 用户目录: {profile_dir}")
    return subprocess.Popen(args)


def wait_debug_port(port: int, timeout: int = 20) -> bool:
    """等待 Chrome 调试端口就绪"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port_in_use(port) and is_chrome_debug_port(port):
            return True
        time.sleep(0.5)
    return False


def list_pages(browser) -> None:
    """列出当前所有标签页"""
    contexts = browser.contexts
    print(f"[CDP] 连接成功，共 {len(contexts)} 个浏览器上下文")
    page_count = 0
    for ci, ctx in enumerate(contexts):
        for pi, pg in enumerate(ctx.pages):
            page_count += 1
            try:
                title, url = pg.title(), pg.url
            except Exception:
                title, url = "<读取失败>", ""
            print(f"  上下文{ci} 标签页{pi}: {title!r} | {url}")
    print(f"[CDP] 共 {page_count} 个标签页")


def main() -> int:
    parser = argparse.ArgumentParser(description="谷歌浏览器 CDP 端口开发测试工具")
    parser.add_argument("--port", type=int, default=9222, help="CDP 调试端口（默认 9222）")
    parser.add_argument("--url", default="https://huizhixin.lingxing.com/erp/upcManage",
                        help="导航目标页面")
    parser.add_argument("--check-only", action="store_true", help="仅检测端口连通性，不启动/不连接")
    parser.add_argument("--no-nav", action="store_true", help="只连接，不导航")
    parser.add_argument("--keep-open", type=int, default=0,
                        help="测试完成后保持连接秒数（0 立即断开，默认断开；不关浏览器）")
    args = parser.parse_args()

    # ── 检查模式 ──
    if args.check_only:
        if is_chrome_debug_port(args.port):
            print(f"[检查] 端口 {args.port} 已是 Chrome 调试服务 ✅")
            return 0
        print(f"[检查] 端口 {args.port} 不是 Chrome 调试服务"
              + ("（端口被占用）" if port_in_use(args.port) else "（未监听）"))
        return 1

    # ── 确保 Chrome 调试端口可用 ──
    chrome_proc = None
    if not is_chrome_debug_port(args.port):
        if port_in_use(args.port):
            print(f"[错误] 端口 {args.port} 已被其他程序占用，请换端口")
            return 1
        chrome_proc = start_chrome(args.port)
        if not wait_debug_port(args.port):
            print(f"[错误] 等待 {args.port} 端口调试服务超时")
            return 1

    print(f"[OK] Chrome 调试服务已就绪: http://127.0.0.1:{args.port}")

    # ── CDP 连接测试 ──
    cdp_url = f"http://127.0.0.1:{args.port}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(cdp_url)
            list_pages(browser)

            if not args.no_nav:
                page = browser.contexts[0].new_page()
                print(f"[导航] 打开: {args.url}")
                page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
                time.sleep(3)
                print(f"[导航] 当前: {page.title()} | {page.url}")

                # 领星 UPC 管理页登录状态检查
                if "lingxing.com" in args.url:
                    body = page.evaluate("document.body ? document.body.innerText : ''")
                    if "未使用" in body or "首页" in body:
                        print("[检查] 领星已登录 ✅（页面可见业务内容）")
                    elif "请输入账号" in body:
                        print("[检查] 未登录：请在弹出的浏览器窗口中手动登录领星，登录后脚本会继续工作")
                    else:
                        print(f"[检查] 页面内容长度={len(body)}，请人工确认状态")

            print("[完成] 测试结束，断开 CDP 连接（不关闭浏览器，可继续人工操作）")
            if args.keep_open > 0:
                print(f"[等待] 保持连接 {args.keep_open}s...")
                time.sleep(args.keep_open)
    except KeyboardInterrupt:
        print("\n[中断] 用户取消")
    except Exception as e:
        print(f"[错误] {e}")
        return 1
    finally:
        pass  # 不关浏览器、不关 chrome_proc

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
