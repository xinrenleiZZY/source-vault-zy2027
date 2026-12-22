# -*- coding: utf-8 -*-
"""飞书只读/发送客户端：tenant_access_token、读多维表格、群成员、发文本。"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://open.feishu.cn/open-apis"


class FeishuError(RuntimeError):
    pass


class Feishu:
    def __init__(self, app_id: str, secret: str):
        self.app_id = app_id
        self._secret = secret
        self._token = ""
        self._expire_at = 0.0

    # ---------- 底层 ----------
    def _call(self, method: str, path: str, body=None, params=None) -> dict:
        url = BASE + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json; charset=utf-8")
        if self._token:
            req.add_header("Authorization", "Bearer " + self._token)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "ignore")
            try:
                return json.loads(raw)
            except ValueError:
                raise FeishuError(f"HTTP {exc.code}: {raw[:200]}")

    def token(self) -> str:
        if self._token and time.time() < self._expire_at:
            return self._token
        res = self._call("POST", "/auth/v3/tenant_access_token/internal",
                         body={"app_id": self.app_id, "app_secret": self._secret})
        if res.get("code") != 0:
            raise FeishuError(f"鉴权失败 {res.get('code')}: {res.get('msg')}")
        self._token = res["tenant_access_token"]
        self._expire_at = time.time() + int(res.get("expire", 7200)) - 300
        return self._token

    def _get(self, path: str, params=None) -> dict:
        self.token()
        res = self._call("GET", path, params=params)
        if res.get("code") != 0:
            raise FeishuError(f"{path} 失败 {res.get('code')}: {res.get('msg')}")
        return res.get("data") or {}

    # ---------- 业务 ----------
    def records(self, app_token: str, table_id: str) -> list[dict]:
        items: list[dict] = []
        page_token = None
        while True:
            params = {"page_size": 500}
            if page_token:
                params["page_token"] = page_token
            data = self._get(f"/bitable/v1/apps/{app_token}/tables/{table_id}/records", params)
            items.extend(data.get("items") or [])
            if not data.get("has_more"):
                return items
            page_token = data.get("page_token")

    def chat_members(self, chat_id: str) -> list[dict]:
        members: list[dict] = []
        page_token = None
        while True:
            params = {"member_id_type": "open_id", "page_size": 100}
            if page_token:
                params["page_token"] = page_token
            data = self._get(f"/im/v1/chats/{chat_id}/members", params)
            members.extend(data.get("items") or [])
            if not data.get("has_more"):
                return members
            page_token = data.get("page_token")

    def send_text(self, chat_id: str, text: str) -> dict:
        self.token()
        body = {
            "receive_id": chat_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}, ensure_ascii=False),
        }
        res = self._call("POST", "/im/v1/messages", body=body,
                         params={"receive_id_type": "chat_id"})
        if res.get("code") != 0:
            raise FeishuError(f"发送失败 {res.get('code')}: {res.get('msg')}")
        return res.get("data") or {}

    def lookup_user(self, open_id: str) -> dict | None:
        """按 open_id 查通讯录；无权限或已离职返回 None。"""
        self.token()
        res = self._call("GET", f"/contact/v3/users/{open_id}", params={"user_id_type": "open_id"})
        if res.get("code") != 0:
            return None
        return (res.get("data") or {}).get("user") or None
