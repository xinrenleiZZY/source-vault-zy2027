# -*- coding: utf-8 -*-
"""
快速探测页面上有多少个"编辑在线商品"文本，每个的标签、class、可见性

用法:
    python test_find_edit_text.py
    python test_find_edit_text.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp", default="http://127.0.0.1:18800", help="CDP地址")
    args = parser.parse_args()

    setup_logger()

    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(args.cdp)
    page = browser.contexts[0].pages[0]

    log_info(f"当前页面: {page.url}")

    # 探测所有含"编辑在线商品"文本的元素
    print("\n=== 全局 get_by_text('编辑在线商品') ===")
    all_edit = page.get_by_text("编辑在线商品", exact=True)
    count = all_edit.count()
    log_info(f"匹配数量: {count}")

    for i in range(count):
        try:
            el = all_edit.nth(i)
            tag = el.evaluate("el => el.tagName")
            cls = el.evaluate("el => el.className")
            visible = el.is_visible()
            inner = el.text_content()
            print(f"  [{i}] tag={tag}, class={cls}, visible={visible}, text={inner!r}")
        except Exception as e:
            print(f"  [{i}] error: {e}")

    # 探测 span:has-text("编辑在线商品")
    print("\n=== span:has-text('编辑在线商品') ===")
    span_edit = page.locator('span:has-text("编辑在线商品")')
    log_info(f"匹配数量: {span_edit.count()}")
    for i in range(span_edit.count()):
        try:
            el = span_edit.nth(i)
            visible = el.is_visible()
            parent = el.evaluate("el => el.parentElement ? el.parentElement.tagName : 'none'")
            print(f"  [{i}] visible={visible}, parent={parent}")
        except Exception as e:
            print(f"  [{i}] error: {e}")

    # 探测 ul.ak-table-action 下的
    print("\n=== ul.ak-table-action li span ===")
    ul_spans = page.locator('ul.ak-table-action li span')
    log_info(f"ul.ak-table-action li span 数量: {ul_spans.count()}")
    for i in range(ul_spans.count()):
        try:
            txt = ul_spans.nth(i).text_content()
            visible = ul_spans.nth(i).is_visible()
            print(f"  [{i}] visible={visible}, text={txt!r}")
        except Exception as e:
            print(f"  [{i}] error: {e}")

    # 探测操作按钮
    print("\n=== button:has-text('操作') ===")
    op_btns = page.locator('button:has-text("操作")')
    log_info(f"操作按钮数量: {op_btns.count()}")
    for i in range(op_btns.count()):
        try:
            visible = op_btns.nth(i).is_visible()
            loc = op_btns.nth(i).evaluate("el => el.closest('td, th, div')?.className || 'root'")
            print(f"  [{i}] visible={visible}, parent_class={loc}")
        except Exception as e:
            print(f"  [{i}] error: {e}")

    input("\n按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
