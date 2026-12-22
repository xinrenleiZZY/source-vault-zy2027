from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .app_registry import FeishuApp


class FeishuClient:
    def __init__(
        self,
        app: FeishuApp,
        *,
        base_url: str = "https://open.feishu.cn",
        timeout_seconds: int = 20,
    ):
        self.app = app
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._token: str | None = None
        self._token_expires_at = 0.0

    def tenant_access_token(self, force_refresh: bool = False) -> str:
        if (
            not force_refresh
            and self._token
            and time.monotonic() < self._token_expires_at
        ):
            return self._token
        payload = self.request(
            "POST",
            "/open-apis/auth/v3/tenant_access_token/internal",
            body={"app_id": self.app.app_id, "app_secret": self.app.app_secret},
            authenticated=False,
        )
        if payload.get("code") != 0 or not payload.get("tenant_access_token"):
            raise RuntimeError(
                f"tenant token request failed: {payload.get('code')} {payload.get('msg')}"
            )
        self._token = payload["tenant_access_token"]
        expires_in = int(payload.get("expire", 7200))
        self._token_expires_at = time.monotonic() + max(60, expires_in - 120)
        return self._token

    def request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, str | int | list[str]] | None = None,
        body: dict | None = None,
        authenticated: bool = True,
    ) -> dict:
        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query, doseq=True)
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if authenticated:
            headers["Authorization"] = f"Bearer {self.tenant_access_token()}"
        data = (
            json.dumps(body, ensure_ascii=False).encode("utf-8")
            if body is not None
            else None
        )
        request = urllib.request.Request(
            url,
            data=data,
            headers=headers,
            method=method,
        )
        attempts = 3 if self._retryable(method, path) else 1
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                with urllib.request.urlopen(
                    request,
                    timeout=self.timeout_seconds,
                ) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                response_body = exc.read().decode("utf-8", errors="replace")
                raise RuntimeError(
                    f"Feishu API {self.app.app_key} returned HTTP {exc.code}: "
                    f"{response_body[:1000]}"
                ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt >= attempts:
                    break
                time.sleep(min(4.0, 1.0 * (2 ** (attempt - 1))))
        raise RuntimeError(
            f"cannot reach Feishu API for app {self.app.app_key} "
            f"after {attempts} attempt(s): {last_error}"
        ) from last_error

    @staticmethod
    def _retryable(method: str, path: str) -> bool:
        if method.upper() == "GET":
            return True
        return any(
            marker in path
            for marker in (
                "tenant_access_token",
                "basic_batch",
                "/query",
                "user_daily_shifts/query",
                "user_daily_shift/query",
            )
        )
