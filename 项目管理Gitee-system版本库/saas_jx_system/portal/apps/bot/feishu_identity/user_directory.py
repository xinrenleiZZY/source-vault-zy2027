"""通过飞书通讯录批量获取基础资料。"""
from __future__ import annotations

import time

import requests

from .token_provider import TenantTokenProvider


def lookup_users(
    open_ids: list[str],
    provider: TenantTokenProvider,
    api_base: str,
    timeout: float = 8.0,
) -> dict[str, dict]:
    unique = list(dict.fromkeys(item.strip() for item in open_ids if item.strip()))
    if not unique:
        return {}
    results: dict[str, dict] = {}
    chunks = [unique[index:index + 10] for index in range(0, len(unique), 10)]
    for index, chunk in enumerate(chunks):
        results.update(_lookup_user_batch(chunk, provider, api_base, timeout))
        if index < len(chunks) - 1:
            # 飞书 basic_batch 限频 5 次/秒，批次间主动留出间隔
            time.sleep(0.22)
    return results


def _lookup_user_batch(
    open_ids: list[str],
    provider: TenantTokenProvider,
    api_base: str,
    timeout: float,
) -> dict[str, dict]:
    for attempt in range(3):
        resp = requests.post(
            f"{api_base.rstrip('/')}/contact/v3/users/basic_batch",
            params={"user_id_type": "open_id"},
            headers={
                "Authorization": f"Bearer {provider.get(force=attempt > 0)}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={"user_ids": open_ids},
            timeout=timeout,
        )
        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt < 2:
                time.sleep(0.3 * (attempt + 1))
                continue
        try:
            data = resp.json()
        except ValueError as exc:
            raise RuntimeError(
                f"查询飞书用户姓名失败: HTTP {resp.status_code}"
            ) from exc
        if data.get("code") == 0:
            users = (data.get("data") or {}).get("users") or []
            result: dict[str, dict] = {}
            requested = set(open_ids)
            for item in users:
                matched = next(
                    (
                        str(item.get(field) or "")
                        for field in ("open_id", "user_id", "union_id")
                        if str(item.get(field) or "") in requested
                    ),
                    "",
                )
                if matched:
                    result[matched] = item
            return result
        if attempt < 2 and data.get("code") in (99991400, 99991401):
            time.sleep(0.3 * (attempt + 1))
            continue
        raise RuntimeError(
            "查询飞书用户姓名失败: "
            f"{data.get('msg') or data.get('message') or '未知错误'} "
            f"(code={data.get('code')}, HTTP {resp.status_code})"
        )
    raise RuntimeError("查询飞书用户姓名失败")


def lookup_group_member(
    chat_id: str,
    open_id: str,
    provider: TenantTokenProvider,
    api_base: str,
    timeout: float = 8.0,
) -> dict:
    """通讯录权限未开通时，从当前群成员列表读取姓名。"""
    if not chat_id or not open_id:
        return {}
    page_token = ""
    for _ in range(10):
        params = {
            "member_id_type": "open_id",
            "page_size": 100,
        }
        if page_token:
            params["page_token"] = page_token
        resp = requests.get(
            f"{api_base.rstrip('/')}/im/v1/chats/{chat_id}/members",
            params=params,
            headers={"Authorization": f"Bearer {provider.get()}"},
            timeout=timeout,
        )
        try:
            data = resp.json()
        except ValueError as exc:
            raise RuntimeError(
                f"查询群成员失败: HTTP {resp.status_code}"
            ) from exc
        if data.get("code") != 0:
            raise RuntimeError(
                "查询群成员失败: "
                f"{data.get('msg') or data.get('message') or '未知错误'} "
                f"(code={data.get('code')}, HTTP {resp.status_code})"
            )
        body = data.get("data") or {}
        for item in body.get("items") or []:
            if str(item.get("member_id") or "") == open_id:
                return {
                    "open_id": open_id,
                    "name": str(item.get("name") or ""),
                }
        if not body.get("has_more"):
            break
        page_token = str(body.get("page_token") or "")
        if not page_token:
            break
    return {}


def list_group_members(
    chat_id: str,
    provider: TenantTokenProvider,
    api_base: str,
    timeout: float = 8.0,
) -> list[dict]:
    if not chat_id:
        return []
    members: list[dict] = []
    page_token = ""
    for _ in range(100):
        params = {
            "member_id_type": "open_id",
            "page_size": 100,
        }
        if page_token:
            params["page_token"] = page_token
        resp = requests.get(
            f"{api_base.rstrip('/')}/im/v1/chats/{chat_id}/members",
            params=params,
            headers={"Authorization": f"Bearer {provider.get()}"},
            timeout=timeout,
        )
        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 0:
            raise RuntimeError(
                "采集群成员失败: "
                f"{data.get('msg') or data.get('message') or '未知错误'} "
                f"(code={data.get('code')}, HTTP {resp.status_code})"
            )
        body = data.get("data") or {}
        for item in body.get("items") or []:
            open_id = str(item.get("member_id") or item.get("open_id") or "")
            if not open_id:
                continue
            members.append({
                "open_id": open_id,
                "name": str(item.get("name") or ""),
                "tenant_key": str(item.get("tenant_key") or ""),
            })
        if not body.get("has_more"):
            break
        page_token = str(body.get("page_token") or "")
        if not page_token:
            break
    return members
