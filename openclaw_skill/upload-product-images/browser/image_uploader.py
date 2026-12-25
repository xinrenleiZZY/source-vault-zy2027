# -*- coding: utf-8 -*-
"""
领星编辑商品页面 - 图片上传模块

流程：
  1. 点击"图片"菜单
  2. 点击"本地上传"
  3. 逐张 set_input_files → 回车上传
  4. 关闭系统文件对话框
  5. 检测发布按钮（模拟，不点击）
"""
import os
import time
import pyautogui

from utils.logger import log_info, log_error, log_warn


def _close_system_dialog():
    """尝试关闭系统文件弹窗；无人值守/无交互桌面时跳过，不影响后续发布"""
    try:
        if pyautogui.position() == (0, 0):
            log_warn("  当前会话无可交互桌面，跳过关闭系统弹窗")
            return
        pyautogui.FAILSAFE = False
        pyautogui.moveTo(960, 400, duration=0.1)
        time.sleep(0.1)
        pyautogui.click()
        time.sleep(0.2)
        pyautogui.press("escape")
        time.sleep(0.3)
    except Exception as e:
        log_warn(f"  关闭系统弹窗失败（跳过，不影响发布）: {e}")


class EditPageUploader:
    """
    编辑商品页面上传模块
    直接导航到编辑页面后使用
    """

    SELECTORS = {
        "file_input": 'input[type="file"]',
        "publish_btn": '#listing-wrapper button.el-button--primary:has-text("发布")',
    }

    # cleaned JSON 路径
    _JSON_PATH = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "docs", "cleaned", "lingxing_编辑商品页面1_cleaned.json"
    )

    def __init__(self, page):
        self.page = page

    # ========== 图片菜单 + 本地上传 ==========

    def click_image_menu(self) -> bool:
        """Step 0: 点击『图片』菜单"""
        from browser.smart_selector import SmartSelector
        log_info("Step 0: 点击图片菜单")
        if not os.path.exists(self._JSON_PATH):
            log_error(f"JSON 文件不存在: {self._JSON_PATH}")
            return False

        strategies = SmartSelector.load_strategies(self._JSON_PATH, 0)
        ok = SmartSelector.click(self.page, strategies)
        log_info("  结果: " + ("成功" if ok else "失败"))
        time.sleep(2)
        return ok

    def click_local_upload(self) -> bool:
        """Step 1: 点击『本地上传』"""
        from browser.smart_selector import SmartSelector
        log_info("Step 1: 点击本地上传")
        if not os.path.exists(self._JSON_PATH):
            log_error(f"JSON 文件不存在: {self._JSON_PATH}")
            return False

        strategies = SmartSelector.load_strategies(self._JSON_PATH, 1)
        ok = SmartSelector.click(self.page, strategies)
        log_info("  结果: " + ("成功" if ok else "失败"))
        time.sleep(1.5)
        return ok

    # ========== 清空图片 ==========

    # 清空图片按钮
    CLEAR_BTN_XPATH = (
        '//*[@id="root-app"]/div/div[1]/div[2]/section/form/div/'
        'div[3]/div/div[2]/div/div[1]/button[4]'
    )
    # 确认删除按钮
    CONFIRM_BTN_XPATH = '//*[@id="ak-confirm"]/div/div[3]/span/button[2]'

    def clear_images(self) -> bool:
        """清空已有图片：点击清空图片 → 确认删除"""
        log_info("清空已有图片...")

        # Step 1: 点击清空图片按钮
        btn = self.page.locator(self.CLEAR_BTN_XPATH).first
        if btn.count() == 0:
            btn = self.page.locator('button:has-text("清空")').first
        if btn.count() == 0:
            log_warn("  未找到清空图片按钮，跳过")
            return False

        log_info("  点击清空图片...")
        btn.click()
        time.sleep(1)

        # Step 2: 点击确认删除
        confirm = self.page.locator(self.CONFIRM_BTN_XPATH).first
        if confirm.count() == 0:
            confirm = self.page.locator('button.el-button--danger:has-text("删除")').first
        if confirm.count() == 0:
            log_warn("  未找到确认删除按钮，跳过")
            return False

        log_info("  确认删除...")
        confirm.click()
        time.sleep(1.5)
        log_info("  清空完成")
        return True

    # ========== 图片上传 ==========

    def upload_all(self, positions: dict) -> bool:
        """
        上传 7 张图片
        positions = {1: "path1", 2: "path2", ...}
        """
        log_info(f"上传 {len(positions)} 张图片...")

        for slot in range(1, 8):
            fp = positions.get(slot)
            if not fp or not os.path.exists(fp):
                log_error(f"  位置 {slot} 文件不存在: {fp}")
                return False

            log_info(f"  [{slot}/7] {os.path.basename(fp)}")

            fi = self.page.locator(self.SELECTORS["file_input"]).first
            if fi.count() > 0:
                fi.set_input_files(fp)
            time.sleep(0.5)

            self.page.keyboard.press("Enter")
            time.sleep(1.5)

        # 全部完成后尝试关闭系统弹窗（无交互桌面时自动跳过）
        _close_system_dialog()
        log_info("  上传完成")
        return True

    # ========== 发布 ==========

    # 发布按钮
    PUBLISH_BTN_XPATH = '//*[@id="root-app"]/div/div[2]/div/button[3]'
    # 弹窗中的二次确认发布按钮
    PUBLISH_CONFIRM_XPATH = '//*[@id="root-app"]/div/div[3]/div/div[3]/span/div/button[2]'

    def click_publish(self) -> bool:
        """点击发布按钮（实际触发）"""
        log_info("点击发布按钮...")
        btn = self.page.locator(self.PUBLISH_BTN_XPATH).first
        if btn.count() == 0:
            btn = self.page.locator('button.el-button--primary:has-text("发布")').first
        if btn.count() == 0 or not btn.is_visible():
            log_error("未找到发布按钮")
            return False
        btn.click()
        log_info("  已点击发布")
        time.sleep(1.5)
        return True

    def click_confirm_publish(self) -> bool:
        """等待弹窗出现 → 点击二次确认发布按钮（实际触发）"""
        log_info("等待确认弹窗...")
        for _ in range(10):
            btn = self.page.locator(self.PUBLISH_CONFIRM_XPATH).first
            if btn.count() == 0:
                btn = self.page.locator('.el-dialog__wrapper button.el-button--primary:has-text("发布")').first
            if btn.count() > 0 and btn.is_visible():
                btn.click()
                log_info("  已点击确认发布")
                time.sleep(2)
                return True
            time.sleep(0.5)
        log_error("确认发布按钮未出现（超时 5 秒）")
        return False

    def check_publish_btn(self) -> bool:
        """检测发布按钮（只输出，不点击）"""
        btn = self.page.locator(self.PUBLISH_BTN_XPATH).first
        if btn.count() == 0:
            btn = self.page.locator('button.el-button--primary:has-text("发布")').first
        if btn.count() > 0 and btn.is_visible():
            log_info(f"发布按钮已检测到: {btn.inner_text()}")
            return True
        log_info("发布按钮未找到")
        return False

    def check_confirm_publish_btn(self) -> bool:
        """检测弹窗中的二次确认发布按钮（只输出，不点击）"""
        btn = self.page.locator(self.PUBLISH_CONFIRM_XPATH).first
        if btn.count() == 0:
            btn = self.page.locator('.el-dialog__wrapper button.el-button--primary:has-text("发布")').first
        if btn.count() > 0 and btn.is_visible():
            log_info(f"二次确认发布按钮已检测到: {btn.inner_text()}")
            return True
        log_info("二次确认发布按钮未找到")
        return False
