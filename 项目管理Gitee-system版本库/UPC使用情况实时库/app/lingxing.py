"""领星 ERP UPC 管理接口客户端

两种数据通道（优先代理通道，未配置时回退 Cookie 直连）：

1) 代理通道（推荐，本项目当前使用）：
   PROXY_API_BASE 指向已配置的领星 API 网关，例如 http://192.168.40.194:7788
   - POST /api/user/login 获取 user_token
   - POST /api/proxy，url=领星接口完整地址，method="GET"，body 传上游分页参数
     （用 url 直传而非 api_name，避免接口库中文名匹配/编码不稳定）
   - 只读列表 / search_code 精确查询，不涉及任何写备注操作

2) Cookie 直连通道（备选）：领星内部接口
    GET /api/module/listingPublish/upc.manager/getList
    字段：commodity_code / code_type / is_used / is_used_desc / use_time /
          remark / gmt_create / use_user_name / created_user_name / id
"""

from __future__ import annotations

import asyncio
import logging
from typing import List, Optional
from urllib.parse import unquote

import httpx

from app.config import settings

logger = logging.getLogger("upc.lingxing")
UPC_LIST_URL_FULL = (
    "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList"
)


def parse_cookie(cookie: str) -> dict:
    """把 Cookie 字符串解析成 name->value 字典"""
    pairs: dict = {}
    for part in cookie.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        key, _, value = part.partition("=")
        pairs[key.strip()] = value.strip()
    return pairs


def build_headers(cookie: str) -> dict:
    """构造领星内部接口请求头（会话信息从 Cookie 提取，也可用环境变量覆盖）"""
    pairs = parse_cookie(cookie)
    token = (
        pairs.get("auth-token")
        or pairs.get("authToken")
        or pairs.get("token")
        or ""
    )
    token = unquote(token)
    company_id = settings.lingxing_company_id or pairs.get("company_id", "")
    uid = settings.lingxing_uid or pairs.get("uid", "")
    env_key = pairs.get("env_key", "huizhixin")

    headers = {
        "accept": "application/json, text/plain, */*",
        "ak-client-type": "web",
        "ak-origin": "https://huizhixin.lingxing.com",
        "x-ak-env-key": env_key,
        "x-ak-language": "zh",
        "x-ak-platform": "1",
        "x-ak-request-source": "erp",
        "x-ak-version": "3.8.9.3.0.005",
        "x-ak-zid": "1",
        "referer": "https://huizhixin.lingxing.com/erp/upcManage",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/151.0.0.0 Safari/537.36"
        ),
        "Cookie": cookie,
    }
    if token:
        headers["auth-token"] = token
    if company_id:
        headers["x-ak-company-id"] = company_id
    if uid:
        headers["x-ak-uid"] = uid
    return headers


def _extract_list(data: dict) -> List[dict]:
    """容错提取 data 下的列表（兼容 list/page_list/records 等）"""
    d = data.get("data") or {}
    if isinstance(d, list):
        return d
    if not isinstance(d, dict):
        return []
    for key in ("list", "page_list", "records", "rows", "items", "data"):
        val = d.get(key)
        if isinstance(val, list):
            return val
    return []


async def _login_proxy(client: httpx.AsyncClient) -> dict:
    """代理登录：返回请求头（X-User-Id / X-User-Token）"""
    if not (settings.proxy_api_user_id and settings.proxy_api_password):
        raise RuntimeError(
            "未配置 PROXY_API_USER_ID / PROXY_API_PASSWORD：无法登录领星代理"
        )
    try:
        resp = await client.post(
            f"{settings.proxy_api_base}/api/user/login",
            json={
                "user_id": settings.proxy_api_user_id,
                "password": settings.proxy_api_password,
            },
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise RuntimeError(f"领星代理登录失败: {exc}") from exc

    if not data.get("success") or not data.get("user_token"):
        raise RuntimeError(
            f"领星代理登录未成功: success={data.get('success')} "
            f"message={data.get('message')}"
        )
    return {
        "X-User-Id": str(settings.proxy_api_user_id),
        "X-User-Token": str(data["user_token"]),
    }


async def _fetch_page_proxy(
    client: httpx.AsyncClient, headers: dict, offset: int, length: int
) -> tuple[List[dict], int]:
    """代理翻页：body 即上游 getList 参数，返回 (data, total)"""
    payload = {
        "url": UPC_LIST_URL_FULL,
        "method": "GET",
        "body": {
            "offset": offset,
            "length": length,
            "search_date_type": 1,
            "sort_field": "gmt_create",
            "sort_type": "desc",
            "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
        },
    }
    try:
        resp = await client.post(
            f"{settings.proxy_api_base}/api/proxy",
            json=payload,
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise RuntimeError(f"领星代理 UPC 列表请求失败: {exc}") from exc

    if not data.get("success"):
        raise RuntimeError(
            f"领星代理返回异常: success={data.get('success')} "
            f"message={data.get('message')}"
        )
    items = data.get("data") or []
    try:
        total = int(data.get("total") or 0)
    except (TypeError, ValueError):
        total = 0
    return items, total


async def fetch_upc_all_proxy(max_items: int = 200000) -> List[dict]:
    """通过代理通道分页拉取领星 UPC 全量（只读）"""
    if not settings.proxy_api_base:
        raise RuntimeError("未配置 PROXY_API_BASE：无法使用代理通道")

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        auth_headers = await _login_proxy(client)
        all_items: List[dict] = []
        page_size = 100
        offset = 0
        total = 0
        while offset < max_items:
            items, total = await _fetch_page_proxy(
                client, auth_headers, offset, page_size
            )
            all_items.extend(items)
            logger.info(
                "[UPC代理] 已拉取 %s/%s（本页 %s）",
                len(all_items),
                total or "?",
                len(items),
            )
            if not items or len(items) < page_size or len(all_items) >= total:
                break
            offset += page_size
            await asyncio.sleep(0.2)
    logger.info("[UPC代理] 拉取完成，共 %s 条", len(all_items))
    return all_items


async def fetch_upc_all_direct(max_items: int = 200000) -> List[dict]:
    """Cookie 直连通道分页拉取领星 UPC 全量（备选，只读 GET）"""
    cookie = settings.lingxing_cookie
    if not cookie:
        raise RuntimeError(
            "未配置 LINGXING_COOKIE：请登录领星后复制请求 Cookie 到环境变量"
        )

    headers = build_headers(cookie)
    client_kwargs: dict = {"headers": headers, "timeout": httpx.Timeout(30.0)}
    if settings.lingxing_proxy:
        client_kwargs["proxy"] = settings.lingxing_proxy

    all_items: List[dict] = []
    page_size = 20
    offset = 0
    total = 0
    async with httpx.AsyncClient(**client_kwargs) as client:
        while offset < max_items:
            params = {
                "offset": offset,
                "length": page_size,
                "search_date_type": 1,
                "sort_field": "gmt_create",
                "sort_type": "desc",
                "req_time_sequence": "/api/module/listingPublish/upc.manager/getList$$7",
            }
            try:
                resp = await client.get(settings.lingxing_upc_list_url, params=params)
                resp.raise_for_status()
            except Exception as exc:
                raise RuntimeError(f"领星接口请求失败: {exc}") from exc

            try:
                data = resp.json()
            except Exception as exc:
                raise RuntimeError(f"领星接口响应不是 JSON: {resp.text[:200]}") from exc

            code = str(data.get("code"))
            if code not in ("0", "1"):
                raise RuntimeError(
                    f"领星接口返回异常: code={data.get('code')} msg={data.get('msg')}"
                )

            items = _extract_list(data)
            all_items.extend(items)
            d = data.get("data") or {}
            if isinstance(d, dict):
                total = int(d.get("total") or 0)

            logger.info(
                "[UPC] 已拉取 %s/%s（本页 %s）", len(all_items), total or "?", len(items)
            )
            if not items or len(items) < page_size or len(all_items) >= total:
                break
            offset += page_size
            await asyncio.sleep(0.3)

    logger.info("[UPC] 拉取完成，共 %s 条", len(all_items))
    return all_items


async def fetch_upc_all(max_items: int = 200000) -> List[dict]:
    """拉取 UPC 全量：代理通道优先，Cookie 直连为备选"""
    if settings.proxy_api_base:
        return await fetch_upc_all_proxy(max_items=max_items)
    return await fetch_upc_all_direct(max_items=max_items)


def normalize_upsert_item(item: dict) -> dict:
    """统一 UPC 记录字段（remark 空白转 NULL）"""
    remark = str(item.get("remark") or "").strip() or None
    return {
        "commodity_code": str(item.get("commodity_code") or "").strip(),
        "lingxing_id": item.get("id"),
        "code_type": str(item.get("code_type") or "UPC").strip(),
        "is_used": 1 if str(item.get("is_used")) in ("1", "True", "true") else 0,
        "is_used_desc": str(item.get("is_used_desc") or "").strip() or "未使用",
        "remark": remark,
        "use_time": item.get("use_time"),
        "gmt_create": item.get("gmt_create"),
        "use_user_name": item.get("use_user_name"),
        "created_user_name": item.get("created_user_name"),
    }
