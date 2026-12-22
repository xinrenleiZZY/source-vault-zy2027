"""独立功能服务的统一 HTTP 客户端。"""
from __future__ import annotations

import uuid
from typing import Any

import requests
from fastapi import HTTPException


class ModuleClient:
    """封装模块服务的地址、Token、超时和错误转换。"""

    def __init__(self, name: str, base_url: str, token: str = "", timeout: float = 30.0):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-Request-ID": uuid.uuid4().hex,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        headers = {**self._headers(), **kwargs.pop("headers", {})}
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                timeout=self.timeout,
                **kwargs,
            )
        except requests.Timeout as exc:
            raise HTTPException(status_code=504, detail=f"{self.name}响应超时") from exc
        except requests.RequestException as exc:
            raise HTTPException(status_code=502, detail=f"{self.name}不可用: {exc}") from exc

        if response.status_code in (401, 403):
            raise HTTPException(status_code=502, detail=f"{self.name}认证失败")
        if response.status_code >= 500:
            detail = self._error_detail(response)
            raise HTTPException(
                status_code=502,
                detail=f"{self.name}返回 {response.status_code}: {detail}",
            )
        if response.status_code >= 400:
            raise HTTPException(
                status_code=response.status_code,
                detail=self._error_detail(response),
            )
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=f"{self.name}返回了非 JSON 响应") from exc

    @staticmethod
    def _error_detail(response: requests.Response) -> str:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                detail = payload.get("detail") or payload.get("message")
                if detail:
                    return str(detail)
            return str(payload)[:500]
        except ValueError:
            return (response.text or f"HTTP {response.status_code}")[:500]

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> Any:
        return self.request("PUT", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Any:
        return self.request("DELETE", path, **kwargs)
