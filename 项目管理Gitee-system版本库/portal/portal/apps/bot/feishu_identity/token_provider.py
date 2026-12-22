"""飞书 tenant_access_token 缓存与刷新。"""
from __future__ import annotations

import threading
import time

import requests


class TenantTokenProvider:
    def __init__(
        self,
        app_id: str,
        app_secret: str,
        api_base: str,
        timeout: float = 8.0,
    ) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self._token = ""
        self._expires_at = 0.0
        self._lock = threading.Lock()

    def get(self, force: bool = False) -> str:
        with self._lock:
            if not force and self._token and time.time() < self._expires_at - 120:
                return self._token
            if not self.app_id or not self.app_secret:
                raise RuntimeError("未配置飞书应用凭据")
            resp = requests.post(
                f"{self.api_base}/auth/v3/tenant_access_token/internal",
                json={"app_id": self.app_id, "app_secret": self.app_secret},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("code") != 0 or not data.get("tenant_access_token"):
                raise RuntimeError(
                    "获取 tenant_access_token 失败: "
                    f"{data.get('msg') or data.get('message')} "
                    f"(code={data.get('code')})"
                )
            self._token = str(data["tenant_access_token"])
            self._expires_at = time.time() + int(data.get("expire") or 7200)
            return self._token
