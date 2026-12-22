# -*- coding: utf-8 -*-
"""
领星 Listing 页面操作模块
职责：
  1. 进入 Listing 页面 → 站点选择器 → 输入搜索关键字+回车 → 全选 → 确认
  2. 搜索类型下拉 → 选择 ASIN → 输入 ASIN+回车
  3. 点击"操作"→"编辑在线商品" → 新标签页

选择器来源：
  JSON 策略优先 + SELECTORS 兜底
"""
import os
import time

from utils.logger import log_info, log_error, log_warn
from utils.retry import retry
from browser.smart_selector import SmartSelector


class ListingPage:

    SELECTORS = {
        "country_cascader": '#listing-wrapper div.el-cascader__tags',
        "country_search_input": 'input.el-cascader__search-input[placeholder="搜索内容"]',
        "country_option": '.el-cascader__dropdown .item-container, .el-cascader__dropdown .el-cascader-node__label',
        "country_option_by_text": '.el-cascader__dropdown div.item-container:has-text("北美洲"), .el-cascader__dropdown div.item-container:has-text("美国"), .el-cascader__dropdown .el-cascader-node__label:has-text("北美洲")',
        "country_confirm": '.el-cascader__dropdown button:has-text("确定"), .el-cascader__dropdown .cascader-footer button:has-text("确定")',
        "search_type_trigger": '#advanced-input > div.search-block > div > div.search-input > div > span > div > div',
        "search_type_asin": 'li.el-select-dropdown__item:has-text("ASIN")',
        "search_value_input": '#advanced-input > div.search-block > div > div.search-input > input.el-input__inner',
        # 表格全选复选框
        "table_select_all": 'span.vxe-cell--checkbox[title="全选/取消"]',
        # 打开编辑页面（lingxing_打开编辑商品页面_cleaned.json）
        "operation_btn": 'span:has-text("操作")',
        "edit_online_btn": 'span:has-text("编辑在线商品")',
        # 编辑页面 - 图片板块（lingxing_编辑商品页面1_cleaned.json）
        "image_tab": '#root-app span.menu-item:has-text("图片")',
        "upload_local_btn": 'button:has-text("本地上传")',
        # 发布按钮
        "publish_btn": 'button.el-button--primary:has-text("发布")',
    }

    # JSON 步骤映射（多个 JSON 文件）
    JSON_STEP = {
        # 来自 lingxing_yy-029-02_cleaned.json
        "click_search_type": 4,
        "click_asin_option": 5,
        "fill_asin": 6,
        # 来自 lingxing_打开编辑商品页面_cleaned.json
        "click_operation": 0,
        "click_edit_online": 1,
        # 来自 lingxing_编辑商品页面1_cleaned.json
        "click_image_tab": 0,
        "click_upload_local": 1,
    }

    # JSON 文件映射（step_key → json_filename）
    JSON_FILES = {
        "click_search_type": "lingxing_yy-029-02_cleaned.json",
        "click_asin_option": "lingxing_yy-029-02_cleaned.json",
        "fill_asin": "lingxing_yy-029-02_cleaned.json",
        "click_operation": "lingxing_打开编辑商品页面_cleaned.json",
        "click_edit_online": "lingxing_打开编辑商品页面_cleaned.json",
        "click_image_tab": "lingxing_编辑商品页面1_cleaned.json",
        "click_upload_local": "lingxing_编辑商品页面1_cleaned.json",
    }

    def __init__(self, page):
        self.page = page
        self.json_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "docs", "cleaned"
        )
        self._strategies_cache = {}

    def _get_strategies(self, step_key: str) -> list[dict]:
        """从对应 JSON 加载选择器策略"""
        if step_key in self._strategies_cache:
            return self._strategies_cache[step_key]
        step_index = self.JSON_STEP.get(step_key)
        json_filename = self.JSON_FILES.get(step_key)
        if step_index is None or json_filename is None:
            self._strategies_cache[step_key] = []
            return []
        json_path = os.path.join(self.json_dir, json_filename)
        if os.path.exists(json_path):
            try:
                strategies = SmartSelector.load_strategies(json_path, step_index)
                self._strategies_cache[step_key] = strategies
                return strategies
            except Exception as e:
                log_warn(f"JSON策略加载失败 [{step_key}]: {e}")
        self._strategies_cache[step_key] = []
        return []

    def navigate_to_listing(self):
        """导航到 Listing 页面（commit 模式，不等网络闲置）"""
        from config import LINGXING_LISTING_URL
        log_info("进入 Listing 板块...")
        self.page.goto(LINGXING_LISTING_URL, wait_until="commit", timeout=45000)
        time.sleep(3)

    def select_station(self, keyword: str = "美国"):
        """
        站点选择器操作
        流程：
          1. 点击级联选择器展开下拉
          2. 在搜索框输入关键词
          3. 等待下拉稳定后点击选项
          4. 点击"确定"按钮（在级联选择器面板底部）
          5. 等待下拉关闭 + 页面稳定
        """
        log_info(f"选择站点: {keyword}")

        # 1. 点击级联选择器（展开下拉）
        cascader = self.page.locator(self.SELECTORS["country_cascader"]).first
        cascader.wait_for(state="visible", timeout=8000)
        cascader.click()
        log_info("已点击站点选择器")
        time.sleep(1.5)

        # 2. 输入搜索关键词
        search_input = self.page.locator(self.SELECTORS["country_search_input"]).first
        if search_input.count() > 0:
            search_input.wait_for(state="visible", timeout=5000)
            search_input.click()
            search_input.fill("")
            search_input.fill(keyword)
            log_info(f"已输入站点关键词: {keyword}")
            time.sleep(2)  # 等下拉稳定

        # 3. 点击选项
        option = self.page.locator(self.SELECTORS["country_option_by_text"]).first
        if option.count() == 0:
            option = self.page.locator(self.SELECTORS["country_option"]).first
        if option.count() > 0:
            option.evaluate("el => el.click()")
            log_info("已点击站点选项（JS）")
            time.sleep(1)
        else:
            log_warn("未找到站点选项，尝试回车")
            try:
                self.page.keyboard.press("Enter")
                time.sleep(1)
            except Exception:
                pass

        # 4. 点击"确定"
        confirm = self.page.locator(self.SELECTORS["country_confirm"]).first
        if confirm.count() > 0:
            try:
                confirm.wait_for(state="visible", timeout=3000)
                confirm.evaluate("el => el.click()")
                log_info("已点击确定")
                time.sleep(1)
            except Exception:
                log_info("确定不可见，可能下拉已关闭")
        else:
            log_info("未找到确定按钮")

        # 5. 等待页面稳定
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=10000)
        except Exception:
            pass
        time.sleep(2)

    def search_asin(self, asin: str) -> bool:
        """
        搜索 ASIN
        流程：
          1. 点击搜索下拉触发器（JS注入绕过可见性检测）
          2. 选择 ASIN 选项（text=ASIN，JS注入）
          3. 填写 ASIN 值到输入框
          4. 回车搜索
        """
        log_info(f"搜索 ASIN: {asin}")

        # 1. 点击搜索下拉触发器（展开下拉，JS注入）
        trigger = self.page.locator(self.SELECTORS["search_type_trigger"]).first
        if trigger.count() > 0:
            trigger.evaluate("el => el.click()")
            log_info("已打开搜索类型下拉（JS）")
            time.sleep(1)
        else:
            log_warn("搜索下拉触发器未找到，尝试 JSON 策略")
            strategies = self._get_strategies("click_search_type")
            if strategies:
                SmartSelector.click(self.page, strategies)
                time.sleep(1)

        # 2. 选择 ASIN（JS注入，绕过可见性检测）
        asin_opt = self.page.locator(self.SELECTORS["search_type_asin"]).first
        if asin_opt.count() > 0:
            asin_opt.evaluate("el => el.click()")
            log_info("已选择 ASIN（JS）")
            time.sleep(1)
        else:
            log_warn("未找到 ASIN 选项，尝试 JSON 策略")
            strategies = self._get_strategies("click_asin_option")
            if strategies:
                SmartSelector.click(self.page, strategies)
                time.sleep(1)
            else:
                log_error("无法选择 ASIN 选项")
                return False

        # 3. 填写 ASIN 值
        strategies = self._get_strategies("fill_asin")
        if strategies:
            ok = SmartSelector.fill(self.page, strategies, asin, index=1)
            if ok:
                log_info(f"已输入 ASIN: {asin}（JSON）")
                time.sleep(0.5)
                self.page.keyboard.press("Enter")
                log_info("已回车搜索")
                time.sleep(2.5)
                self._wait_table_loaded()
                log_info("搜索结果已加载")
                return True

        # 兜底：直接用标准选择器
        try:
            val_input = self.page.locator(self.SELECTORS["search_value_input"]).first
            if val_input.count() > 0:
                val_input.wait_for(state="visible", timeout=5000)
                val_input.click()
                val_input.fill("")
                val_input.fill(asin)
                log_info(f"已输入 ASIN: {asin}（兜底）")
                time.sleep(0.5)
                self.page.keyboard.press("Enter")
                log_info("已回车搜索")
                time.sleep(2.5)
                self._wait_table_loaded()
                log_info("搜索结果已加载")
                return True
        except Exception as e:
            log_error(f"输入 ASIN 失败: {e}")

        return False

    def click_edit_online(self) -> bool:
        """
        打开编辑商品页面：
          1. 点击"操作"按钮（表格行内，右侧操作列）
          2. 点击"编辑在线商品"（下拉菜单第一项）
          3. 等待编辑页面加载完成
        """
        log_info("打开编辑商品页面...")

        # 0. 等待操作按钮出现（搜索完成后表格渲染需要时间）, 最多等30秒
        log_info("等待操作按钮出现...")
        deadline = time.time() + 30
        while time.time() < deadline:
            op_check = self.page.locator('#ak-table-list tbody button:has-text("操作")').first
            if op_check.count() == 0:
                op_check = self.page.locator('button:has-text("操作")').first
            if op_check.count() > 0 and op_check.is_visible():
                break
            time.sleep(1)
        else:
            log_error("等待30秒后仍未找到操作按钮")
            return False

        # 1. 点击"操作"按钮
        op = self.page.locator('#ak-table-list tbody button:has-text("操作")').first
        if op.count() == 0:
            op = self.page.locator('button:has-text("操作")').first
        op.wait_for(state="visible", timeout=10000)
        op.click()
        log_info("已点击操作")
        time.sleep(1)

        # 2. 点击"编辑在线商品" — 下拉菜单是 body 下独立 span，不在 #ak-table-list 内
        edit = self.page.locator('body > span > ul.ak-table-action li div span:has-text("编辑在线商品")').first
        if edit.count() == 0:
            edit = self.page.locator('ul.ak-table-action li span:has-text("编辑在线商品")').first
        if edit.count() > 0:
            edit.evaluate("el => el.click()")
            log_info("已点击编辑在线商品")
        else:
            log_warn("未找到编辑在线商品")

        # 3. 等待编辑页面加载
        time.sleep(5)
        self._wait_page_loaded()
        log_info(f"编辑页面已打开: {self.page.url}")
        return True

    def detect_publish_btn(self) -> bool:
        """检测发布按钮是否存在（测试阶段只检测不点击）"""
        btn = self.page.locator(self.SELECTORS["publish_btn"]).first
        if btn.count() > 0:
            log_info("发布按钮已检测到（不点击）")
            return True
        log_info("发布按钮未找到")
        return False

    def _wait_table_loaded(self, timeout: int = 15000):
        try:
            self.page.wait_for_function(
                "() => document.querySelectorAll('tr').length > 1",
                timeout=timeout,
            )
        except Exception:
            time.sleep(3)

    def _wait_page_loaded(self, timeout: int = 20000):
        try:
            self.page.wait_for_load_state("load", timeout=timeout)
        except Exception:
            time.sleep(3)

    def _screenshot(self, name: str):
        try:
            from config import LOG_DIR
            p = os.path.join(LOG_DIR, f"{name}_{int(time.time())}.png")
            self.page.screenshot(path=p)
        except Exception:
            pass
