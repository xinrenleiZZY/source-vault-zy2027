# -*- coding: utf-8 -*-
"""
测试编辑商品页面：发布按钮

流程：
  1. 找到 editListing 页面
  2. 点击发布按钮（实际触发）
  3. 等待弹窗 → 检测二次确认发布按钮（模拟，不实际点击）

用法:
    python test_publish_btn.py
    python test_publish_btn.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error, log_warn


# 发布按钮
PUBLISH_BTN_XPATH = '//*[@id="root-app"]/div/div[2]/div/button[3]'
PUBLISH_BTN_JS = (
    'document.querySelector("#root-app > div > div.page-footer.ak-width-100p '
    '> div > button.el-button.el-button--primary.el-button--small.is-round")'
)

# 弹窗中的二次确认发布按钮
CONFIRM_BTN_XPATH = '//*[@id="root-app"]/div/div[3]/div/div[3]/span/div/button[2]'
CONFIRM_BTN_JS = (
    'document.querySelector("#root-app > div > div.el-dialog__wrapper.product-add-dialog '
    '> div > div.el-dialog__footer > span > div > '
    'button.el-button.el-button--primary.el-button--small.is-round")'
)


def find_edit_page(browser):
    """在所有 context 和 page 中找到 editListing 页面"""
    for ctx in browser.contexts:
        for p in ctx.pages:
            if "editListing" in p.url:
                return p
    return None


def click_publish(page) -> bool:
    """
    Step 1: 点击发布按钮（实际触发）
    """
    log_info("=" * 40)
    log_info("Step 1: 点击发布按钮（实际触发）")
    log_info("=" * 40)

    btn = page.locator(PUBLISH_BTN_XPATH).first
    if btn.count() == 0:
        btn = page.locator('button.el-button--primary:has-text("发布")').first
    if btn.count() == 0:
        log_error("未找到发布按钮")
        return False

    text = btn.inner_text()
    box = btn.bounding_box()
    visible = btn.is_visible()

    log_info(f"  文本: {text}")
    log_info(f"  可见: {visible}")
    if box:
        log_info(f"  位置: x={box['x']:.0f}, y={box['y']:.0f}, w={box['width']:.0f}, h={box['height']:.0f}")
    log_info("  >>> 实际点击发布按钮")
    btn.click()
    log_info("  已点击")
    return True


def wait_and_check_confirm(page) -> bool:
    """
    Step 2: 等待弹窗出现，检测二次确认发布按钮（模拟，不点击）
    """
    log_info("=" * 40)
    log_info("Step 2: 等待弹窗 → 检测二次确认发布按钮")
    log_info("=" * 40)

    # 等待弹窗出现，最多等 5 秒
    for i in range(10):
        btn = page.locator(CONFIRM_BTN_XPATH).first
        if btn.count() == 0:
            btn = page.locator('.el-dialog__wrapper button.el-button--primary:has-text("发布")').first
        if btn.count() > 0 and btn.is_visible():
            text = btn.inner_text()
            box = btn.bounding_box()
            log_info(f"  文本: {text}")
            log_info(f"  可见: True")
            if box:
                log_info(f"  位置: x={box['x']:.0f}, y={box['y']:.0f}, w={box['width']:.0f}, h={box['height']:.0f}")
            log_info("  >>> 模拟点击（未实际触发）")
            try:
                btn.highlight()
            except Exception:
                pass
            return True
        time.sleep(0.5)

    log_warn("弹窗中的二次确认发布按钮未出现（超时 5 秒）")
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp", default="http://127.0.0.1:18800", help="CDP地址")
    args = parser.parse_args()

    setup_logger()

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(args.cdp)

    page = find_edit_page(browser)
    if page is None:
        log_error("未找到 editListing 页面！请先进入编辑商品页面")
        log_info("当前所有页面:")
        for ctx in browser.contexts:
            for p in ctx.pages:
                log_info(f"  {p.url[:120]}")
        pw.stop()
        return

    log_info(f"找到编辑页面: {page.url}")

    # Step 1: 实际点击发布按钮
    if not click_publish(page):
        pw.stop()
        return

    time.sleep(1)

    # Step 2: 等待弹窗，检测二次确认按钮（模拟）
    wait_and_check_confirm(page)

    log_info("\n测试完成！")
    input("\n按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
