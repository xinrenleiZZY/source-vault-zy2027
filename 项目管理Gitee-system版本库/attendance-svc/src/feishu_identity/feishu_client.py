from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .config import FeishuApiConfig


@dataclass(slots=True)
class FeishuName:
    open_id: str
    user_id: str | None
    zh_cn: str | None
    fallback_name: str | None

    @property
    def display_name(self) -> str | None:
        return self.zh_cn or self.fallback_name


class FeishuNameClient:
    def __init__(self, config: FeishuApiConfig):
        self.config = config
        self._token: str | None = None
        self._token_expires_at = 0.0

    def _post_json(
        self,
        path: str,
        payload: dict,
        token: str | None = None,
        query: dict[str, str] | None = None,
    ) -> dict:
        url = self.config.base_url.rstrip("/") + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=self.config.timeout_seconds,
            ) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Feishu API returned HTTP {exc.code}: {body[:500]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"cannot reach Feishu API: {exc}") from exc

    def tenant_access_token(self) -> str:
        if self._token and time.monotonic() < self._token_expires_at:
            return self._token
        app_id = os.environ.get(self.config.app_id_env)
        app_secret = os.environ.get(self.config.app_secret_env)
        if not app_id or not app_secret:
            raise ValueError(
                f"missing environment variables "
                f"{self.config.app_id_env}/{self.config.app_secret_env}"
            )
        payload = self._post_json(
            self.config.token_path,
            {"app_id": app_id, "app_secret": app_secret},
        )
        if payload.get("code") != 0 or not payload.get("tenant_access_token"):
            raise RuntimeError(
                f"tenant token request failed: "
                f"{payload.get('code')} {payload.get('msg')}"
            )
        self._token = payload["tenant_access_token"]
        expires_in = int(payload.get("expire", 7200))
        self._token_expires_at = time.monotonic() + max(60, expires_in - 120)
        return self._token

    def fetch_names(self, open_ids: list[str]) -> dict[str, FeishuName]:
        results: dict[str, FeishuName] = {}
        batch_size = max(1, min(10, self.config.batch_size))
        delay = 1.0 / max(1, self.config.requests_per_second)
        for offset in range(0, len(open_ids), batch_size):
            chunk = open_ids[offset : offset + batch_size]
            payload = self._post_json(
                self.config.user_basic_batch_path,
                {"user_ids": chunk},
                token=self.tenant_access_token(),
                query={"user_id_type": "open_id"},
            )
            if payload.get("code") != 0:
                raise RuntimeError(
                    f"basic_batch failed: {payload.get('code')} {payload.get('msg')}"
                )
            users = payload.get("data", {}).get("users", [])
            by_request = set(chunk)
            for user in users:
                user_id = str(user.get("user_id", "")).strip()
                if user_id not in by_request:
                    continue
                i18n = user.get("i18n_name") or {}
                results[user_id] = FeishuName(
                    open_id=user_id,
                    user_id=str(user.get("user_id") or "").strip() or None,
                    zh_cn=str(i18n.get("zh_cn") or "").strip() or None,
                    fallback_name=str(user.get("name") or "").strip() or None,
                )
            if offset + batch_size < len(open_ids):
                time.sleep(delay)
        return results
