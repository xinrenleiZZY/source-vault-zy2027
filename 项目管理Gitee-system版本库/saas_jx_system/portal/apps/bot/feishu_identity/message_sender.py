"""向飞书群发送交互卡片。"""
from __future__ import annotations

import json

import requests

from .token_provider import TenantTokenProvider


class IdentityCardSender:
    def __init__(self, provider: TenantTokenProvider, api_base: str) -> None:
        self.provider = provider
        self.api_base = api_base.rstrip("/")

    def send_card(self, chat_id: str, card: dict) -> str:
        if not chat_id:
            raise ValueError("缺少 chat_id")
        resp = requests.post(
            f"{self.api_base}/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={
                "Authorization": f"Bearer {self.provider.get()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={
                "receive_id": chat_id,
                "msg_type": "interactive",
                "content": json.dumps(card, ensure_ascii=False),
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(
                f"发送身份确认卡片失败: {data.get('msg')} "
                f"(code={data.get('code')})"
            )
        return str((data.get("data") or {}).get("message_id") or "")

    def send_text(self, chat_id: str, text: str) -> None:
        resp = requests.post(
            f"{self.api_base}/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={
                "Authorization": f"Bearer {self.provider.get()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={
                "receive_id": chat_id,
                "msg_type": "text",
                "content": json.dumps(
                    {"text": text[:8000]},
                    ensure_ascii=False,
                ),
            },
            timeout=20,
        )
        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 0:
            raise RuntimeError(
                f"发送身份消息失败: {data.get('msg')} "
                f"(code={data.get('code')})"
            )

    def send_text_to_open_id(self, open_id: str, text: str) -> None:
        resp = requests.post(
            f"{self.api_base}/im/v1/messages",
            params={"receive_id_type": "open_id"},
            headers={
                "Authorization": f"Bearer {self.provider.get()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={
                "receive_id": open_id,
                "msg_type": "text",
                "content": json.dumps(
                    {"text": text[:8000]},
                    ensure_ascii=False,
                ),
            },
            timeout=20,
        )
        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 0:
            raise RuntimeError(
                f"发送超管提醒失败: {data.get('msg')} "
                f"(code={data.get('code')})"
            )

    def upload_file(
        self,
        filename: str,
        content: str,
        content_type: str = "text/plain; charset=utf-8",
    ) -> str:
        resp = requests.post(
            f"{self.api_base}/im/v1/files",
            headers={
                "Authorization": f"Bearer {self.provider.get()}",
            },
            data={
                "file_type": "stream",
                "file_name": filename,
            },
            files={
                "file": (
                    filename,
                    content.encode("utf-8"),
                    content_type,
                ),
            },
            timeout=30,
        )
        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 0:
            raise RuntimeError(
                f"上传身份名单失败: {data.get('msg')} "
                f"(code={data.get('code')})"
            )
        file_key = str((data.get("data") or {}).get("file_key") or "")
        if not file_key:
            raise RuntimeError("上传身份名单失败：缺少 file_key")
        return file_key

    def send_file(self, chat_id: str, file_key: str) -> None:
        resp = requests.post(
            f"{self.api_base}/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={
                "Authorization": f"Bearer {self.provider.get()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={
                "receive_id": chat_id,
                "msg_type": "file",
                "content": json.dumps(
                    {"file_key": file_key},
                    ensure_ascii=False,
                ),
            },
            timeout=20,
        )
        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 0:
            raise RuntimeError(
                f"发送身份名单失败: {data.get('msg')} "
                f"(code={data.get('code')})"
            )
