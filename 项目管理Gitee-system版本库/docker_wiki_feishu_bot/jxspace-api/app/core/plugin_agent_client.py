"""jxspace-api 到受控 plugin-agent 的 HTTP 客户端。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import requests

from .http import ModuleClient


class PluginAgentRuntime:
    """把插件构建和容器生命周期委托给唯一持有 Docker Socket 的 agent。"""

    def __init__(
        self,
        base_url: str,
        token: str = "",
        *,
        request_timeout: float = 900.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.request_timeout = request_timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["X-Plugin-Agent-Token"] = self.token
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        try:
            response = requests.request(
                method,
                f"{self.base_url}/{path.lstrip('/')}",
                headers=self._headers(),
                json=payload,
                timeout=timeout or self.request_timeout,
            )
        except requests.RequestException as exc:
            raise RuntimeError("插件部署节点不可用") from exc
        try:
            body = response.json()
        except ValueError:
            body = {}
        if not response.ok:
            detail = body.get("detail") if isinstance(body, dict) else ""
            raise RuntimeError(
                f"插件部署节点返回 {response.status_code}: {detail or response.text[:300]}"
            )
        return body

    def build_image(
        self,
        *,
        source: Path,
        image_ref: str,
        plugin_id: str,
        release_id: str,
    ) -> Any:
        del source
        from .plugin_releases import BuiltArtifact

        payload = self._request(
            "POST",
            "/build",
            payload={
                "plugin_id": plugin_id,
                "release_id": release_id,
                "image_ref": image_ref,
            },
        )
        return BuiltArtifact(
            image_ref=str(payload["image_ref"]),
            image_id=str(payload["image_id"]),
        )

    def run_container(
        self,
        *,
        name: str,
        image_ref: str,
        plugin_id: str,
        release_id: str,
        environment: dict[str, str],
        volumes: dict[str, dict[str, str]],
    ) -> Any:
        from .plugin_releases import RuntimeContainer

        payload = self._request(
            "POST",
            "/containers",
            payload={
                "name": name,
                "image_ref": image_ref,
                "plugin_id": plugin_id,
                "release_id": release_id,
                "environment": environment,
                "volumes": volumes,
            },
        )
        return RuntimeContainer(
            container_id=str(payload["container_id"]),
            name=str(payload["name"]),
        )

    def container_status(self, container_id: str) -> str:
        payload = self._request(
            "GET",
            f"/containers/{container_id}/status",
            timeout=20,
        )
        return str(payload.get("status") or "missing")

    def container_logs(self, container_id: str) -> str:
        payload = self._request(
            "GET",
            f"/containers/{container_id}/logs",
            timeout=30,
        )
        return str(payload.get("logs") or "")

    def system_logs(self, *, tail: int = 250) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/system-logs?tail={max(1, min(int(tail), 500))}",
            timeout=60,
        )

    def rebuild_web(self) -> dict[str, Any]:
        return self._request(
            "POST",
            "/web/rebuild",
            timeout=900,
        )

    def stop_and_remove(self, container_id: str) -> bool:
        payload = self._request(
            "DELETE",
            f"/containers/{container_id}?stop=true",
            timeout=30,
        )
        return bool(payload.get("removed"))

    def remove_container(self, container_id: str) -> bool:
        payload = self._request(
            "DELETE",
            f"/containers/{container_id}?stop=false",
            timeout=30,
        )
        return bool(payload.get("removed"))

    def check_health(
        self,
        *,
        base_url: str,
        token: str,
        timeout: float = 3.0,
    ) -> dict[str, Any]:
        return ModuleClient(
            name="插件候选版本",
            base_url=base_url,
            token=token,
            timeout=timeout,
        ).get("/health")

    def restart_container(self, name: str, timeout: int = 30) -> dict[str, str]:
        payload = self._request(
            "POST",
            f"/restart/{name}",
            timeout=max(timeout, 30),
        )
        return {
            "container": str(payload.get("container") or name),
            "status": str(payload.get("status") or "ok"),
        }

    def available(self) -> bool:
        try:
            self._request("GET", "/health", timeout=3)
            return True
        except RuntimeError:
            return False
