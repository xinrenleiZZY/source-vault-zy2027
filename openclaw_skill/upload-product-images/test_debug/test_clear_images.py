# -*- coding: utf-8 -*-
"""
测试编辑商品页面：清空图片

流程：
  1. 找到 editListing 页面
  2. 点击"清空图片"按钮
  3. 点击确认删除按钮

用法:
    python test_clear_images.py
    python test_clear_images.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error, log_warn


# 清空图片按钮
CLEAR_BTN_JS = (
    'document.querySelector("#root-app > div > div.content > '
    'div.ak-new-form-page.new-draft-page > section > form > div > '
    'div:nth-child(3) > div > div.draft-picture-wrapper > div > '
    'div.upload-button-wrapper > button:nth-child(4)")'
)
CLEAR_BTN_XPATH = (
    '//*[@id="root-app"]/div/div[1]/div[2]/section/form/div/'
    'div[3]/div/div[2]/div/div[1]/button[4]'
)

# 确认删除按钮
CONFIRM_BTN_JS = (
    'document.querySelector("#ak-confirm > div > '
    'div.el-dialog__footer > span > '
    'button.el-button.el-button--danger.el-button--small.is-round")'
)
CONFIRM_BTN_XPATH = (
    '//*[@id="ak-confirm"]/div/div[3]/span/button[2]'
)


def find_edit_page(browser):
    """在所有 context 和 page 中找到 editListing 页面"""
    for ctx in browser.contexts:
        for p in ctx.pages:
            if "editListing" in p.url:
                return p
    return None


def click_clear_button(page) -> bool:
    """点击清空图片按钮"""
    log_info("Step 1: 点击清空图片按钮")
    btn = page.locator(CLEAR_BTN_XPATH).first
    if btn.count() == 0:
        # 回退：用 text 匹配
        log_warn("  XPATH 未找到，尝试 text 匹配...")
        btn = page.locator('button:has-text("清空")').first
    if btn.count() == 0:
        log_error("  未找到清空图片按钮")
        return False

    log_info(f"  找到按钮: {btn.inner_text()}")
    btn.click()
    time.sleep(1)
    return True


def click_confirm_button(page) -> bool:
    """点击确认删除按钮"""
    log_info("Step 2: 点击确认删除")
    btn = page.locator(CONFIRM_BTN_XPATH).first
    if btn.count() == 0:
        # 回退：用 text 匹配
        log_warn("  XPATH 未找到，尝试 text 匹配...")
        btn = page.locator('button.el-button--danger:has-text("删除")').first
    if btn.count() == 0:
        log_error("  未找到确认删除按钮")
        return False

    log_info(f"  找到按钮: {btn.inner_text()}")
    btn.click()
    time.sleep(1)
    return True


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

    # Step 1: 点击清空图片
    if not click_clear_button(page):
        pw.stop()
        return

    # Step 2: 点击确认删除
    if not click_confirm_button(page):
        pw.stop()
        return

    log_info("清空图片完成！")
    input("\n按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
