"""采购进度独立服务客户端。"""
from __future__ import annotations

import os
from typing import Any

from app.core.http import ModuleClient


def _build_client() -> ModuleClient:
    return ModuleClient(
        name="采购进度模块",
        base_url=os.getenv("PURCHASE_SERVICE_URL", "http://purchase-service:8000"),
        token=os.getenv("PURCHASE_SERVICE_TOKEN", ""),
        timeout=float(os.getenv("PURCHASE_SERVICE_TIMEOUT", "30")),
    )


class PurchaseServiceClient:
    def __init__(self) -> None:
        self._client = _build_client()

    def health(self) -> dict[str, Any]:
        return self._client.get("/health")

    def meta(self) -> dict[str, Any]:
        return self._client.get("/meta")

    def scheduler_status(self) -> dict[str, Any]:
        return self._client.get("/api/purchase/scheduler/status")

    def start_scheduler(self) -> dict[str, Any]:
        return self._client.post("/api/purchase/scheduler/start")

    def stop_scheduler(self) -> dict[str, Any]:
        return self._client.post("/api/purchase/scheduler/stop")

    def start_task(self, slot: str) -> dict[str, Any]:
        return self._client.post(f"/api/purchase/scheduler/tasks/{slot}/start")

    def stop_task(self, slot: str) -> dict[str, Any]:
        return self._client.post(f"/api/purchase/scheduler/tasks/{slot}/stop")

    def trigger(self, slot: str, dry_run: bool = False) -> dict[str, Any]:
        return self._client.post(
            "/api/purchase/trigger",
            params={"slot": slot, "dry_run": "true" if dry_run else "false"},
        )

    def list_logs(self, limit: int = 20) -> dict[str, Any]:
        return self._client.get("/api/purchase/logs", params={"limit": limit})

    def log_detail(self, log_id: int) -> dict[str, Any]:
        return self._client.get(f"/api/purchase/logs/{log_id}")

    def list_persons(self) -> list[dict[str, Any]]:
        return self._client.get("/api/purchase/persons")

    def create_person(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._client.post("/api/purchase/persons", json=data)

    def update_person(self, person_id: int, data: dict[str, Any]) -> dict[str, Any]:
        return self._client.put(f"/api/purchase/persons/{person_id}", json=data)

    def delete_person(self, person_id: int) -> dict[str, Any]:
        return self._client.delete(f"/api/purchase/persons/{person_id}")


purchase_client = PurchaseServiceClient()
