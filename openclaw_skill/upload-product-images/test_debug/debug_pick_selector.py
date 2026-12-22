# -*- coding: utf-8 -*-
"""
调试工具：页面元素定位失败时，手动获取选择器

用法:
    python debug_pick_selector.py
    python debug_pick_selector.py --cdp http://127.0.0.1:18800

操作:
    1. 浏览器打开后，手动在页面上找到目标元素
    2. 把 CSS 选择器粘贴到终端
    3. 脚本会验证该选择器能否定位到元素
    4. 给出可用的 Playwright 建议代码
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp", default=None, help="CDP地址，默认 http://127.0.0.1:18800")
    args = parser.parse_args()

    cdp_url = args.cdp or "http://127.0.0.1:18800"

    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(cdp_url)
    page = browser.contexts[0].pages[0]

    print("=" * 60)
    print(f"CDP 连接成功: {cdp_url}")
    print(f"当前页面: {page.url}")
    print(f"页面标题: {page.title()}")
    print("=" * 60)
    print("")
    print("输入 CSS 选择器测试定位，输入 q 退出")
    print("示例: #advanced-input input.el-input__inner")
    print("示例: span:has-text('操作')")
    print("")

    while True:
        selector = input(">>> 输入选择器: ").strip()
        if selector.lower() in ("q", "quit", "exit"):
            break
        if not selector:
            continue

        try:
            loc = page.locator(selector)
            count = loc.count()
            visible_count = 0
            texts = []

            for i in range(count):
                try:
                    if loc.nth(i).is_visible():
                        visible_count += 1
                        texts.append(loc.nth(i).text_content() or "(空)")
                except Exception:
                    pass

            print(f"  匹配: {count} 个元素")
            print(f"  可见: {visible_count} 个")
            if texts:
                for t in texts[:5]:
                    print(f"  文本: {t[:60]!r}")
            print("")

            if count > 0:
                print("  ✅ 可用，建议使用:")
                if count == 1:
                    print(f"    page.locator('{selector}')")
                else:
                    print(f"    page.locator('{selector}').first")
                    print(f"    page.locator('{selector}').nth(1)  # 第2个")
                print("")

                # 也给出 text 建议
                if texts and texts[0]:
                    t = texts[0][:30]
                    print(f"  或按文本定位:")
                    print(f"    page.get_by_text('{t}', exact=True)")
                    print("")
            else:
                print("  ❌ 未匹配到任何元素")
                print("")

        except Exception as e:
            print(f"  ❌ 选择器错误: {e}")
            print("")

    pw.stop()
    print("退出")


if __name__ == "__main__":
    main()
