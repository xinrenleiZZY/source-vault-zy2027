"""组合根：唯一 import 具体实现并完成装配的地方（CR-2.2 / CR-1）。

services 只依赖 `app/ports.py` 的 Protocol；本模块负责把具体客户端接上去。
测试可用 `set_sender()` 注入替身（只在边界替换，不 mock 被测逻辑，TS-5）。
"""

from __future__ import annotations

from typing import Optional

from app.ports import FeishuSender

_sender: Optional[FeishuSender] = None


def get_sender() -> FeishuSender:
    """返回进程内共享的飞书发送实现（延迟装配，避免导入期副作用）。"""
    global _sender
    if _sender is None:
        from app.feishu import client  # 具体实现只在此处装配

        _sender = client
    return _sender


def set_sender(sender: Optional[FeishuSender]) -> None:
    """替换发送实现（测试注入用）；传 None 恢复默认。"""
    global _sender
    _sender = sender
