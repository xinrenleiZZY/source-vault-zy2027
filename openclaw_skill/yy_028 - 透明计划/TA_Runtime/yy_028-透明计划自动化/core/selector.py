"""智能选择器 + 策略执行引擎 - 复用自全流程V1/core/selector.py"""

from typing import List, Dict, Optional
from playwright.async_api import Page, Locator


def load_strategies_from_json(json_path: str, step_index: int = 0) -> List[dict]:
    """从 V12 元素提取器生成的 cleaned JSON 中加载指定步骤的策略列表

    格式（与 yy_029 上传产品图片项目一致）：
        [ { "cleaned": { "strategies": [ {type,value,anchor,...}, ... ] } }, ... ]

    Args:
        json_path: cleaned JSON 文件路径
        step_index: 步骤索引（0-based）

    Returns:
        策略列表；文件不存在或索引越界时返回空列表
    """
    import json
    import os

    if not os.path.exists(json_path):
        return []
    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        if step_index >= len(data):
            return []
        step = data[step_index]
        cleaned = step.get("cleaned", {})
        strategies = cleaned.get("strategies", [])
        if not strategies:
            strategies = step.get("strategies", [])
        return list(strategies)
    except Exception:
        return []


async def robust_locate(page: Page, strategies: List[dict], parent_locator=None, timeout=5000):
    """按顺序尝试策略列表，返回第一个可定位且可见的元素"""
    container = parent_locator or page
    for strategy in strategies:
        loc = await execute_strategy(container, strategy)
        if loc:
            try:
                if await loc.is_visible():
                    return loc
            except:
                continue
    return None


async def execute_strategy(container, strategy: dict):
    """执行单条定位策略，支持锚定"""
    try:
        if strategy.get("type") == "anchored":
            anchor = strategy["anchor"]
            target = strategy["target"]
            anchor_loc = await _locate_anchor(container, anchor)
            if anchor_loc is None:
                return None
            return await _execute_simple(anchor_loc, target)
        else:
            return await _execute_simple(container, strategy)
    except Exception:
        return None


async def _locate_anchor(container, anchor: dict):
    """定位锚点容器"""
    atype = anchor["type"]
    avalue = anchor["value"]
    if atype == "role":
        loc = container.get_by_role(avalue)
        if await loc.count() > 0:
            return loc.last
    elif atype == "id":
        return container.locator(f'#{avalue}')
    elif atype == "aria_label":
        return container.locator(f'[aria-label="{avalue}"]')
    elif atype == "css":
        loc = container.locator(avalue)
        if await loc.count() > 0:
            return loc.last
    return None


async def _execute_simple(container, strategy: dict) -> Optional[Locator]:
    """执行简单策略"""
    stype = strategy["type"]
    value = strategy.get("value", "")

    if stype == "text":
        loc = container.get_by_text(value, exact=True)
    elif stype == "placeholder":
        loc = container.get_by_placeholder(value)
    elif stype == "aria_label":
        loc = container.locator(f'[aria-label="{value}"]')
    elif stype == "title":
        loc = container.locator(f'[title="{value}"]')
    elif stype == "name":
        loc = container.locator(f'[name="{value}"]')
    elif stype == "id":
        loc = container.locator(f'#{value}')
    elif stype == "css":
        loc = container.locator(value)
    elif stype == "role":
        if '[name="' in value:
            role_name = value.split('[name="')[-1].rstrip('"]')
            loc = container.get_by_role(value.split('[')[0], name=role_name)
        else:
            loc = container.get_by_role(value)
    elif stype == "attribute":
        loc = container.locator(value)
    else:
        return None

    if await loc.count() > 0:
        return loc.first
    return None


async def smart_click(page: Page, strategies: List[dict]) -> bool:
    """智能点击"""
    loc = await robust_locate(page, strategies)
    if loc:
        await loc.click()
        return True
    return False


async def smart_fill(page: Page, strategies: List[dict], value: str) -> bool:
    """智能填写"""
    loc = await robust_locate(page, strategies)
    if loc:
        await loc.fill(value)
        return True
    return False
