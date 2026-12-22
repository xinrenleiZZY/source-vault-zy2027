"""群监控服务代理。

主系统保留原来的 /api/monitor/* 路径，服务模式下在路由匹配前统一转发到
monitor-service。这样前端页面无需改动。
"""
from __future__ import annotations

import os
import uuid

import requests
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

router = APIRouter(
    prefix="/api/monitor",
    tags=["采购部-群监控（独立服务）"],
)

BASE_URL = os.getenv("MONITOR_SERVICE_URL", "http://monitor-service:8000").rstrip("/")
TOKEN = os.getenv("MONITOR_SERVICE_TOKEN", "")
TIMEOUT = float(os.getenv("MONITOR_SERVICE_TIMEOUT", "120"))
METHODS = ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"]


def _error_detail(response: requests.Response) -> str:
    try:
        payload = response.json()
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("message")
            if detail:
                return str(detail)
    except ValueError:
        pass
    return (response.text or f"HTTP {response.status_code}")[:500]


async def _proxy(request: Request, path: str = "") -> Response:
    target = f"{BASE_URL}/api/monitor"
    if path:
        target += f"/{path}"

    headers = {"X-Request-ID": uuid.uuid4().hex}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    for name in ("accept", "content-type"):
        value = request.headers.get(name)
        if value:
            headers[name.title()] = value

    body = await request.body()
    try:
        upstream = await run_in_threadpool(
            requests.request,
            request.method,
            target,
            headers=headers,
            params=list(request.query_params.multi_items()),
            data=body if body else None,
            timeout=TIMEOUT,
            allow_redirects=False,
        )
    except requests.Timeout as exc:
        raise HTTPException(status_code=504, detail="群监控模块响应超时") from exc
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"群监控模块不可用: {exc}") from exc

    if upstream.status_code in (401, 403):
        raise HTTPException(status_code=502, detail="群监控模块认证失败")
    if upstream.status_code >= 500:
        raise HTTPException(status_code=502, detail=_error_detail(upstream))

    response_headers = {}
    for name in ("content-type", "content-disposition"):
        value = upstream.headers.get(name)
        if value:
            response_headers[name] = value
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )


@router.api_route("", methods=METHODS)
async def proxy_root(request: Request):
    return await _proxy(request)


@router.api_route("/{path:path}", methods=METHODS)
async def proxy_path(path: str, request: Request):
    return await _proxy(request, path)
