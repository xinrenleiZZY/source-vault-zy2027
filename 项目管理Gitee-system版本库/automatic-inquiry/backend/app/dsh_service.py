"""AIS-owned DSH session orchestration, approved facts and rebuild state."""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

from . import store
from .dsh_bridge import DSHBridgeClient, DSHBridgeError


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def session_key_for_scope(scope: dict[str, Any]) -> str:
    return "sha256:" + hashlib.sha256(
        canonical_json(scope).encode("utf-8")
    ).hexdigest()


def _title_part(value: Any, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    text = text.replace("[", "").replace("]", "")
    return text[:limit].strip()


def build_dsh_session_title(
    *,
    account_id: str,
    task_short_no: str,
    task_name: str,
    supplier_name: str,
) -> str:
    """Build ``[AIS][NO1][#inquiry049] 弹弓 · 神鹰户外用品厂``."""
    account = _title_part(account_id or "no1", 16).upper()
    short = _title_part(task_short_no or "#inquiry", 64)
    if not short.startswith("#"):
        short = "#" + short
    task = _title_part(task_name or "未命名任务", 60)
    supplier = _title_part(supplier_name or "未知客户", 80)
    prefix = f"[AIS][{account}][{short}] {task} · {supplier}"
    return prefix[:200].rstrip()


class DSHService:
    """Business-facing orchestration around the stateless DSH HTTP client.

    AIS owns the mapping, revision, approved facts and recovery replay data.
    DSH remains replaceable because every session can be reconstructed from
    these records plus the canonical quote/message ledger.
    """

    def __init__(
        self,
        *,
        client: DSHBridgeClient | None = None,
        client_factory=None,
    ) -> None:
        self._client = client
        self._client_factory = client_factory or DSHBridgeClient

    def _client_for(self, trace: dict[str, Any]) -> DSHBridgeClient:
        if self._client is not None:
            return self._client
        return self._client_factory(trace=trace)

    def _mapping(self, campaign_id: int, conv_key: str) -> dict[str, Any]:
        mapping = store.get_dsh_session(campaign_id, conv_key)
        if not mapping or not mapping.get("session_id"):
            raise DSHBridgeError(
                "当前任务会话尚未建立 DSH session",
                code="DSH_SESSION_NOT_MAPPED",
            )
        return mapping

    def _trace(
        self,
        campaign_id: int,
        conv_key: str,
        mapping: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "campaign_id": int(campaign_id),
            "account_id": str(mapping.get("account_id") or ""),
            "conv_key": str(conv_key),
            "session_id": str(mapping.get("session_id") or ""),
        }

    def _save_response_state(
        self,
        mapping: dict[str, Any],
        response: dict[str, Any],
        *,
        knowledge_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        recovery = response.get("recovery")
        recovered = isinstance(recovery, dict) and recovery.get("recovered") is True
        knowledge = (
            knowledge_context
            if isinstance(knowledge_context, dict)
            else {}
        )
        summary = (
            response.get("knowledge_context")
            if isinstance(response.get("knowledge_context"), dict)
            else {}
        )
        now = int(time.time() * 1000)
        response_status = str(response.get("status") or "")
        session_status = (
            response_status
            if response_status in {"active", "closed", "paused"}
            else str(mapping.get("status") or "active")
        )
        saved = store.save_dsh_session({
            **mapping,
            "session_id": str(response.get("session_id") or mapping.get("session_id") or ""),
            "revision": int(response.get("revision") or mapping.get("revision") or 0),
            "status": session_status,
            "kb_version": str(
                knowledge.get("kb_version")
                or summary.get("kb_version")
                or mapping.get("kb_version")
                or ""
            ),
            "sop_version": str(
                knowledge.get("sop_version")
                or summary.get("sop_version")
                or mapping.get("sop_version")
                or ""
            ),
            "recovery_count": int(mapping.get("recovery_count") or 0) + (1 if recovered else 0),
            "last_recovery_at": now if recovered else mapping.get("last_recovery_at"),
            "updated_at": now,
        })
        return saved

    async def ensure_session(
        self,
        *,
        campaign_id: int,
        conv_key: str,
        account_id: str,
        scope: dict[str, Any],
        supplier_ref: str,
        title: str | None = None,
        policy: dict[str, Any] | None = None,
        ttl_seconds: int = 2_592_000,
    ) -> dict[str, Any]:
        session_key = session_key_for_scope(scope)
        existing = store.get_dsh_session(campaign_id, conv_key)
        if (
            existing
            and existing.get("session_id")
            and existing.get("session_key") == session_key
            and existing.get("status") == "active"
        ):
            return existing

        now = int(time.time() * 1000)
        client = self._client_for({
            "campaign_id": campaign_id,
            "account_id": account_id,
            "conv_key": conv_key,
        })
        create_body = {
            "schema_version": "1.0",
            "session_key": session_key,
            "session_type": "task",
            "scope": scope,
            "supplier_ref": supplier_ref,
            "policy": policy or {
                "strict_evidence": True,
                "allow_cross_product_memory": False,
                "max_reply_chars": 120,
                "response_language": "zh-CN",
            },
            "ttl_seconds": int(ttl_seconds),
        }
        if title:
            create_body["title"] = str(title)[:200]
        response = await client.create_session(create_body)
        return store.save_dsh_session({
            "campaign_id": campaign_id,
            "conv_key": conv_key,
            "account_id": account_id,
            "session_key": session_key,
            "session_id": response.get("session_id"),
            "title": str(response.get("title") or title or ""),
            "revision": int(response.get("revision") or 0),
            "status": response.get("status") or "active",
            "supplier_ref": supplier_ref,
            "kb_version": "",
            "sop_version": "",
            "recovery_count": 0,
            "last_recovery_at": None,
            "created_at": now,
            "updated_at": now,
        })

    async def append_messages(
        self,
        campaign_id: int,
        conv_key: str,
        body: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        mapping = self._mapping(campaign_id, conv_key)
        payload = {
            **body,
            "schema_version": "1.0",
            "expected_revision": int(mapping["revision"]),
        }
        response = await self._client_for(
            self._trace(campaign_id, conv_key, mapping)
        ).append_messages(
            str(mapping["session_id"]),
            payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )
        self._save_response_state(mapping, response)
        return response

    async def analyze(
        self,
        campaign_id: int,
        conv_key: str,
        body: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        mapping = self._mapping(campaign_id, conv_key)
        payload = {
            **body,
            "schema_version": "1.0",
            "expected_revision": int(mapping["revision"]),
        }
        knowledge = (
            payload.get("knowledge_context")
            if isinstance(payload.get("knowledge_context"), dict)
            else None
        )
        response = await self._client_for(
            self._trace(campaign_id, conv_key, mapping)
        ).analyze(
            str(mapping["session_id"]),
            payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )
        self._save_response_state(
            mapping, response, knowledge_context=knowledge,
        )
        return response

    async def reply(
        self,
        campaign_id: int,
        conv_key: str,
        body: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        mapping = self._mapping(campaign_id, conv_key)
        payload = {
            **body,
            "schema_version": "1.0",
            "expected_revision": int(mapping["revision"]),
        }
        knowledge = (
            payload.get("knowledge_context")
            if isinstance(payload.get("knowledge_context"), dict)
            else None
        )
        response = await self._client_for(
            self._trace(campaign_id, conv_key, mapping)
        ).reply(
            str(mapping["session_id"]),
            payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )
        self._save_response_state(
            mapping, response, knowledge_context=knowledge,
        )
        return response

    async def commit(
        self,
        campaign_id: int,
        conv_key: str,
        body: dict[str, Any],
        *,
        approved_facts: list[dict[str, Any]] | None = None,
        idempotency_key: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        mapping = self._mapping(campaign_id, conv_key)
        payload = {
            **body,
            "schema_version": "1.0",
            "expected_revision": int(mapping["revision"]),
        }
        response = await self._client_for(
            self._trace(campaign_id, conv_key, mapping)
        ).commit(
            str(mapping["session_id"]),
            payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
        )
        self._save_response_state(mapping, response)
        if approved_facts:
            store.save_dsh_approved_facts(
                campaign_id,
                conv_key,
                approved_facts,
                analysis_id=str(payload.get("analysis_id") or ""),
            )
        return response

    async def reset_session(
        self,
        campaign_id: int,
        conv_key: str,
        *,
        reason: str,
        keep_supplier_profile: bool = True,
    ) -> dict[str, Any]:
        mapping = self._mapping(campaign_id, conv_key)
        response = await self._client_for(
            self._trace(campaign_id, conv_key, mapping)
        ).reset_session(
            str(mapping["session_id"]),
            {
                "schema_version": "1.0",
                "expected_revision": int(mapping["revision"]),
                "reason": str(reason or "ais_reset"),
                "keep_supplier_profile": bool(keep_supplier_profile),
            },
        )
        return self._save_response_state(mapping, response)

    def rebuild_context(
        self,
        campaign_id: int,
        conv_key: str,
    ) -> dict[str, Any]:
        """Return AIS canonical state used to rebuild a lost DSH context."""
        mapping = self._mapping(campaign_id, conv_key)
        return {
            "session": mapping,
            "approved_facts": store.list_dsh_approved_facts(
                campaign_id, conv_key,
            ),
            "session_mapping_required": False,
        }
