"""修复方案验证：通过 CDP 连接已有浏览器（而非启动新浏览器）

方案：
1. 先查找系统已开启调试端口的浏览器（Chrome/Edge/紫鸟）
2. 若没有，给出提示由用户在桌面手动启动浏览器并开启调试端口
3. 连接成功后在浏览器打开领星 UPC 管理页（供登录）
"""
import asyncio
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright
from api.lingxing_web import LingxingWebAPI


def scan_debug_ports() -> list:
    """扫描常见调试端口，返回可用的浏览器调试端口列表"""
    ports = [18800, 9222, 9223, 9229, 9335, 9515, 33532, 9510, 9520]
    results = []
    for port in ports:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
                data = json.loads(r.read().decode())
                results.append({
                    "port": port,
                    "browser": data.get("Browser", "?"),
                    "version": data.get("Protocol-Version", "?"),
                })
        except Exception:
            continue
    return results


async def connect_and_open(browser_url: str, target_url: str) -> int:
    """连接浏览器并在新标签页打开目标页面"""
    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(browser_url)
        contexts = browser.contexts
        if not contexts:
            print("[错误] 浏览器没有可用上下文")
            return 1
        page = await contexts[0].new_page()
        print(f"[打开] 新标签页: {target_url}")
        await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)
        print(f"[当前] {page.title()} | {page.url}")
        print("[完成] 已在浏览器中打开目标页面（请手动登录）")
        return 0
    finally:
        await pw.stop()


async def main() -> int:
    # 目标页面
    target_url = "https://huizhixin.lingxing.com/erp/upcManage"

    # 1. 扫描已有调试端口
    found = scan_debug_ports()
    if found:
        print("[扫描] 发现可用调试端口：")
        for item in found:
            print(f"  端口 {item['port']}: {item['browser']}")
        print()
        # 优先 18800（紫鸟），否则第一个
        port = next((f["port"] for f in found if f["port"] == 18800), found[0]["port"])
        print(f"[连接] 使用端口 {port}")
        return await connect_and_open(f"http://127.0.0.1:{port}", target_url)

    # 2. 没有现成的，提示用户手动启动
    print("[扫描] 未发现已开启调试端口的浏览器")
    print()
    print("请先双击运行项目根目录的「启动浏览器调试.bat」")
    print("（会在你的桌面打开 Edge/Chrome 并开启调试端口 9222，自动访问领星 UPC 管理页）")
    print()
    print("或者手动启动带调试端口的浏览器：")
    print("  方法A（推荐）— 用紫鸟浏览器：")
    print("    打开紫鸟浏览器 → 设置 → 开启远程调试端口 18800")
    print()
    print("  方法B — 用 Edge/Chrome 命令行：")
    print("    Edge:   \"C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe\" --remote-debugging-port=9222")
    print("    Chrome: 如果本机 Chrome 正常：")
    print("           \"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe\" --remote-debugging-port=9222")
    print()
    print("浏览器打开后重新运行本脚本即可自动连接。")
    return 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
