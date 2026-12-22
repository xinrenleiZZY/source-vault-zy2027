# -*- coding: utf-8 -*-
"""企业门户 SSO 与在线身份校验。"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

from fastapi import HTTPException, Request


COOKIE_NAME = "hcc_portal_token"


@dataclass
class PortalConfig:
    api_url: str
    web_url: str
    allowed_roles: set[str]


def safe_internal_path(raw: str | None) -> str:
    path = (raw or "/").strip()
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path


def request_json(url: str, method: str = "GET", payload: dict | None = None,
                 token: str = "", timeout: int = 10) -> dict:
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    # 企业门户偶发重启/网络抖动时，单次等待 10s 仍失败会立刻 503，页面随即显示「服务离线」。
    # 这里对网络错误/502/503/504 做一次短间隔重试（0.4s），可覆盖秒级抖动；401 等业务错误不重试。
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                data = json.loads(raw) if raw else {}
                return data if isinstance(data, dict) else {}
        except urllib.error.HTTPError as exc:
            if exc.code in (502, 503, 504) and attempt == 0:
                last_error = exc
                time.sleep(0.4)
                continue
            detail = ""
            try:
                detail = str((json.loads(exc.read().decode("utf-8", "replace")) or {}).get("detail") or "")
            except (ValueError, OSError):
                pass
            raise HTTPException(
                status_code=401 if exc.code == 401 else 502,
                detail=detail or "企业门户认证请求失败",
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(0.4)
                continue
            raise HTTPException(status_code=503, detail="企业门户暂时不可达") from exc
        except ValueError as exc:
            raise HTTPException(status_code=503, detail="企业门户暂时不可达") from exc
    raise HTTPException(status_code=503, detail="企业门户暂时不可达") from last_error


class PortalAuth:
    def __init__(self, api_url: str, web_url: str, allowed_roles: set[str],
                 me_provider: Callable[[str], dict] | None = None,
                 exchange_provider: Callable[[str], dict] | None = None,
                 iam_api_url: str = "",
                 required_permissions: set[str] | None = None):
        self.api_url = (api_url or "").rstrip("/")
        self.web_url = (web_url or "").rstrip("/")
        self.iam_api_url = (iam_api_url or "").rstrip("/")
        self.allowed_roles = {r.strip().lower() for r in allowed_roles if r.strip()}
        self.required_permissions = {
            p.strip() for p in (required_permissions or set()) if p.strip()
        }
        self._me_provider = me_provider
        self._exchange_provider = exchange_provider

    def exchange(self, code: str) -> dict:
        if self._exchange_provider:
            return self._exchange_provider(code)
        if not self.api_url:
            raise HTTPException(status_code=503, detail="未配置企业门户 API 地址")
        return request_json(
            self.api_url + "/api/auth/sso-exchange",
            method="POST",
            payload={"code": code},
        )

    def fetch_me(self, token: str) -> dict:
        if self._me_provider:
            return self._me_provider(token)
        if not self.api_url:
            raise HTTPException(status_code=503, detail="未配置企业门户 API 地址")
        return request_json(self.api_url + "/api/auth/me", token=token)

    def fetch_permissions(self, token: str) -> list[str]:
        """向主门户 IAM 查询当前账号的有效权限点。"""
        if not self.iam_api_url:
            raise HTTPException(status_code=503, detail="未配置门户 IAM 权限接口")
        data = request_json(
            self.iam_api_url + "/api/v1/iam/auth/me/permissions",
            token=token,
        )
        return [str(code) for code in (data.get("items") or []) if str(code).strip()]

    def token(self, request: Request) -> str:
        authorization = request.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            return authorization[7:].strip()
        return request.cookies.get(COOKIE_NAME, "")

    def user(self, request: Request) -> dict:
        token = self.token(request)
        if not token:
            raise HTTPException(status_code=401, detail="未登录或登录已过期")
        me = self.fetch_me(token)
        roles = []
        for role in me.get("roles") or []:
            value = role.get("role_code") if isinstance(role, dict) else role
            text = str(value or "").strip()
            if text:
                roles.append(text)
        permissions: list[str] | None = None
        if self.required_permissions:
            try:
                permissions = self.fetch_permissions(token)
            except HTTPException as exc:
                # 401/403 是权限版本或身份失效，必须让用户重新登录，不能回退角色；
                # 仅 IAM 暂时不可达时回退旧角色校验。
                if exc.status_code in (401, 403):
                    raise
                permissions = None
        if permissions is not None:
            if "*" not in permissions and not self.required_permissions.intersection(permissions):
                missing = "、".join(sorted(self.required_permissions))
                raise HTTPException(
                    status_code=403,
                    detail="当前账号没有主机资产中心访问权限（缺少权限点：%s）" % missing,
                )
        else:
            # 兼容旧门户：权限接口不可用时按角色兜底（大小写不敏感）。
            if not self.allowed_roles.intersection(role.lower() for role in roles):
                raise HTTPException(
                    status_code=403,
                    detail="当前门户角色无权访问主机资产中心",
                )
        return {
            "id": me.get("id"),
            "username": me.get("username") or "",
            "display_name": me.get("display_name") or me.get("username") or "",
            "avatar_url": me.get("avatar_url"),
            "roles": roles,
            "permissions": permissions or [],
            "token": token,
        }

    def login_url(self, callback_url: str, path: str) -> str:
        callback = callback_url + "?path=" + urllib.parse.quote(path, safe="")
        if not self.web_url:
            raise HTTPException(status_code=503, detail="未配置企业门户网页地址")
        return self.web_url.rstrip("/") + "/login?redirect=" + urllib.parse.quote(
            callback, safe=""
        )
