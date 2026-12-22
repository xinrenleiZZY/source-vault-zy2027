"""飞书发送客户端（clients 层）。

两条通道，可用 SEND_CHANNEL=auto|app|webhook 切换：

- app     ：自建应用，走 tenant_access_token + im/v1/messages，
            可以发到任意已把机器人拉进去的群（chat_id 以 oc_ 开头）。
- webhook ：群自定义机器人 Webhook，配置最简单，但只能发到它所在的群。
- auto    ：优先用 app，其次用 webhook。

本层职责（CR-5.2）：
- 捕获第三方异常并转成领域异常 `FeishuError`（app/exceptions.py）；
- 外部调用设置超时；对可重试的**连接/超时**类异常用 tenacity 退避重试；
- 记录/抛出错误时截断上游原文（≤200 字符），且绝不回显凭据（SR-6）。

注意：发送消息本身**不做自动重试**——上游可能已收到消息，盲目重试会造成重复推送。
token 获取是幂等读操作，允许重试。
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Dict, Optional, Tuple

import requests
from tenacity import (
    Retrying,
    before_sleep_log,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import Settings, settings as default_settings
from app.exceptions import FeishuError
from app.ports import FeishuBot

logger = logging.getLogger("app.feishu")

FEISHU_BASE = "https://open.feishu.cn/open-apis"
TOKEN_URL = f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal"
MESSAGE_URL = f"{FEISHU_BASE}/im/v1/messages"

SNIPPET_LIMIT = 200

_NETWORK_ERRORS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
)

_RETRY = Retrying(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, max=4),
    retry=retry_if_exception_type(_NETWORK_ERRORS),
    before_sleep=before_sleep_log(logger, logging.WARNING),
)


def _snippet(value: Any) -> str:
    """把上游原文截断后再记录，避免日志里出现超长或敏感内容（SR-6）。"""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text[:SNIPPET_LIMIT]


class FeishuClient:
    """带 token 缓存与线程安全的飞书客户端。"""

    def __init__(self, config: Optional[Settings] = None, timeout: float = 15.0):
        self.settings = config or default_settings
        self.timeout = timeout
        self._lock = threading.Lock()
        self._token: str = ""
        self._token_expire_at: float = 0.0
        self._bot_tokens: Dict[int, tuple[str, float]] = {}

    # ─────────────────────── 底层 HTTP ───────────────────────

    def _post_json(
        self,
        url: str,
        *,
        payload: Dict[str, Any],
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None,
        retry: bool = False,
    ) -> Dict[str, Any]:
        """POST 并解析 JSON；网络异常转 FeishuError，可选对连接/超时类异常重试。"""

        def _do() -> requests.Response:
            return requests.post(
                url,
                json=payload,
                params=params,
                headers=headers,
                timeout=timeout if timeout is not None else self.timeout,
            )

        try:
            response = _RETRY(_do) if retry else _do()
            return response.json()
        except _NETWORK_ERRORS as exc:
            raise FeishuError(f"调用飞书接口异常: {exc}") from exc
        except requests.RequestException as exc:
            raise FeishuError(f"调用飞书接口异常: {exc}") from exc
        except ValueError as exc:  # 上游返回非 JSON
            raise FeishuError(f"飞书返回不是合法 JSON: {exc}") from exc

    # ─────────────────────── token ───────────────────────

    def tenant_access_token(
        self, force: bool = False, bot: Optional[FeishuBot] = None
    ) -> str:
        app_id = bot.app_id if bot else self.settings.feishu_app_id
        app_secret = bot.app_secret if bot else self.settings.feishu_app_secret.get_secret_value()
        if not app_id.strip() or not app_secret.strip():
            raise FeishuError("未配置飞书应用凭证 FEISHU_APP_ID / FEISHU_APP_SECRET")
        now = time.time()
        with self._lock:
            if bot is None:
                if not force and self._token and now < self._token_expire_at:
                    return self._token
            else:
                cached = self._bot_tokens.get(bot.id)
                if not force and cached and now < cached[1]:
                    return cached[0]
            data = self._post_json(
                TOKEN_URL,
                payload={
                    "app_id": app_id,
                    "app_secret": app_secret,
                },
                retry=True,
            )
            if data.get("code") != 0:
                raise FeishuError(
                    f"获取 tenant_access_token 失败: {data.get('msg')}",
                    code=data.get("code"),
                    payload=_snippet(data),
                )
            token = str(data.get("tenant_access_token") or "")
            expire = int(data.get("expire") or 7200)
            # 提前 5 分钟过期，避免边界失效
            expire_at = now + max(expire - 300, 60)
            if bot is None:
                self._token = token
                self._token_expire_at = expire_at
            else:
                self._bot_tokens[bot.id] = (token, expire_at)
            return token

    # ─────────────────────── 发送 ───────────────────────

    @staticmethod
    def _receive_id_type(receive_id: str) -> str:
        rid = str(receive_id or "").strip()
        if rid.startswith("oc_"):
            return "chat_id"
        if rid.startswith("ou_"):
            return "open_id"
        if rid.startswith("on_"):
            return "union_id"
        if rid.startswith("u_"):
            return "user_id"
        if "@" in rid:
            return "email"
        return "open_id"

    def send_by_app(
        self,
        receive_id: str,
        msg_type: str,
        content: str,
        *,
        retry_token: bool = True,
        bot: Optional[FeishuBot] = None,
    ) -> Dict[str, Any]:
        """通过自建应用发送，返回飞书 data 部分（含 message_id）"""
        token = self.tenant_access_token(bot=bot)
        rid_type = self._receive_id_type(receive_id)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        }
        data = self._post_json(
            MESSAGE_URL,
            payload={"receive_id": receive_id, "msg_type": msg_type, "content": content},
            params={"receive_id_type": rid_type},
            headers=headers,
        )

        code = data.get("code")
        if code == 0:
            return data.get("data") or {}
        # token 失效时强制刷新重试一次
        if retry_token and code in (99991663, 99991664, 99991665):
            self.tenant_access_token(force=True, bot=bot)
            return self.send_by_app(
                receive_id, msg_type, content, retry_token=False, bot=bot
            )
        raise FeishuError(
            f"飞书返回错误: {data.get('msg')} (code: {code})",
            code=code,
            payload=_snippet(data),
        )

    def send_by_webhook(
        self, msg_type: str, content: str, *, bot: Optional[FeishuBot] = None
    ) -> Dict[str, Any]:
        """通过群自定义机器人 Webhook 发送"""
        url = bot.webhook_url if bot else self.settings.feishu_webhook_url.get_secret_value()
        if not url:
            raise FeishuError("未配置群机器人 FEISHU_WEBHOOK_URL")
        parsed = json.loads(content)
        body: Dict[str, Any] = {"msg_type": msg_type}
        if msg_type == "text":
            body["content"] = {"text": parsed.get("text", "")}
        elif msg_type == "post":
            body["content"] = {"post": parsed}
        else:  # interactive 卡片
            body["msg_type"] = "interactive"
            body["card"] = parsed
        data = self._post_json(url, payload=body)
        if data.get("code") in (0, None) and data.get("StatusCode") in (0, None):
            return data
        raise FeishuError(
            f"群机器人返回错误: {data.get('msg') or data.get('StatusMessage')}",
            code=data.get("code") or data.get("StatusCode"),
            payload=_snippet(data),
        )

    # ─────────────────────── 统一入口 ───────────────────────

    def resolve_channel(
        self,
        receive_id: str,
        channel: Optional[str] = None,
        bot: Optional[FeishuBot] = None,
    ) -> str:
        want = str(channel or (bot.channel if bot else self.settings.channel) or "auto").strip().lower()
        if want in ("app", "webhook"):
            return want
        app_ready = bool(
            (bot.app_id and bot.app_secret)
            if bot
            else (self.settings.app_ready)
        )
        webhook_ready = bool(
            bot.webhook_url if bot else self.settings.webhook_ready
        )
        if app_ready:
            return "app"
        if webhook_ready:
            return "webhook"
        raise FeishuError(
            "没有可用的发送通道：请配置 FEISHU_APP_ID/FEISHU_APP_SECRET 或 FEISHU_WEBHOOK_URL"
        )

    def send(
        self,
        receive_id: str,
        msg_type: str,
        content: str,
        *,
        channel: Optional[str] = None,
        bot: Optional[FeishuBot] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        """返回 (实际使用的通道, 飞书原始响应)"""
        used = self.resolve_channel(receive_id, channel, bot)
        if used == "app":
            if not receive_id:
                raise FeishuError("使用应用通道时ReceiveID不能为空")
            return used, self.send_by_app(receive_id, msg_type, content, bot=bot)
        return used, self.send_by_webhook(msg_type, content, bot=bot)


client = FeishuClient()

__all__ = ["FeishuClient", "FeishuError", "client"]
