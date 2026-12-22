# -*- coding: utf-8 -*-
"""
测试编辑商品页面：点击"图片"菜单 → 点击"本地上传"
使用 lingxing_编辑商品页面1_cleaned.json 的智能策略

用法:
    python test_edit_page_step.py
    python test_edit_page_step.py --cdp http://127.0.0.1:18800
"""
import sys
import os
import time
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils.logger import setup_logger, log_info, log_error
from browser.smart_selector import SmartSelector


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
    log_info(f"  策略数: {len(strategies)}, 最佳: {strategies[0].get('description', '')}")
    ok = SmartSelector.click(page, strategies)
    if ok:
        log_info("图片菜单点击成功")
    else:
        log_error("图片菜单点击失败")
    time.sleep(2)

    # ====== Step 1: 点击"本地上传" ======
    log_info("Step 1: 点击本地上传")
    strategies = SmartSelector.load_strategies(json_path, 1)
    log_info(f"  策略数: {len(strategies)}, 最佳: {strategies[0].get('description', '')}")
    ok = SmartSelector.click(page, strategies)
    if ok:
        log_info("本地上传点击成功")
    else:
        log_error("本地上传点击失败")
    time.sleep(2)

    # ====== 检查 ======
    file_inputs = page.locator('input[type="file"]')
    log_info(f"file input 数量: {file_inputs.count()}")
    if file_inputs.count() > 0:
        log_info("文件上传对话框已打开")
    else:
        log_info("未找到 file input")

    log_info("测试完成")
    input("\n按回车退出...")
    pw.stop()


if __name__ == "__main__":
    main()
