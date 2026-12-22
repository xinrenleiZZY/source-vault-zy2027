# -*- coding: utf-8 -*-
"""HCC Agent HTTP 客户端：仅使用 Python 标准库。"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int = 0, detail: str = ""):
        super().__init__(message)
        self.status = status
        self.detail = detail


def normalize_server(server: str) -> str:
    value = (server or "").strip().rstrip("/")
    if value and not value.lower().startswith(("http://", "https://")):
        value = "http://" + value
    return value


def _request(server: str, path: str, payload: dict | None = None,
             headers: dict | None = None, timeout: int = 15) -> dict:
    base = normalize_server(server)
    if not base:
        raise ApiError("未配置服务器地址")
    body = None
    all_headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        all_headers["Content-Type"] = "application/json; charset=utf-8"
    all_headers.update(headers or {})
    req = urllib.request.Request(base + path, data=body, headers=all_headers,
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            detail = str((json.loads(raw) or {}).get("detail") or raw)
        except ValueError:
            detail = raw
        raise ApiError("服务器返回 HTTP %s：%s" % (exc.code, detail),
                       status=exc.code, detail=detail) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ApiError("无法连接服务器：%s" % exc) from exc


def register(server: str, payload: dict, agent_token: str = "",
             register_token: str = "") -> dict:
    headers = {}
    if agent_token:
        headers["X-Agent-Token"] = agent_token
    if register_token:
        headers["X-Register-Token"] = register_token
    return _request(server, "/api/agent/register", payload, headers)


def push(server: str, payload: dict, agent_token: str) -> dict:
    return _request(server, "/api/agent/push", payload,
                    {"X-Agent-Token": agent_token}, timeout=30)


def heartbeat(server: str, payload: dict, agent_token: str) -> dict:
    return _request(server, "/api/agent/heartbeat", payload,
                    {"X-Agent-Token": agent_token}, timeout=20)


def submit_return_request(server: str, payload: dict, token: str) -> dict:
    """提交设备归还申请（设备归还 / 离职设备归还）。"""
    return _request(server, "/api/agent/return-request", payload,
                    {"X-Agent-Token": token}, timeout=20)


def get_return_request(server: str, fingerprint: str, token: str) -> dict:
    """查询该机器最近一条归还申请：{"item": {...} | null}。"""
    path = "/api/agent/return-request?fingerprint=" + urllib.parse.quote(
        str(fingerprint or ""))
    return _request(server, path, headers={"X-Agent-Token": token}, timeout=20)


def public_departments(server: str, timeout: int = 8) -> list:
    """GET /api/public/departments（免认证）→ 部门名称列表（按服务端排序）。

    返回 [] 表示服务端暂无部门；网络/接口错误抛 ApiError（调用方用缓存/内置默认兜底）。
    """
    data = _request(server, "/api/public/departments", timeout=timeout)
    items = (data or {}).get("items")
    if items is None:
        return []
    if not isinstance(items, list):
        raise ApiError("部门列表格式异常", status=0, detail=repr(items)[:120])
    names = []
    for item in items:
        if isinstance(item, dict):
            name = item.get("name")
        else:
            name = item
        text = str(name or "").strip()
        if text and text not in names:
            names.append(text)
    return names


def agent_state(server: str, fingerprint: str, token: str,
                timeout: int = 8) -> dict:
    """GET /api/agent/state?fingerprint=…（机器令牌鉴权）→ 托盘状态机数据。

    返回字段见 3.6 契约 B 节：绑定状态/归还状态/归还类型/归还申请时间/待验收/
    需要重新登录/服务器时间。失败抛 ApiError。
    """
    path = "/api/agent/state?fingerprint=" + urllib.parse.quote(
        str(fingerprint or ""))
    return _request(server, path, headers={"X-Agent-Token": token}, timeout=timeout)


def app_version(server: str, target: str = "agent") -> dict:
    return _request(server, "/api/version?target=" + urllib.parse.quote(target))


def overview(server: str, token: str) -> dict:
    return _request(server, "/api/overview", headers={"Authorization": "Bearer " + token})


def portal_login(portal_api: str, username: str, password: str) -> dict:
    return _request(
        portal_api,
        "/api/auth/login",
        {"username": username, "password": password},
        timeout=20,
    )


def portal_select_tenant(portal_api: str, ticket: str, tenant_id: int) -> dict:
    """多租户账号登录后，用 tenant_ticket 选择租户并换取 access_token。"""
    return _request(
        portal_api,
        "/api/v1/iam/auth/select-tenant",
        {"ticket": ticket, "tenant_id": int(tenant_id)},
        timeout=20,
    )


def portal_me(portal_api: str, token: str) -> dict:
    return _request(
        portal_api,
        "/api/auth/me",
        headers={"Authorization": "Bearer " + token},
    )


def download(server: str, path: str, destination: str, token: str = "") -> str:
    base = normalize_server(server)
    headers = {"Accept": "application/octet-stream"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as response:
        with open(destination, "wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
    return destination
