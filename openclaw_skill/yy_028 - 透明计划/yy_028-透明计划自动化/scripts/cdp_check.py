"""CDP 连通性检查（只读，安全断开）

用途：验证能否连接到紫鸟浏览器（默认 127.0.0.1:18800），并列出当前标签页。
安全承诺：仅读取页面标题/URL，不做任何操作；断开时不关闭浏览器、不关闭任何页面。

用法：
    python scripts/cdp_check.py [cdp_url]
"""

import asyncio
import sys

from playwright.async_api import async_playwright


async def main() -> int:
    cdp_url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18800"
    pw = await async_playwright().start()
    try:
        browser = await pw.chromium.connect_over_cdp(cdp_url)
    except Exception as e:
        print(f"[检查] 连接失败: {e}")
        print("[检查] 请确认紫鸟浏览器已开启 CDP 远程调试端口 18800")
        await pw.stop()
        return 1

    try:
        contexts = browser.contexts
        print(f"[检查] CDP 连接成功，共 {len(contexts)} 个浏览器上下文")
        page_count = 0
        for ci, ctx in enumerate(contexts):
            for pi, pg in enumerate(ctx.pages):
                page_count += 1
                try:
                    title = await pg.title()
                    url = pg.url
                except Exception:
                    title, url = "<读取失败>", ""
                print(f"  上下文{ci} 标签页{pi}: title={title!r} url={url}")
        print(f"[检查] 共 {page_count} 个标签页（仅查看，未做任何操作）")
    finally:
        # 安全断开：不关闭浏览器、不关闭任何页面
        await pw.stop()
        print("[检查] 已安全断开 CDP（未关闭用户浏览器）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
