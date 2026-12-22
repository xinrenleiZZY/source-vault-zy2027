# -*- coding: utf-8 -*-
"""
测试：点击操作 → 编辑在线商品 → 进入编辑页面

前置条件：浏览器已登录领星，Listing 页面已搜索出 ASIN 结果表格

用法:
    python test_edit_page.py
    python test_edit_page.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error, log_warn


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

    if "listing" not in page.url:
        log_error("不在 Listing 页面！请先搜索 ASIN")
        pw.stop()
        return

    # ====== 步骤1: 点击操作 ======
    print("\n" + "=" * 60)
    print("步骤1: 点击操作按钮")
    print("=" * 60)

    op_btn = page.locator('#ak-table-list tbody button:has-text("操作")').first
    if op_btn.count() == 0:
        log_warn("表格内未找到操作按钮，尝试全局...")
        op_btn = page.locator('button:has-text("操作")').first
        if op_btn.count() == 0:
            log_error("未找到任何操作按钮")
            pw.stop()
            return

    op_btn.wait_for(state="visible", timeout=5000)
    op_btn.click()
    log_info("操作按钮已点击")
    time.sleep(1)

    # ====== 步骤2: 点击编辑在线商品 ======
    print("\n" + "=" * 60)
    print("步骤2: 点击编辑在线商品")
    print("=" * 60)

    # 下拉菜单在 body > span > ul.ak-table-action 里，不在表格 DOM 内
    edit_btn = page.locator('body > span > ul.ak-table-action li div span:has-text("编辑在线商品")').first
    if edit_btn.count() == 0:
        edit_btn = page.locator('ul.ak-table-action li span:has-text("编辑在线商品")').first
        if edit_btn.count() == 0:
            log_error("未找到编辑在线商品")
            pw.stop()
            return

    edit_btn.evaluate("el => el.click()")
    log_info("编辑在线商品已点击")

    # ====== 步骤3: 等待编辑页面 ======
    print("\n" + "=" * 60)
    print("步骤3: 等待编辑页面加载")
    print("=" * 60)

    time.sleep(5)
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except Exception:
        pass

    log_info(f"当前页面: {page.url}")

    if "editListing" in page.url:
        log_info("已进入编辑页面！")
    else:
        # 检查是否是弹窗
        dialog = page.locator('.el-dialog__wrapper, .product-add-dialog')
        if dialog.count() > 0:
            log_info("检测到弹窗模式（编辑页面在弹窗中）")
        else:
            log_warn(f"URL 不含 editListing: {page.url}")

    print("\n" + "=" * 60)
    log_info("测试完成！请检查浏览器")
    input("按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
