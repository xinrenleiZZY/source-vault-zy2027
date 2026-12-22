# -*- coding: utf-8 -*-
"""
快速测试全选复选框能否点击
用法:
    python test_checkbox.py
    python test_checkbox.py --cdp http://127.0.0.1:18800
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

    # 一条语句直接点击 title="全选/取消" 的 span.vxe-cell--checkbox
    log_info("直接点击 title='全选/取消' 的 span...")
    try:
        page.locator('span.vxe-cell--checkbox[title="全选/取消"]').first.click()
        log_info("点击成功")
    except Exception as e:
        log_error(f"Playwright click 失败: {e}，尝试 JS 注入...")
        page.evaluate("""
            () => {
                const el = document.querySelector('span.vxe-cell--checkbox[title="全选/取消"]');
                if (el) el.click();
            }
        """)
        log_info("JS 点击已执行")
    time.sleep(1)

    # 检查勾选状态
    checked = page.locator("span.vxe-checkbox--checked-icon")
    unchecked = page.locator("span.vxe-checkbox--unchecked-icon")
    log_info(f"checked 图标: {checked.count()}, unchecked 图标: {unchecked.count()}")

    if checked.count() > 0:
        log_info("全选成功！框已勾选")
    else:
        log_warn("未检测到已勾选状态")

    input("\n按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
