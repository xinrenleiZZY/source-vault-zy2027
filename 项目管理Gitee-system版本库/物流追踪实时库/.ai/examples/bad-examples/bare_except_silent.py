"""反例：裸 except + 静默吞异常 + 用异常当控制流（违反 CR-5 / N-2）。

真实后果：接口故障被吞掉后，界面显示"没有数据"而不是"出错了"，
排障只能靠猜；单测永远绿，生产偶发丢数据无人发现。
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def fetch_all(url: str) -> list[dict]:
    """❌ 出任何错都返回空列表：调用方无法区分"没数据"和"接口挂了"。"""
    try:
        raw = _http_get(url)
        return json.loads(raw)["data"]["list"]
    except:                              # ❌ 裸 except：连 KeyboardInterrupt/SystemExit 都吞
        return []


def load_settings() -> dict:
    """❌ except Exception: pass —— 配置读取失败静默使用空配置。"""
    try:
        return json.loads(Path("config.json").read_text(encoding="utf-8"))
    except Exception:                    # ❌ 宽捕获
        pass                             # ❌ 静默：连日志都没有
    return {}


def save_rows(rows: list[dict]) -> int:
    """❌ 写入失败被吞，却返回"成功 0 条"。"""
    written = 0
    for row in rows:
        try:
            _append_csv(row)
            written += 1
        except Exception:                # ❌ 单条失败无日志、无计数、无上报
            continue
    return written


def _http_get(url: str) -> str:
    raise ConnectionError("network down")


def _append_csv(row: dict) -> None:
    raise PermissionError("file locked by Excel")


# ── 正确做法 ─────────────────────────────────────────────────────────
# - 只在边界捕获具体异常（Timeout/ConnectionError/HTTPError…），转领域异常上抛；
# - 允许降级时必须 logger.warning(..., exc_info=True)，并在返回值/结果中体现降级；
# - "0 条结果"必须与"失败"区分：失败要抛错或返回带错误码的结果对象；
# - 单条失败要计入失败数并输出，不能 silently continue。
