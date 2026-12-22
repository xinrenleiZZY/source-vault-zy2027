"""端口：对基础设施的抽象（CR-2.2）。

services 只依赖本模块的 Protocol，不直接 import 具体客户端；
具体实现由组合根 `app/bootstrap.py` 装配。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Protocol, Tuple, runtime_checkable


@dataclass(frozen=True)
class FeishuBot:
    """一次发送所使用的飞书机器人运行配置（敏感值仅在内存中短暂存在）。"""

    id: int
    name: str
    app_id: str
    app_secret: str
    webhook_url: str
    channel: str


@runtime_checkable
class FeishuSender(Protocol):
    """发送飞书群消息的端口。"""

    def send(
        self,
        receive_id: str,
        msg_type: str,
        content: str,
        *,
        channel: Optional[str] = None,
        bot: Optional[FeishuBot] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """返回 (实际使用的通道, 飞书原始响应)。"""
        ...
