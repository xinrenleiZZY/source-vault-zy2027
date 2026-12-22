"""UPC 数据检查（只读）：连接紫鸟 18800，调用领星 UPC getList 打印前 N 条

安全承诺：仅发起只读 GET 请求，不做任何修改；断开时不关闭用户浏览器。

用法：
    python scripts/upc_check.py [cdp_url]
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright.async_api import async_playwright

from api.lingxing_web import LingxingWebAPI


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
        if not contexts or not contexts[0].pages:
            print("[检查] 浏览器没有可用标签页")
            return 1
        page = contexts[0].pages[0]

        api = LingxingWebAPI(page)
        data = await api.get_upc_list(offset=0, length=20)
        items = api._extract_items(data)
        print(f"[UPC] 接口返回 code={data.get('code')}, 本页 {len(items)} 条")
        for it in items[:10]:
            print(f"   {it.get('commodity_code')} | {it.get('is_used_desc')} | remark={it.get('remark')!r}")

        upc = await api.select_first_unused_upc(max_items=500)
        print(f"[UPC] 第一个'未使用且备注空白'的 UPC: {upc}")
    finally:
        await pw.stop()
        print("[检查] 已安全断开 CDP（未关闭用户浏览器）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
