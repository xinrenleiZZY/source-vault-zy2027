# -*- coding: utf-8 -*-
"""
动作执行器
从 V12 元素提取器的 flow/actions_config 模式复刻

职责：
  1. 加载 JSON 选择器 + 动作配置 → 按顺序执行每一步
  2. 支持时序控制（wait_before / wait_after）
  3. 支持失败处理（on_not_found: fail / skip）
  4. 多策略回退定位
"""
import json
import os
import time
from typing import Optional

from playwright.sync_api import Page

from browser.smart_selector import SmartSelector
from utils.logger import log_info, log_error, log_warn


class ActionStep:
    """单个动作步骤"""

    def __init__(self, index: int, step_name: str, action_type: str,
                 strategies: list[dict], config: dict = None):
        self.index = index
        self.step_name = step_name
        self.action_type = action_type  # click / fill
        self.strategies = strategies
        self.config = config or {}

    @property
    def wait_before(self) -> float:
        return float(self.config.get("wait_before", 0.5))

    @property
    def wait_after(self) -> float:
        return float(self.config.get("wait_after", 1.0))

    @property
    def on_not_found(self) -> str:
        return self.config.get("on_not_found", "fail")  # fail / skip

    @property
    def value(self) -> str:
        return str(self.config.get("value", ""))

    @property
    def clear_first(self) -> bool:
        return bool(self.config.get("clear_first", False))


class ActionRunner:
    """
    动作执行器
    用 JSON 选择器 + 动作配置驱动浏览器操作
    """

    # 默认动作配置（对应 OpenClaw actions_config YAML 格式）
    DEFAULT_ACTION_CONFIG = {
        "click": {
            "on_not_found": "fail",
            "wait_before": 0.5,
            "wait_after": 1.0,
        },
        "fill": {
            "on_not_found": "skip",
            "wait_before": 0.5,
            "wait_after": 0.5,
            "clear_first": True,
        },
    }

    def __init__(self, page: Page, json_dir: str = None):
        """
        参数:
            page: Playwright Page
            json_dir: cleaned JSON 文件所在目录（默认项目 docs/cleaned）
        """
        self.page = page
        self.json_dir = json_dir or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "docs", "cleaned"
        )

    def run_json_step(self, json_path: str, step_index: int,
                      action_config: dict = None, value: str = None) -> bool:
        """
        执行 JSON 文件中指定步骤

        参数:
            json_path: cleaned JSON 路径
            step_index: 步骤索引
            action_config: 动作配置（覆盖默认）
            value: 填写值（fill 类型需要）

        返回: True=成功, False=失败/跳过
        """
        # 加载策略
        strategies = SmartSelector.load_strategies(json_path, step_index)

        # 获取步骤信息
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        step_info = data[step_index] if step_index < len(data) else {}
        step_name = step_info.get("step_name", f"step-{step_index}")
        action_type = step_info.get("action_type", "click")

        # 合并动作配置
        cfg = {**self.DEFAULT_ACTION_CONFIG.get(action_type, {}), **(action_config or {})}

        # 替换 value 变量
        actual_value = value or cfg.get("value", "")

        return self.run_action(
            index=step_index,
            step_name=step_name,
            action_type=action_type,
            strategies=strategies,
            config=cfg,
            value=actual_value,
        )

    def run_action(self, index: int, step_name: str, action_type: str,
                   strategies: list[dict], config: dict = None,
                   value: str = "") -> bool:
        """
        执行单个动作

        返回: True=成功  False=失败/跳过
        """
        cfg = {**self.DEFAULT_ACTION_CONFIG.get(action_type, {}), **(config or {})}
        wait_before = float(cfg.get("wait_before", 0.5))
        wait_after = float(cfg.get("wait_after", 1.0))
        on_not_found = cfg.get("on_not_found", "fail")
        clear_first = bool(cfg.get("clear_first", False))

        # 等待前置
        if wait_before > 0:
            time.sleep(wait_before)

        # 定位并执行
        if action_type == "click":
            success = SmartSelector.click(self.page, strategies)
        elif action_type == "fill":
            loc = SmartSelector.locate(self.page, strategies)
            if loc is not None:
                try:
                    if clear_first:
                        loc.fill("")
                    loc.fill(value)
                    success = True
                except Exception:
                    success = False
            else:
                success = False
        else:
            log_warn(f"[{index}] {step_name}: 不支持的动作类型 {action_type}")
            return False

        # 处理结果
        if success:
            log_info(f"[{index}/{step_name}] OK")
        else:
            if on_not_found == "skip":
                log_warn(f"[{index}/{step_name}] 元素未找到，已跳过")
            else:
                log_error(f"[{index}/{step_name}] 失败")

        # 等待后置
        if wait_after > 0:
            time.sleep(wait_after)

        return success

    def run_sequence(self, sequence: list[dict]) -> bool:
        """
        按顺序执行一系列动作

        sequence: [
            {
                "json": "lingxing_yy-029_cleaned.json",   # JSON 文件
                "step": 0,                                  # 步骤索引
                "action": "click",                          # 动作类型
                "value": "...",                             # 可选值
                "config": {"wait_after": 2.0},              # 可选配置覆盖
            },
            ...
        ]

        返回: True=全部成功, False=有失败
        """
        all_ok = True
        for item in sequence:
            json_file = item.get("json", "")
            step_idx = item.get("step", 0)
            value = item.get("value", "")
            cfg = item.get("config", {})

            if json_file:
                json_path = os.path.join(self.json_dir, json_file)
            else:
                # 从 step 配置获取
                strategies = item.get("strategies", [])
                step_name = item.get("step_name", f"step-{step_idx}")
                action_type = item.get("action", "click")

                ok = self.run_action(
                    index=step_idx,
                    step_name=step_name,
                    action_type=action_type,
                    strategies=strategies,
                    config=cfg,
                    value=value,
                )
                if not ok:
                    all_ok = False
                continue

            ok = self.run_json_step(
                json_path=json_path,
                step_index=step_idx,
                action_config=cfg,
                value=value,
            )
            if not ok:
                all_ok = False

        return all_ok
