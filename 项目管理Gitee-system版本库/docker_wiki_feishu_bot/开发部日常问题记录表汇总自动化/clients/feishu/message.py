"""群消息发送（ACL：把领域文案发成飞书消息）。

两条路径，**@ 语法不同，不能混用**：
- **纯文本**（`send_text` / `send_blocks`，沿用）：`<at user_id="ou_xxx"></at>`；
  `@所有人` 用 `<at user_id="all"></at>`（官方文档：所在群必须开启了「@所有人」功能）。
- **消息卡片**（`send_card`）：`<at id=ou_xxx></at>` / `<at id=all></at>`
  （卡片内容由 `services/cards.py` 构造，本层只负责发）。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from typing import Any

from exceptions import FeishuError, MessageSendError

from .base import FeishuClient

MESSAGES_PATH = "/im/v1/messages"
AT_TEMPLATE = '<at user_id="{open_id}"></at>'
AT_ALL_TEMPLATE = '<at user_id="all"></at>'
AT_TOKEN = "{at}"
AT_SEPARATOR = " "
"""拼接分隔符：`@张三 正文` —— 飞书不自动加空格，不补会粘在一起。"""
TEXT_MSG_TYPE = "text"
CARD_MSG_TYPE = "interactive"


class MessageClient:
    """群消息客户端。"""

    def __init__(self, base: FeishuClient, logger: logging.Logger) -> None:
        self._base = base
        self._log = logger

    def send_text(
        self,
        chat_id: str,
        text: str,
        at_open_ids: Sequence[str] = (),
        at_all: bool = False,
    ) -> str:
        """向群发一条文本消息。

        Args:
            chat_id: `oc_...` 群 ID。
            text: 正文（已被 services 组装好）。
            at_open_ids: 需要 @ 的人（`ou_...`）。
                正文里含 `{at}` 占位符时**原位替换**（用于“⋯。@孙玥”这种尾部提及）；
                不含时拼在最前面。
            at_all: 是否 @ 全体成员（排在具体 @ 之前）。

        Returns:
            飞书返回的 message_id。

        Raises:
            MessageSendError: 发送失败。
        """
        mentions = "".join(AT_TEMPLATE.format(open_id=oid) for oid in at_open_ids)
        if at_all:
            mentions = AT_ALL_TEMPLATE + mentions
        if AT_TOKEN in text:
            content = text.replace(AT_TOKEN, mentions)
        elif mentions:
            content = mentions + AT_SEPARATOR + text
        else:
            content = text
        return self._post(chat_id, content, len(at_open_ids) + (1 if at_all else 0))

    def send_blocks(self, chat_id: str, blocks: Sequence[tuple[str, str]]) -> str:
        """一条消息内**逐行 @ 不同人**（每块 = (open_id, 正文)）。

        Args:
            chat_id: 群 ID。
            blocks: 每块一行；`open_id` 为空则不 @。

        Returns:
            飞书返回的 message_id。

        Raises:
            MessageSendError: 发送失败。
        """
        lines = [
            (AT_TEMPLATE.format(open_id=oid) + AT_SEPARATOR if oid else "") + text
            for oid, text in blocks
        ]
        return self._post(
            chat_id, "\n".join(lines), sum(1 for oid, _ in blocks if oid)
        )

    def send_card(self, chat_id: str, card: dict[str, Any]) -> str:
        """向群发一张消息卡片（`msg_type=interactive`）。

        Args:
            chat_id: `oc_...` 群 ID。
            card: 卡片 JSON（由 `services/cards.py` 构造，已含 @ 标签与链接）。

        Returns:
            飞书返回的 message_id。

        Raises:
            MessageSendError: 发送失败。
        """
        return self._send_message(
            chat_id, CARD_MSG_TYPE, json.dumps(card, ensure_ascii=False), "卡片消息"
        )

    def _post(self, chat_id: str, content: str, at_count: int) -> str:
        """发一条纯文本消息（文本路径专用）。"""
        return self._send_message(
            chat_id,
            TEXT_MSG_TYPE,
            json.dumps({"text": content}, ensure_ascii=False),
            "群消息",
            f"（@ {at_count} 人）",
        )

    def _send_message(
        self, chat_id: str, msg_type: str, content: str, label: str, detail: str = ""
    ) -> str:
        """实际发送，并把飞书错误翻成领域异常。"""
        try:
            data = self._base.post(
                MESSAGES_PATH,
                {"receive_id": chat_id, "msg_type": msg_type, "content": content},
                {"receive_id_type": "chat_id"},
            )
        except FeishuError as exc:
            raise MessageSendError(f"发送{label}失败：{exc}") from exc
        message_id = str(data.get("message_id", ""))
        self._log.info("已发送%s %s%s → chat=%s", label, message_id, detail, chat_id)
        return message_id
