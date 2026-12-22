# -*- coding: utf-8 -*-
"""
调试：测试站点选择器的每一步操作
单独运行，不依赖其他模块

用法:
    python debug_station.py
    python debug_station.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import LINGXING_LISTING_URL, BROWSER_CDP_PORT
from utils.logger import setup_logger, log_info, log_error, log_warn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp", default=None, help="CDP地址")
    args = parser.parse_args()

    setup_logger()
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()

    if args.cdp:
        browser = pw.chromium.connect_over_cdp(args.cdp)
        page = browser.contexts[0].pages[0]
        log_info(f"CDP连接成功，当前页面: {page.url}")
    else:
        browser = pw.chromium.launch(headless=False)
        page = browser.new_page()
        page.set_default_timeout(30000)

    try:
        # 先去listing页面
        log_info("第一步: 跳转到Listing页面...")
        page.goto(LINGXING_LISTING_URL, wait_until="commit", timeout=45000)
        time.sleep(3)
        log_info(f"当前URL: {page.url}")

        # 检测是否登录
        if "login" in page.url.lower():
            log_error("未登录，请先登录")
            return

        # ====== 测试站点选择器 ======
        log_info("\n第二步: 测试站点选择器...")

        # 1. 点击级联选择器
        cascader_selector = '#listing-wrapper div.el-cascader__tags'
        cascader = page.locator(cascader_selector).first
        log_info(f"级联选择器元素数: {cascader.count()}")
        if cascader.count() > 0:
            cascader.wait_for(state="visible", timeout=5000)
            cascader.click()
            log_info("已点击级联选择器")
            time.sleep(2)
        else:
            log_error("未找到级联选择器")
            return

        # 2. 检查下拉面板是否出现
        dropdown = page.locator('.el-cascader__dropdown')
        log_info(f"下拉面板存在: {dropdown.count() > 0}, 可见: {dropdown.first.is_visible() if dropdown.count() > 0 else False}")

        # 3. 搜索输入框
        search = page.locator('input.el-cascader__search-input')
        log_info(f"搜索框元素数: {search.count()}")
        if search.count() > 0:
            search.first.click()
            search.first.fill("美国")
            log_info("已输入: 美国")
            time.sleep(2)
        else:
            log_error("未找到搜索输入框")

        # 4. 查看下拉选项
        items = page.locator('.el-cascader__dropdown .item-container, .el-cascader__dropdown li')
        log_info(f"选项元素数: {items.count()}")
        for i in range(items.count()):
            txt = items.nth(i).text_content()
            visible = items.nth(i).is_visible()
            log_info(f"  选项[{i}]: text={txt!r}, visible={visible}")

        # 5. 点击第一个选项
        if items.count() > 0:
            target = items.first
            log_info(f"点击选项: {target.text_content()!r}")
            try:
                target.click()
                log_info("点击成功")
                time.sleep(1)
            except Exception as e:
                log_error(f"点击失败: {e}")
                try:
                    target.evaluate("el => el.click()")
                    log_info("JS点击成功")
                    time.sleep(1)
                except Exception as e2:
                    log_error(f"JS点击也失败: {e2}")

        # 6. 点击确定
        confirm = page.locator('button:has-text("确定")')
        log_info(f"确定按钮元素数: {confirm.count()}")
        if confirm.count() > 0:
            confirm.first.click()
            log_info("已点击确定")
            time.sleep(1)

        log_info("\n测试完成")
        input("按回车退出...")

    finally:
        if not args.cdp:
            browser.close()
            pw.stop()


if __name__ == "__main__":
    main()
