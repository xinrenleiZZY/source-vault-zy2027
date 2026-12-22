"""开发部日常问题记录服务客户端。"""
from __future__ import annotations

import os
from typing import Any

from app.core.http import ModuleClient


class KfwClient:
    def __init__(self) -> None:
        self._client = ModuleClient(
            name="开发部问题记录模块",
            base_url=os.getenv("KFW_SERVICE_URL", "http://kfw-service:6200"),
            timeout=float(os.getenv("KFW_SERVICE_TIMEOUT", "120")),
        )
        self._token = os.getenv("KFW_SERVICE_TOKEN", "")

    def _headers(self) -> dict[str, str]:
        return {"X-KFW-Token": self._token} if self._token else {}

    def health(self) -> dict[str, Any]:
        return self._client.get("/health")

    def module_meta(self) -> dict[str, Any]:
        return self._client.get("/meta")

    def task_meta(self) -> dict[str, Any]:
        return self._client.get("/api/kfw/meta")

    def config(self) -> dict[str, Any]:
        return self._client.get("/api/kfw/config", headers=self._headers())

    def update_config(self, content: str, revision: str) -> dict[str, Any]:
        return self._client.put(
            "/api/kfw/config",
            json={"content": content, "revision": revision},
            headers=self._headers(),
        )

    def run_task(
        self,
        task: str,
        *,
        date: str | None = None,
        refresh_roster: bool = False,
        dry_run: bool | None = None,
        async_mode: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if date:
            payload["date"] = date
        if refresh_roster:
            payload["refresh_roster"] = True
        if dry_run is not None:
            payload["dry_run"] = dry_run
        return self._client.post(
            f"/api/kfw/tasks/{task}/run",
            params={"async": "true" if async_mode else "false"},
            json=payload,
            headers=self._headers(),
        )

    def task_log(self, task: str, lines: int = 200) -> dict[str, Any]:
        return self._client.get(
            f"/api/kfw/tasks/{task}/log",
            params={"lines": lines},
            headers=self._headers(),
        )

    def schedules(self) -> dict[str, Any]:
        return self._client.get("/api/kfw/schedules", headers=self._headers())

    def update_schedule(self, task: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._client.put(
            f"/api/kfw/schedules/{task}",
            json=patch,
            headers=self._headers(),
        )


kfw_client = KfwClient()
