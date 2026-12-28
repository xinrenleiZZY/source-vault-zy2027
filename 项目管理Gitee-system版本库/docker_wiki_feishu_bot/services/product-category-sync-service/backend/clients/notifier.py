"""定时任务的提醒出口：往固定群发一条文本消息。

没配 `ALERT_CHAT_ID` 时 `send()` 什么都不做（返回空串），不抛异常 ——
本地试跑 / 还没建群时，业务流程照常跑完。
"""

from __future__ import annotations

import json
from typing import Any

from automation_portal_common.errors import FeishuError
from automation_portal_common.feishu import FeishuChatDelivery

__all__ = ["ChatNotifier", "DirectNotifier"]

_MESSAGES_PATH = "im/v1/messages"


class ChatNotifier:
    """群消息发送器（薄封装 `FeishuChatDelivery`）。"""

    def __init__(self, api: Any, chat_id: str, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: `FeishuApiClient`（`FeishuChatDelivery` 需要它）。
            chat_id: 提醒群 id；空串表示不发。
            logger: 日志器；None 时不记。
        """
        self._api = api
        self._chat_id = (chat_id or "").strip()
        self._log = logger

    @property
    def enabled(self) -> bool:
        """是否配了群 id。"""
        return bool(self._chat_id)

    def send(self, text: str) -> str:
        """发一条文本消息。

        Args:
            text: 消息正文（可含 `<at user_id="ou_xxx"></at>`）。

        Returns:
            飞书 message_id；没发（未配置/空文本/发送失败）返回空串。
        """
        body = (text or "").strip()
        if not self._chat_id or not body:
            return ""
        try:
            return FeishuChatDelivery(self._api, self._chat_id).send_text(body)
        except FeishuError as exc:
            if self._log is not None:
                self._log.error(f"群提醒发送失败：{exc}")
            return ""


class DirectNotifier:
    """私聊消息发送器（按 open_id 发一条文本）。"""

    def __init__(self, api: Any, open_id: str, *, logger: Any = None) -> None:
        """初始化。

        Args:
            api: `FeishuApiClient`（提供 `post(path, params=, body=)`）。
            open_id: 接收人 open_id；空串表示不发。
            logger: 日志器；None 时不记。
        """
        self._api = api
        self._open_id = (open_id or "").strip()
        self._log = logger

    @property
    def enabled(self) -> bool:
        """是否配了接收人。"""
        return bool(self._open_id)

    def send(self, text: str) -> str:
        """发一条私聊文本消息。

        Args:
            text: 消息正文。

        Returns:
            飞书 message_id；没发（未配置/空文本/发送失败）返回空串。
        """
        body = (text or "").strip()
        if not self._open_id or not body:
            return ""
        payload = {
            "receive_id": self._open_id,
            "msg_type": "text",
            "content": json.dumps({"text": body}, ensure_ascii=False),
        }
        try:
            data = self._api.post(
                _MESSAGES_PATH, params={"receive_id_type": "open_id"}, body=payload
            )
        except FeishuError as exc:
            if self._log is not None:
                self._log.error(f"私聊提醒发送失败：{exc}")
            return ""
        return str(data.get("message_id") or "")
