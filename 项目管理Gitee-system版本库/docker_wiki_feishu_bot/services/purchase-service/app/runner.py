"""调用原采购进度脚本，并把结果转换成结构化数据。"""
from __future__ import annotations

import re
import subprocess
import sys

from .config import CONFIG_PATH, PROJECT_DIR, RUN_TIMEOUT

SLOT_META = {
    "morning": "09:00 填表检查",
    "evening": "17:00 收尾检查",
    "due": "09:30 合并到期提醒",
    "nightly": "23:00 汇总表同步与历史清理",
    # 历史日志兼容：旧版本拆分为寄样/下单两个任务。
    "sample_due": "09:30 寄样到期提醒",
    "order_due": "09:30 下单到期提醒",
    # 历史日志兼容：更早版本使用 afternoon / daily。
    "afternoon": "16:00 历史填表提醒",
    "daily": "09:30 历史合并到期提醒",
}

SLOT_ARGS = {
    "morning": ["--time", "09:00"],
    "evening": ["--time", "17:00"],
    "due": ["--due"],
    "nightly": ["--nightly"],
    "daily": ["--due"],
}


def _summarize(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    keys = ("完成", "未完成", "填表提醒", "到期提醒", "已关闭", "无法确定")
    for line in reversed(lines):
        if any(key in line for key in keys) and len(line) <= 80:
            return line
    return lines[-1][:80] if lines else "执行成功（无输出）"


def _sent_count(text: str) -> int:
    matched = re.search(r"发送 (\d+) 条", text or "")
    if matched:
        return int(matched.group(1))
    return len(re.findall(r"\[(?:text|card) ->", text or ""))


def run_legacy(slot: str, dry_run: bool = False) -> dict:
    if slot not in SLOT_ARGS:
        return {
            "status": "failed",
            "sent_count": 0,
            "detail": f"无效的提醒时段: {slot}",
            "full_detail": "",
        }

    if dry_run:
        return {
            "status": "success",
            "sent_count": 0,
            "detail": f"模拟执行（dry_run）：slot={slot}，参数 {' '.join(SLOT_ARGS[slot])}",
            "full_detail": "",
        }

    script = PROJECT_DIR / "cgjd_main.py"
    if not script.exists():
        return {
            "status": "failed",
            "sent_count": 0,
            "detail": f"未找到功能脚本: {script}",
            "full_detail": "",
        }
    if not CONFIG_PATH.exists():
        return {
            "status": "failed",
            "sent_count": 0,
            "detail": f"未找到配置文件: {CONFIG_PATH}",
            "full_detail": "",
        }

    cmd = [sys.executable, str(script), "--config", str(CONFIG_PATH), *SLOT_ARGS[slot]]
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(PROJECT_DIR),
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "failed",
            "sent_count": 0,
            "detail": f"执行超时（{RUN_TIMEOUT:g} 秒）",
            "full_detail": "",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "failed",
            "sent_count": 0,
            "detail": f"{type(exc).__name__}: {exc}",
            "full_detail": "",
        }

    output = (completed.stdout or "").strip()
    error = (completed.stderr or "").strip()
    full_detail = "\n".join(part for part in (output, error) if part)

    if completed.returncode != 0:
        return {
            "status": "failed",
            "sent_count": 0,
            "detail": f"cgjd_main.py 退出码 {completed.returncode}: {error or output}",
            "full_detail": full_detail,
        }

    return {
        "status": "success",
        "sent_count": _sent_count(full_detail),
        "detail": _summarize(full_detail),
        "full_detail": full_detail,
    }
