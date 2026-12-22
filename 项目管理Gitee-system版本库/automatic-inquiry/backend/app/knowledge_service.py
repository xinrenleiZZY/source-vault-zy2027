"""应用层知识库网关与安全发布协调器。"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from . import config, hostcontrol, knowledge_store, store
from .queue import queue


class KnowledgeService:
    def __init__(self) -> None:
        self._publish_event = asyncio.Event()
        self._worker: asyncio.Task | None = None
        self._last_error = ""
        self._last_applied: dict | None = None

    @property
    def remote(self) -> bool:
        return config.HOST_AGENT_REMOTE

    @staticmethod
    async def _direct(fn, *args, **kwargs):
        return await asyncio.to_thread(fn, *args, **kwargs)

    async def health(self) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_health()
        return await self._direct(knowledge_store.health)

    async def catalog(self, include_archived: bool = False) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_catalog(include_archived)
        return await self._direct(lambda: {
            "draft": knowledge_store.draft_catalog(),
            "rules": knowledge_store.list_rules(include_archived=include_archived),
            "sections": knowledge_store.list_sections(),
            "state": knowledge_store.get_state(),
            "pending": knowledge_store.list_publish_requests(status="pending"),
            "versions": knowledge_store.list_versions(30),
        })

    async def create_rule(self, rule: dict, actor: str,
                          expected_revision: int | None = None) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_create_rule(
                rule, actor, expected_revision,
            )
        return {"rule": await self._direct(
            knowledge_store.save_rule, rule, actor=actor, create=True,
            expected_revision=expected_revision,
        )}

    async def update_rule(self, rule_id: str, rule: dict, actor: str,
                          expected_revision: int | None = None) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_update_rule(
                rule_id, rule, actor, expected_revision,
            )
        return {"rule": await self._direct(
            knowledge_store.save_rule, {**rule, "id": rule_id}, actor=actor,
            create=False, expected_revision=expected_revision,
        )}

    async def archive_rule(self, rule_id: str, actor: str, reason: str = "",
                           expected_revision: int | None = None) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_archive_rule(
                rule_id, actor, reason, expected_revision,
            )
        return {"rule": await self._direct(
            knowledge_store.set_rule_archived,
            rule_id, archived=True, actor=actor, reason=reason,
            expected_revision=expected_revision,
        )}

    async def restore_rule(self, rule_id: str, actor: str, reason: str = "",
                           expected_revision: int | None = None) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_restore_rule(
                rule_id, actor, reason, expected_revision,
            )
        return {"rule": await self._direct(
            knowledge_store.set_rule_archived,
            rule_id, archived=False, actor=actor, reason=reason,
            expected_revision=expected_revision,
        )}

    async def delete_rule(self, rule_id: str, actor: str, reason: str = "") -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_delete_rule(rule_id, actor, reason)
        return await self._direct(
            knowledge_store.delete_rule_draft, rule_id, actor=actor, reason=reason,
        )

    async def update_section(self, section: str, item_key: str, value: Any,
                             actor: str, sort_order: int = 100,
                             expected_revision: int | None = None) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_update_section(
                section, item_key, value, actor, sort_order, expected_revision,
            )
        return await self._direct(
            knowledge_store.update_section_item,
            section, item_key, value, sort_order=sort_order, actor=actor,
            expected_revision=expected_revision,
        )

    async def pending(self) -> list[dict]:
        if self.remote:
            return list((await hostcontrol.host_agent.knowledge_pending()).get("items") or [])
        return await self._direct(knowledge_store.list_publish_requests, status="pending")

    async def publish_requests(self, status: str | None = None,
                               limit: int = 50) -> list[dict]:
        if self.remote:
            return list((await hostcontrol.host_agent.knowledge_publish_requests(
                status, limit,
            )).get("items") or [])
        return await self._direct(
            knowledge_store.list_publish_requests, status=status, limit=limit,
        )

    async def request_publish(self, safe_scope: str, actor: str,
                              note: str = "") -> dict:
        if self.remote:
            result = await hostcontrol.host_agent.knowledge_request_publish(
                safe_scope, actor, note,
            )
        else:
            result = {"request": await self._direct(
                knowledge_store.create_publish_request,
                safe_scope=safe_scope, actor=actor, note=note,
            )}
        self.trigger()
        return result

    async def cancel_publish(self, request_id: str, actor: str,
                             reason: str = "") -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_cancel_publish(
                request_id, actor, reason,
            )
        return {"request": await self._direct(
            knowledge_store.cancel_publish_request,
            request_id, actor=actor, reason=reason,
        )}

    async def apply_publish(self, request_id: str, actor: str) -> dict:
        if self.remote:
            return await hostcontrol.host_agent.knowledge_apply_publish(request_id, actor)
        return await self._direct(
            knowledge_store.apply_publish_request, request_id, actor=actor,
        )

    async def versions(self, limit: int = 50) -> list[dict]:
        if self.remote:
            return list((await hostcontrol.host_agent.knowledge_versions(limit)).get("items") or [])
        return await self._direct(knowledge_store.list_versions, limit)

    async def rollback(self, revision_id: int, safe_scope: str, actor: str,
                       note: str = "") -> dict:
        if self.remote:
            result = await hostcontrol.host_agent.knowledge_rollback(
                revision_id, safe_scope, actor, note,
            )
        else:
            result = {"request": await self._direct(
                knowledge_store.create_rollback_request,
                revision_id, safe_scope=safe_scope, actor=actor, note=note,
            )}
        self.trigger()
        return result

    def trigger(self) -> None:
        self._publish_event.set()

    async def attempt_pending(self) -> dict:
        """只在队列安全点检查并应用最早的待发布版本。"""
        requests = await self.pending()
        if not requests:
            return {"applied": False, "reason": "no_pending"}
        async with queue.safety_guard():
            if not queue.idle_in_safety_guard():
                return {"applied": False, "reason": "job_running"}
            # 严格保证发布顺序：前面的申请没满足条件时，不能用后一个越过它。
            request = requests[0]
            if request.get("safe_scope") == "flow" and store.has_running_flow():
                return {
                    "applied": False,
                    "reason": "flow_running",
                    "request_id": request.get("id"),
                }
            applied = await self.apply_publish(
                str(request.get("id") or ""), str(request.get("requested_by") or ""),
            )
            self._last_applied = applied
            store.add_log(
                "info", "knowledge",
                f"知识库已发布 {((applied.get('revision') or {}).get('version') or '')}"
                f"（{request.get('safe_scope')} 安全点）",
            )
            return {"applied": True, **applied}

    async def _publish_loop(self) -> None:
        while True:
            try:
                try:
                    await asyncio.wait_for(
                        self._publish_event.wait(),
                        timeout=config.KB_PUBLISH_POLL_SEC,
                    )
                except asyncio.TimeoutError:
                    pass
                self._publish_event.clear()
                result = await self.attempt_pending()
                self._last_error = ""
                if not result.get("applied") and result.get("reason") != "no_pending":
                    # 不刷日志：等待是正常状态，界面会展示当前阻塞原因。
                    pass
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._last_error = str(exc)
                store.add_log("warn", "knowledge", f"待发布知识库处理失败：{exc}")
                await asyncio.sleep(min(10, config.KB_PUBLISH_POLL_SEC * 2))

    def start(self) -> None:
        if not self._worker or self._worker.done():
            self._worker = asyncio.create_task(
                self._publish_loop(), name="knowledge-publish",
            )

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()
            try:
                await self._worker
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._worker = None

    def status(self) -> dict:
        return {
            "worker_running": bool(self._worker and not self._worker.done()),
            "last_error": self._last_error,
            "last_applied": self._last_applied,
            "at": int(time.time() * 1000),
        }


knowledge_service = KnowledgeService()
