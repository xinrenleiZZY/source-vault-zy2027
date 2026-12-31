"""HTTP client for the DSH Host AIS procurement bridge."""

from __future__ import annotations

import uuid
import time
from typing import Any
from urllib.parse import quote

import httpx

from . import config, store


class DSHBridgeError(RuntimeError):
    """Structured error returned by the DSH Bridge or its transport."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 0,
        code: str = "DSH_BRIDGE_ERROR",
        retryable: bool = False,
        request_id: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = int(status_code or 0)
        self.code = str(code or "DSH_BRIDGE_ERROR")
        self.retryable = bool(retryable)
        self.request_id = str(request_id or "")
        self.details = dict(details or {})


class DSHBridgeClient:
    """Thin async client for ``/api/v1/dsh``.

    The token remains server-side and is never included in exception text or
    returned configuration snapshots.
    """

    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        *,
        timeout: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        trace: dict[str, Any] | None = None,
        audit: bool = True,
    ) -> None:
        self.base_url = str(
            base_url if base_url is not None else config.DSH_BRIDGE_BASE_URL
        ).rstrip("/")
        self.token = str(
            token if token is not None else config.DSH_BRIDGE_TOKEN
        )
        self.timeout = float(
            timeout if timeout is not None else config.DSH_BRIDGE_TIMEOUT
        )
        self._transport = transport
        self.trace = dict(trace or {})
        self.audit = bool(audit)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.token)

    def _record_call(
        self,
        *,
        client_request_id: str,
        method: str,
        path: str,
        body: dict[str, Any] | None,
        payload: dict[str, Any] | None,
        error: DSHBridgeError | None,
        status_code: int,
        created_at: int,
        finished_at: int,
        duration_ms: int,
    ) -> None:
        if not self.audit:
            return
        body = body if isinstance(body, dict) else {}
        payload = payload if isinstance(payload, dict) else {}
        scope = body.get("scope") if isinstance(body.get("scope"), dict) else {}
        source = body.get("source") if isinstance(body.get("source"), dict) else {}
        task = (
            body.get("task_context")
            if isinstance(body.get("task_context"), dict)
            else {}
        )
        knowledge = (
            body.get("knowledge_context")
            if isinstance(body.get("knowledge_context"), dict)
            else {}
        )
        response_knowledge = (
            payload.get("knowledge_context")
            if isinstance(payload.get("knowledge_context"), dict)
            else {}
        )
        matched_ids = (
            knowledge.get("matched_rules")
            if isinstance(knowledge.get("matched_rules"), list)
            else []
        )
        if not matched_ids:
            matched_ids = response_knowledge.get("matched_rule_ids") or []
        recovery = payload.get("recovery") if isinstance(payload.get("recovery"), dict) else {}
        error_details = error.details if error else {}
        error_recovery = (
            error_details.get("recovery")
            if isinstance(error_details.get("recovery"), dict) else {}
        )
        recovery_code = (
            recovery.get("reason_code")
            or error_recovery.get("reason_code")
            or error_details.get("reason_code")
            or ""
        )
        try:
            store.record_dsh_call({
                "client_request_id": client_request_id,
                "request_id": payload.get("request_id") or (
                    error.request_id if error else client_request_id
                ),
                "endpoint": str(path or "").lstrip("/"),
                "method": method.upper(),
                "campaign_id": (
                    self.trace.get("campaign_id")
                    or scope.get("campaign_id")
                    or source.get("campaign_id")
                    or task.get("campaign_id")
                ),
                "account_id": (
                    self.trace.get("account_id")
                    or scope.get("account_id")
                    or source.get("account_id")
                    or ""
                ),
                "conv_key": (
                    self.trace.get("conv_key")
                    or scope.get("conv_key")
                    or ""
                ),
                "session_id": payload.get("session_id") or self.trace.get("session_id") or "",
                "analysis_id": (
                    body.get("analysis_id") or payload.get("analysis_id") or ""
                ),
                "reply_id": body.get("reply_id") or payload.get("reply_id") or "",
                "commit_id": body.get("commit_id") or payload.get("commit_id") or "",
                "kb_version": (
                    knowledge.get("kb_version")
                    or response_knowledge.get("kb_version")
                    or ""
                ),
                "sop_version": (
                    knowledge.get("sop_version")
                    or response_knowledge.get("sop_version")
                    or ""
                ),
                "matched_rule_ids": [
                    (
                        item.get("rule_id")
                        if isinstance(item, dict) else str(item)
                    )
                    for item in matched_ids
                    if item
                ],
                "status_code": int(status_code or 0),
                "error_code": error.code if error else "",
                "error_message": str(error) if error else "",
                "retryable": bool(error.retryable) if error else False,
                "recovery_recovered": bool(recovery.get("recovered")),
                "recovery_code": recovery_code,
                "duration_ms": duration_ms,
                "created_at": created_at,
                "finished_at": finished_at,
            })
        except Exception:
            # Audit storage must never hide or replace the DSH transport result.
            pass

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        auth: bool = True,
        request_id: str | None = None,
        idempotency_key: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        if not self.base_url:
            raise DSHBridgeError(
                "DSH Bridge Base URL 未配置",
                code="DSH_BRIDGE_NOT_CONFIGURED",
            )
        if auth and not self.token:
            raise DSHBridgeError(
                "DSH Bridge Token 未配置",
                code="DSH_BRIDGE_NOT_CONFIGURED",
            )

        rid = str(request_id or f"ais-{uuid.uuid4().hex}")
        started_at = int(time.time() * 1000)
        started_clock = time.monotonic()
        headers: dict[str, str] = {
            "Accept": "application/json",
            "X-AIS-Client": "automatic-inquiry-system",
            "X-Request-Id": rid,
            "X-Schema-Version": "1.0",
        }
        if auth:
            headers["Authorization"] = f"Bearer {self.token}"
        if idempotency_key:
            headers["X-Idempotency-Key"] = str(idempotency_key)

        url = f"{self.base_url}/{str(path or '').lstrip('/')}"
        client_kwargs: dict[str, Any] = {
            "timeout": httpx.Timeout(float(timeout or self.timeout)),
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.request(
                    method.upper(),
                    url,
                    headers=headers,
                    json=body if body is not None else None,
                )
        except httpx.TimeoutException as exc:
            error = DSHBridgeError(
                "DSH Bridge 请求超时",
                code="DSH_BRIDGE_TIMEOUT",
                retryable=True,
                request_id=rid,
            )
            self._record_call(
                client_request_id=rid, method=method, path=path, body=body,
                payload=None, error=error, status_code=0,
                created_at=started_at, finished_at=int(time.time() * 1000),
                duration_ms=int((time.monotonic() - started_clock) * 1000),
            )
            raise error from exc
        except httpx.HTTPError as exc:
            # Do not include local request headers or the bearer token.
            error = DSHBridgeError(
                f"DSH Bridge 网络错误：{type(exc).__name__}",
                code="DSH_BRIDGE_UNAVAILABLE",
                retryable=True,
                request_id=rid,
            )
            self._record_call(
                client_request_id=rid, method=method, path=path, body=body,
                payload=None, error=error, status_code=0,
                created_at=started_at, finished_at=int(time.time() * 1000),
                duration_ms=int((time.monotonic() - started_clock) * 1000),
            )
            raise error from exc

        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}

        if response.is_error:
            error = payload.get("error")
            if not isinstance(error, dict):
                error = {}
            error = DSHBridgeError(
                str(error.get("message") or f"DSH Bridge HTTP {response.status_code}"),
                status_code=response.status_code,
                code=str(error.get("code") or f"HTTP_{response.status_code}"),
                retryable=bool(error.get("retryable")),
                request_id=str(payload.get("request_id") or rid),
                details=(
                    error.get("details")
                    if isinstance(error.get("details"), dict)
                    else {}
                ),
            )
            self._record_call(
                client_request_id=rid, method=method, path=path, body=body,
                payload=payload, error=error, status_code=response.status_code,
                created_at=started_at, finished_at=int(time.time() * 1000),
                duration_ms=int((time.monotonic() - started_clock) * 1000),
            )
            raise error
        self._record_call(
            client_request_id=rid, method=method, path=path, body=body,
            payload=payload, error=None, status_code=response.status_code,
            created_at=started_at, finished_at=int(time.time() * 1000),
            duration_ms=int((time.monotonic() - started_clock) * 1000),
        )
        return payload

    async def healthz(self) -> dict[str, Any]:
        return await self._request("GET", "/healthz", auth=False, timeout=10)

    async def readyz(self) -> dict[str, Any]:
        return await self._request("GET", "/readyz", timeout=20)

    async def capabilities(self) -> dict[str, Any]:
        return await self._request("GET", "/capabilities", timeout=20)

    async def create_session(
        self,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST", "/sessions", body=body, request_id=request_id
        )

    async def get_session(self, session_id: str) -> dict[str, Any]:
        sid = quote(str(session_id), safe="")
        return await self._request(
            "GET", f"/sessions/{sid}"
        )

    async def append_messages(
        self,
        session_id: str,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/sessions/{session_id}/messages",
            body=body,
            request_id=request_id,
            idempotency_key=idempotency_key,
        )

    async def analyze(
        self,
        session_id: str,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
        idempotency_key: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/sessions/{session_id}/analyze",
            body=body,
            request_id=request_id,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )

    async def reply(
        self,
        session_id: str,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
        idempotency_key: str | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/sessions/{session_id}/reply",
            body=body,
            request_id=request_id,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )

    async def commit(
        self,
        session_id: str,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/sessions/{session_id}/commits",
            body=body,
            request_id=request_id,
            idempotency_key=idempotency_key,
        )

    async def close_session(
        self,
        session_id: str,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/sessions/{session_id}/close",
            body=body,
            request_id=request_id,
        )

    async def reset_session(
        self,
        session_id: str,
        body: dict[str, Any],
        *,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/sessions/{session_id}/reset",
            body=body,
            request_id=request_id,
        )

    async def get_profile(self, supplier_ref: str) -> dict[str, Any]:
        ref = quote(str(supplier_ref), safe="")
        return await self._request("GET", f"/suppliers/{ref}/profile")

    async def delete_profile(
        self,
        supplier_ref: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        ref = quote(str(supplier_ref), safe="")
        return await self._request(
            "DELETE", f"/suppliers/{ref}/profile", body=body
        )

    async def rebuild_profile(
        self,
        supplier_ref: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        ref = quote(str(supplier_ref), safe="")
        return await self._request(
            "POST", f"/suppliers/{ref}/profile/rebuild", body=body
        )

    async def get_request(self, request_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/requests/{request_id}")
