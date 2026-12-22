# -*- coding: utf-8 -*-
"""
智能选择器引擎
从 V12 元素提取器的 core/selector.py 复刻，适配同步 Playwright API

职责：
  1. 解析 cleaned JSON 中的多策略选择器
  2. 按优先级依次尝试，返回第一个可见元素
  3. 支持锚定（anchor）定位，提高稳定性
"""
import json
import os
from typing import Optional

from playwright.sync_api import Page, Locator

from utils.logger import log_info, log_warn


class SmartSelector:
    """智能选择器 - 多策略回退定位"""

    @staticmethod
    def load_strategies(json_path: str, step_index: int = 0) -> list[dict]:
        """
        从 cleaned JSON 文件加载指定步骤的策略列表

        参数:
            json_path: cleaned JSON 文件路径
            step_index: 步骤索引（0-based）

        返回: 策略列表，按最佳策略优先排序
        """
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"选择器 JSON 文件不存在: {json_path}")

        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if step_index >= len(data):
            raise IndexError(f"步骤索引 {step_index} 超出范围（共 {len(data)} 步）")

        step = data[step_index]
        cleaned = step.get("cleaned", {})

        # 从 cleaned.strategies 获取策略
        strategies = cleaned.get("strategies", [])

        # 如果没有 strategies，从原始 selectors 构造
        if not strategies:
            selectors = step.get("selectors", {})
            strategies = SmartSelector._build_strategies_from_selectors(selectors)

        # 将 best_strategy 移到最前
        best = cleaned.get("best_strategy")
        if best and best in strategies:
            strategies.remove(best)
            strategies.insert(0, best)

        return strategies

    @staticmethod
    def _build_strategies_from_selectors(selectors: dict) -> list[dict]:
        """从原始 selectors 构建策略列表（兜底）"""
        strategies = []
        inner_text = selectors.get("inner_text", "")
        placeholder = selectors.get("placeholder", "")
        name_attr = selectors.get("name", "")

        if inner_text:
            strategies.append({"type": "text", "value": inner_text})
        if placeholder:
            strategies.append({"type": "placeholder", "value": placeholder})
        if name_attr:
            strategies.append({"type": "name", "value": name_attr})

        css = selectors.get("css_selector", "")
        if css:
            strategies.append({"type": "css", "value": css})

        return strategies

    @staticmethod
    def locate(page: Page, strategies: list[dict], parent: Locator = None,
               timeout: int = 8000, index: int = 0) -> Optional[Locator]:
        """
        按顺序尝试策略列表，返回第一个可见的元素

        参数:
            page: Playwright Page 对象
            strategies: 策略列表
            parent: 父容器（锚定用）
            timeout: 每个策略的超时时间（ms）
            index: 匹配元素的索引，0=第一个，1=第二个（处理同选择器多个元素）

        返回: 定位到的元素，或 None
        """
        container = parent or page

        for strategy in strategies:
            loc = SmartSelector._execute_strategy(container, strategy, index=index)
            if loc is not None:
                try:
                    if loc.is_visible():
                        return loc
                except Exception:
                    continue

        return None

    @staticmethod
    def locate_all(page: Page, strategies: list[dict], parent: Locator = None) -> list[Locator]:
        """定位所有匹配的元素"""
        container = parent or page
        for strategy in strategies:
            locators = SmartSelector._execute_strategy_all(container, strategy)
            if locators:
                return locators
        return []

    @staticmethod
    def _execute_strategy(container, strategy: dict, index: int = 0) -> Optional[Locator]:
        """执行单条定位策略，支持 index 定位同选择器的第 N 个元素"""
        try:
            stype = strategy.get("type", "")
            value = strategy.get("value", "")

            if stype == "anchored":
                return SmartSelector._execute_anchored(container, strategy, index=index)
            elif stype == "text":
                loc = container.get_by_text(value, exact=True)
            elif stype == "placeholder":
                loc = container.get_by_placeholder(value)
            elif stype == "css":
                loc = container.locator(value)
            elif stype == "name":
                loc = container.locator(f'[name="{value}"]')
            elif stype == "aria_label":
                loc = container.locator(f'[aria-label="{value}"]')
            elif stype == "id":
                id_val = value
                loc = container.locator(f"#{id_val}")
                if loc.count() == 0:
                    loc = container.locator(f'[id^="{id_val}"]')
            elif stype == "role":
                loc = container.get_by_role(value)
            elif stype == "title":
                loc = container.locator(f'[title="{value}"]')
            elif stype == "attribute":
                loc = container.locator(value)
            else:
                return None

            if loc.count() > index:
                return loc.nth(index)
            return loc.first if loc.count() > 0 else None
        except Exception:
            return None

    @staticmethod
    def _execute_strategy_all(container, strategy: dict) -> list:
        """执行策略，返回所有匹配"""
        try:
            stype = strategy.get("type", "")
            value = strategy.get("value", "")

            if stype == "anchored":
                anchor = strategy.get("anchor", {})
                target = strategy.get("target", {})
                anchor_loc = SmartSelector._locate_anchor(container, anchor)
                if anchor_loc is None:
                    return []
                loc = SmartSelector._execute_strategy(anchor_loc, target)
                return [loc] if loc else []

            if stype == "text":
                return container.get_by_text(value, exact=True).all()
            elif stype == "placeholder":
                return container.get_by_placeholder(value).all()
            elif stype == "css":
                return container.locator(value).all()
            else:
                loc = SmartSelector._execute_strategy(container, strategy)
                return [loc] if loc else []
        except Exception:
            return []

    @staticmethod
    def _execute_anchored(container, strategy: dict, index: int = 0) -> Optional[Locator]:
        """执行锚定策略"""
        anchor = strategy.get("anchor", {})
        target = strategy.get("target", {})

        anchor_loc = SmartSelector._locate_anchor(container, anchor)
        if anchor_loc is None:
            return None

        return SmartSelector._execute_strategy(anchor_loc, target, index=index)

    @staticmethod
    def _locate_anchor(container, anchor: dict) -> Optional[Locator]:
        """定位锚点容器"""
        atype = anchor.get("type", "")
        avalue = anchor.get("value", "")

        try:
            if atype == "id":
                loc = container.locator(f"#{avalue}")
                if loc.count() > 0:
                    return loc.last
                # 前缀匹配
                prefix_loc = container.locator(f'[id^="{avalue}"]')
                if prefix_loc.count() > 0:
                    return prefix_loc.last
            elif atype == "css":
                loc = container.locator(avalue)
                if loc.count() > 0:
                    return loc.last
            elif atype == "role":
                loc = container.get_by_role(avalue)
                if loc.count() > 0:
                    return loc.last
        except Exception:
            pass

        return None

    @staticmethod
    def click(page: Page, strategies: list[dict], index: int = 0) -> bool:
        """智能点击，支持 index 定位第 N 个元素"""
        loc = SmartSelector.locate(page, strategies, index=index)
        if loc is not None:
            try:
                loc.click()
                return True
            except Exception:
                try:
                    loc.evaluate("el => el.click()")
                    return True
                except Exception:
                    pass
        return False

    @staticmethod
    def fill(page: Page, strategies: list[dict], value: str, index: int = 0) -> bool:
        """智能填写，支持 index 定位第 N 个元素"""
        loc = SmartSelector.locate(page, strategies, index=index)
        if loc is not None:
            try:
                loc.fill("")
                loc.fill(value)
                return True
            except Exception:
                pass
        return False

    @staticmethod
    def get_text(page: Page, strategies: list[dict], index: int = 0) -> Optional[str]:
        """获取元素文本"""
        loc = SmartSelector.locate(page, strategies, index=index)
        if loc is not None:
            try:
                return loc.text_content()
            except Exception:
                pass
        return None
