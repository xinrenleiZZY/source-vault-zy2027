"""定时任务的提醒出口：往固定群 / 私聊发一条文本消息。

两个类都是薄封装，实际发送交给公共包 `feishu_msg_common`（见 `feishu_common.py`）。
没配 `ALERT_CHAT_ID` / `open_id` 时 `send()` 什么都不做（返回空串），不抛异常 ——
本地试跑 / 还没建群时，业务流程照常跑完。
"""

from __future__ import annotations

from typing import Any

from .feishu_common import FeishuMessenger

__all__ = ["ChatNotifier", "DirectNotifier"]


class ChatNotifier:
    """群消息发送器（委托 `FeishuMessenger.send_chat`）。"""

    def __init__(self, api: Any, chat_id: str, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: 公共包 `FeishuApi`（`PortalClients.notify_api`）。
            chat_id: 提醒群 id；空串表示不发。
            logger: 日志器；None 时不记。
        """
        self._chat_id = (chat_id or "").strip()
        self._messenger = FeishuMessenger(api, logger=logger)

    @property
    def enabled(self) -> bool:
        """是否配了群 id。"""
        return bool(self._chat_id)

    def send(self, text: str) -> str:
        """发一条文本消息。

        Args:
            text: 消息正文（可含 `<at user_id="ou_xxx"></at>`）。

        Returns:
            飞书 message_id；没发（未配置 / 空文本 / 发送失败）返回空串。
        """
        return self._messenger.send_chat(self._chat_id, text)


class DirectNotifier:
    """私聊消息发送器（委托 `FeishuMessenger.send_dm`，按 open_id 发文本）。"""

    def __init__(self, api: Any, open_id: str, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: 公共包 `FeishuApi`（`PortalClients.notify_api`）。
            open_id: 接收人 open_id；空串表示不发。
            logger: 日志器；None 时不记。
        """
        self._open_id = (open_id or "").strip()
        self._messenger = FeishuMessenger(api, logger=logger)

    @property
    def enabled(self) -> bool:
        """是否配了接收人。"""
        return bool(self._open_id)

    def send(self, text: str) -> str:
        """发一条私聊文本消息。

        Args:
            text: 消息正文。

        Returns:
            飞书 message_id；没发（未配置 / 空文本 / 发送失败）返回空串。
        """
        return self._messenger.send_dm(self._open_id, text)
