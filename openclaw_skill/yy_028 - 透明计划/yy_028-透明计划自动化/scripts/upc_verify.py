"""UPC 配对结果回读验证（只读）

连接浏览器 CDP（自动启动 Chrome 或连已有端口），调用领星 getList 接口
按 UPC 精确查询，验证备注是否等于对应 ASIN。

用法：
    python scripts/upc_verify.py
    python scripts/upc_verify.py --upcs 730198720076=B0FR99SCSP,730198720069=B0GXVTYSKJ
    python scripts/upc_verify.py --port 9222
    python scripts/upc_verify.py --port 18800     # 紫鸟浏览器
"""

import argparse
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from api.lingxing_web import LingxingWebAPI

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE_DIR = PROJECT_ROOT / "data" / "chrome_profile"

DEFAULT_PAIRS = [
    ("730198720076", "B0FR99SCSP"),
    ("730198720069", "B0GXVTYSKJ"),
]


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def is_chrome_debug_port(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as resp:
            data = json.loads(resp.read().decode())
            return "webSocketDebuggerUrl" in data
    except Exception:
        return False


def start_chrome(port: int):
    """启动带调试端口的 Chrome"""
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    chrome = os.environ.get("CHROME_PATH") or next((c for c in candidates if os.path.exists(c)), None)
    if not chrome:
        raise FileNotFoundError("未找到谷歌浏览器")
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([
        chrome,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={PROFILE_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--new-window",
    ])


async def verify_upc(page, upc: str, expect_asin: str) -> bool:
    """按 UPC 精确查询并验证备注"""
    api = LingxingWebAPI(page)
    # 用 search_code 精确搜索
    data = await api.get_upc_list(offset=0, length=20, search_code=upc)
    items = api._extract_items(data)
    target = next((i for i in items if i.get("commodity_code") == upc), None)

    if not target:
        print(f"[{upc}] ❌ 接口未查到该 UPC")
        return False

    remark = str(target.get("remark") or "").strip()
    status = target.get("is_used_desc")
    match = remark == expect_asin
    print(f"[{upc}] 备注={remark!r} 状态={status} 期望={expect_asin} -> {'✅ 配对成功' if match else '❌ 不匹配'}")
    return match


async def main() -> int:
    parser = argparse.ArgumentParser(description="UPC 配对结果回读验证")
    parser.add_argument("--port", type=int, default=9335, help="浏览器调试端口（默认 9335；紫鸟用 18800）")
    parser.add_argument("--upcs", type=str, default="",
                        help="UPC=ASIN 对，逗号分隔，如 730198720076=B0FR99SCSP,730198720069=B0GXVTYSKJ")
    args = parser.parse_args()

    pairs = []
    if args.upcs:
        for pair in args.upcs.split(","):
            if "=" in pair:
                upc, asin = pair.split("=", 1)
                pairs.append((upc.strip(), asin.strip()))
    if not pairs:
        pairs = DEFAULT_PAIRS

    # 确保调试端口可用
    chrome_proc = None
    if not is_chrome_debug_port(args.port):
        if port_in_use(args.port):
            print(f"[错误] 端口 {args.port} 被占用但不是调试服务")
            return 1
        print(f"[启动] Chrome 调试端口 {args.port}...")
        chrome_proc = start_chrome(args.port)
        deadline = time.time() + 25
        while time.time() < deadline:
            if is_chrome_debug_port(args.port):
                break
            time.sleep(0.5)
        if not is_chrome_debug_port(args.port):
            print("[错误] Chrome 调试端口启动超时")
            return 1

    cdp_url = f"http://127.0.0.1:{args.port}"
    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(cdp_url)
        page = await browser.contexts[0].new_page()

        # 打开领星 UPC 管理页，确保会话可用
        print("[导航] 打开领星 UPC 管理页...")
        await page.goto("https://huizhixin.lingxing.com/erp/upcManage",
                        wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)

        # 检查登录状态
        body = await page.evaluate("document.body ? document.body.innerText : ''")
        if "请输入账号" in body or len(body) < 50:
            print("[提示] 当前 Chrome 未登录领星。请在弹出的浏览器窗口手动登录领星后，")
            print("       再运行本脚本（脚本会再次读取会话）。")
            return 2

        print(f"[验证] 共 {len(pairs)} 个 UPC 待验证\n")
        results = []
        for upc, asin in pairs:
            ok = await verify_upc(page, upc, asin)
            results.append(ok)
            await asyncio.sleep(0.5)

        total_ok = sum(results)
        print(f"\n{'='*50}")
        print(f"验证结果: {total_ok}/{len(pairs)} 成功")
        print("=" * 50)
        await page.close()
        return 0 if total_ok == len(pairs) else 1
    finally:
        await pw.stop()
        print("[关闭] 已断开 CDP（未关闭浏览器）")


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
