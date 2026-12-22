# -*- coding: utf-8 -*-
"""
测试编辑商品页面：图片菜单 → 本地上传 → 输入路径 → 回车上传

用法:
    python test_edit_page_step.py
    python test_edit_page_step.py --paths "C:\a\1.jpg" "C:\a\2.jpg" "C:\a\3.jpg"
"""
import sys
import os
import time
import argparse

import pyautogui


def _close_system_dialog():
    """先点 Chrome 窗口获取焦点，再 ESC 关系统弹窗"""
    # 点击屏幕左上区域（Chrome 窗口激活后焦点自动回来）
    pyautogui.moveTo(960, 400, duration=0.1)
    time.sleep(0.1)
    pyautogui.click()
    time.sleep(0.2)
    pyautogui.press("escape")
    time.sleep(0.3)


sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error, log_warn
from browser.smart_selector import SmartSelector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdp", default="http://127.0.0.1:18800", help="CDP地址")
    parser.add_argument("--paths", nargs="*", default=None,
                        help='图片路径列表，如 --paths "C:\\a\\1.jpg" "C:\\a\\2.jpg"')
    args = parser.parse_args()

    setup_logger()

    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(args.cdp)

    # 遍历所有 context 和 page，找到 editListing 页面
    page = None
    for ctx in browser.contexts:
        for p in ctx.pages:
            if "editListing" in p.url:
                page = p
                break
        if page:
            break

    if page is None:
        log_error("未找到 editListing 页面！请先点击「编辑在线商品」进入编辑页面")
        log_info("当前所有页面:")
        for ctx in browser.contexts:
            for p in ctx.pages:
                log_info(f"  {p.url[:100]}")
        pw.stop()
        return

    log_info(f"找到编辑页面: {page.url}")
    json_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "docs", "cleaned", "lingxing_编辑商品页面1_cleaned.json"
    )

    if not os.path.exists(json_path):
        log_error(f"JSON 不存在: {json_path}")
        pw.stop()
        return

    # ====== Step 0: 点击"图片"菜单 ======
    log_info("Step 0: 点击图片菜单")
    strategies = SmartSelector.load_strategies(json_path, 0)
    log_info(f"  最佳策略: {strategies[0].get('value', strategies[0])}")
    ok = SmartSelector.click(page, strategies)
    log_info("  结果: " + ("成功" if ok else "失败"))
    time.sleep(2)

    # ====== Step 1: 点击"本地上传" ======
    log_info("Step 1: 点击本地上传")
    strategies = SmartSelector.load_strategies(json_path, 1)
    log_info(f"  最佳策略: {strategies[0].get('value', strategies[0])}")
    ok = SmartSelector.click(page, strategies)
    log_info("  结果: " + ("成功" if ok else "失败"))
    time.sleep(2)

    if args.paths:
        filepaths = args.paths
    else:
        filepaths = ["主图.jpg", "1.jpg", "2.jpg", "3.jpg", "4.jpg", "5.jpg", "6.jpg"]
        log_info(f"  mock 路径: {filepaths}")

    # ====== Step 2: 逐张上传图片 ======
    log_info(f"Step 2: 逐张上传 {len(filepaths)} 张图片")

    for idx, fp in enumerate(filepaths, 1):
        log_info(f"  [{idx}/{len(filepaths)}] 上传: {fp}")

        # 直接 set_input_files，不点击按钮
        fi = page.locator('input[type="file"]').first
        if fi.count() > 0:
            fi.set_input_files(fp)
            log_info(f"    文件已设置")
        time.sleep(0.5)

        page.keyboard.press("Enter")
        log_info(f"    回车确认")
        time.sleep(1.5)

    log_info("  7 张上传完成")

    # ====== Step 3: 关闭系统弹窗 ======
    log_info("Step 3: 关闭系统文件对话框")
    _close_system_dialog()
    log_info("  弹窗已关闭")
    input("\n按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
