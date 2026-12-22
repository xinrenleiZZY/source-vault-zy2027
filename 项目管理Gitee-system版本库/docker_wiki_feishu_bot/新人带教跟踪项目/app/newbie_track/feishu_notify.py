# -*- coding: utf-8 -*-
"""飞书消息出口：以应用身份把文本发到指定群。"""
from __future__ import annotations

import json

from .feishu_source import TOKEN_ERRORS, api
from .notify import Notifier, OutboundMessage


class FeishuNotifier(Notifier):
    """需要 chat_id；mentions 里能查到 open_id 才会真 @，否则退化成 @名字。"""

    def __init__(self, app_id: str, cred: str, chat_id: str,
                 open_ids: dict[str, str] | None = None):
        self.app_id = app_id
        self.cred = cred
        self.chat_id = chat_id
        self.open_ids = open_ids or {}
        self._tk = None

    def _token(self) -> str:
        if not self._tk:
            res = api("POST", "/auth/v3/tenant_access_token/internal",
                      body={"app_id": self.app_id, "app_secret": self.cred})
            if res.get("code") != 0:
                raise RuntimeError(f"飞书鉴权失败：{res.get('code')} {res.get('msg')}")
            self._tk = res.get("tenant_access_token")
        return self._tk

    def _render(self, msg: OutboundMessage) -> str:
        head = []
        for name in msg.mentions:
            oid = self.open_ids.get(name)
            head.append(f'<at user_id="{oid}">{name}</at>' if oid else f"@{name}")
        return (" ".join(head) + "\n" if head else "") + msg.text

    def _post(self, body: dict) -> dict:
        return api("POST", "/im/v1/messages", self._token(),
                   body=body, query={"receive_id_type": "chat_id"})

    def send(self, msg: OutboundMessage) -> bool:
        body = {"receive_id": self.chat_id, "msg_type": "text",
                "content": json.dumps({"text": self._render(msg)}, ensure_ascii=False)}
        res = self._post(body)
        if res.get("code") in TOKEN_ERRORS:
            # 令牌过期：丢掉缓存令牌重新鉴权，再试一次
            self._tk = None
            res = self._post(body)
        if res.get("code") != 0:
            print(f"send failed: {res.get('code')} {res.get('msg')}")
            return False
        return True
