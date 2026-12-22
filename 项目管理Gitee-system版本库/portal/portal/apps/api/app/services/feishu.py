"""飞书 OAuth 身份交换和机器人主动消息。"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger("portal-api.feishu")

FEISHU_BASE = "https://open.feishu.cn/open-apis"
FEISHU_ACCOUNTS_BASE = "https://accounts.feishu.cn/open-apis"

APP_ID = os.getenv("FEISHU_APP_ID", "").strip()
APP_SECRET = os.getenv("FEISHU_APP_SECRET", "").strip()
OAUTH_ENABLED = os.getenv("FEISHU_OAUTH_ENABLED", "false").lower() in {
    "1",
    "true",
    "yes",
    "on",
}
PUBLIC_BASE = (
    os.getenv("PORTAL_PUBLIC_BASE_URL", "").strip()
    or os.getenv("PORTAL_PUBLIC_BASE", "").strip()
).rstrip("/")
REDIRECT_URI = (
    os.getenv("FEISHU_REDIRECT_URI", "").strip()
    or f"{PUBLIC_BASE}/api/feishu/oauth/callback"
)

_tenant_token = ""
_tenant_token_exp = 0.0


@dataclass
class FeishuResult:
    ok: bool
    code: str
    message: str = ""


def oauth_ready() -> bool:
    return bool(APP_ID and APP_SECRET and REDIRECT_URI and OAUTH_ENABLED)


def build_authorize_url(state: str) -> str:
    query = urllib.parse.urlencode(
        {
            "app_id": APP_ID,
            "redirect_uri": REDIRECT_URI,
            "state": state,
        }
    )
    return f"{FEISHU_ACCOUNTS_BASE}/authen/v1/authorize?{query}"


def _request_json_sync(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    body = None
    request_headers = {"Accept": "application/json", **(headers or {})}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(
        url,
        data=body,
        headers=request_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"code": exc.code, "msg": raw[:500]}
        raise RuntimeError(
            f"飞书接口 HTTP {exc.code}: {data.get('msg') or data.get('message') or raw[:200]}"
        ) from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("飞书接口返回了非 JSON 响应") from exc


async def _request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 15,
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _request_json_sync,
        method,
        url,
        headers=headers,
        payload=payload,
        timeout=timeout,
    )


async def tenant_access_token() -> str:
    global _tenant_token, _tenant_token_exp
    if _tenant_token and time.time() < _tenant_token_exp - 120:
        return _tenant_token
    if not APP_ID or not APP_SECRET:
        raise RuntimeError("未配置 FEISHU_APP_ID / FEISHU_APP_SECRET")
    data = await _request_json(
        "POST",
        f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal",
        payload={"app_id": APP_ID, "app_secret": APP_SECRET},
    )
    if data.get("code") != 0 or not data.get("tenant_access_token"):
        raise RuntimeError(
            f"获取 tenant_access_token 失败: {data.get('msg')} (code={data.get('code')})"
        )
    _tenant_token = data["tenant_access_token"]
    _tenant_token_exp = time.time() + int(data.get("expire") or 7200)
    return _tenant_token


async def send_text_to_open_id(open_id: str, text: str) -> FeishuResult:
    if not open_id:
        return FeishuResult(False, "no_open_id", "用户未绑定飞书")
    try:
        token = await tenant_access_token()
        data = await _request_json(
            "POST",
            f"{FEISHU_BASE}/im/v1/messages?{urllib.parse.urlencode({'receive_id_type': 'open_id'})}",
            headers={"Authorization": f"Bearer {token}"},
            payload={
                "receive_id": open_id,
                "msg_type": "text",
                "content": json.dumps({"text": text}, ensure_ascii=False),
            },
        )
        if data.get("code") != 0:
            return FeishuResult(
                False,
                "send_failed",
                f"飞书发送失败: {data.get('msg')} (code={data.get('code')})",
            )
        return FeishuResult(True, "sent")
    except Exception as exc:
        logger.warning("send Feishu open_id message failed: %s", exc)
        return FeishuResult(False, "send_failed", str(exc))


async def exchange_oauth_code(code: str) -> dict[str, Any]:
    """用 OAuth code 换取用户身份；仅返回 open_id 等身份字段。"""
    if not APP_ID or not APP_SECRET:
        raise RuntimeError("未配置飞书应用凭据")

    user_access_token = ""
    user_data: dict[str, Any] = {}
    try:
        token_data = await _request_json(
            "POST",
            f"{FEISHU_BASE}/authen/v2/oauth/token",
            payload={
                "grant_type": "authorization_code",
                "client_id": APP_ID,
                "client_secret": APP_SECRET,
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
        )
        token_body = token_data.get("data") if isinstance(token_data.get("data"), dict) else token_data
        user_access_token = str(token_body.get("access_token") or "")
    except Exception as exc:
        logger.info("Feishu OAuth v2 exchange failed, trying v1: %s", exc)

    if not user_access_token:
        app_token_data = await _request_json(
            "POST",
            f"{FEISHU_BASE}/auth/v2/app_access_token/internal",
            payload={"app_id": APP_ID, "app_secret": APP_SECRET},
        )
        app_access_token = str(app_token_data.get("app_access_token") or "")
        if not app_access_token:
            raise RuntimeError(f"获取 app_access_token 失败: {app_token_data.get('msg')}")
        token_data = await _request_json(
            "POST",
            f"{FEISHU_BASE}/authen/v1/access_token",
            headers={"Authorization": f"Bearer {app_access_token}"},
            payload={"grant_type": "authorization_code", "code": code},
        )
        token_body = token_data.get("data") if isinstance(token_data.get("data"), dict) else token_data
        user_access_token = str(token_body.get("access_token") or "")
        if token_data.get("code") not in (None, 0) and not user_access_token:
            raise RuntimeError(f"换取 user_access_token 失败: {token_data.get('msg')}")
        user_data = token_body

    if not user_access_token:
        raise RuntimeError("飞书 OAuth 未返回 user_access_token")

    if not user_data.get("open_id"):
        info = await _request_json(
            "GET",
            f"{FEISHU_BASE}/authen/v1/user_info",
            headers={"Authorization": f"Bearer {user_access_token}"},
        )
        if info.get("code") not in (None, 0):
            raise RuntimeError(f"获取飞书用户信息失败: {info.get('msg')}")
        user_data = info.get("data") if isinstance(info.get("data"), dict) else info

    open_id = str(user_data.get("open_id") or "")
    if not open_id:
        raise RuntimeError("飞书用户信息缺少 open_id")
    return user_data
