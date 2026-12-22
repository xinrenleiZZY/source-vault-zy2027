"""Audit request helpers and automatic operation-audit middleware."""

from __future__ import annotations

import time
from typing import Any

from fastapi import Request

from . import audit_context, store


_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_SKIP_PREFIXES = (
    "/api/audit/visits",
    "/api/auth/",
    "/api/internal/",
    "/api/notifications/",
)


def client_ip(request: Request) -> str:
    """Prefer reverse-proxy forwarding headers, then the socket peer."""
    forwarded = str(request.headers.get("x-forwarded-for") or "").strip()
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first[:128]
    real_ip = str(request.headers.get("x-real-ip") or "").strip()
    if real_ip:
        return real_ip[:128]
    return str(request.client.host if request.client else "")[:128]


class OperationAuditMiddleware:
    """Record mutating API calls that do not already create a domain audit row.

    Most business endpoints call ``store.add_audit`` with a descriptive action.
    For those calls this middleware only contributes the client IP and skips a
    second generic row. Failed requests and newer endpoints that forgot an
    explicit audit call are still captured.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "")
        should_audit = (
            method in _MUTATING_METHODS
            and path.startswith("/api/")
            and not path.startswith(_SKIP_PREFIXES)
        )
        context: dict[str, Any] = {
            "method": method,
            "path": path,
            "ip": _scope_client_ip(scope),
            "username": "",
            "display_name": "",
            "manual_audit": False,
        }
        audit_context.bind_request(context)
        started = time.monotonic()
        status_code: int | None = None

        async def capture_status(message) -> None:
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status") or 0)
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        except BaseException:
            if should_audit and not context.get("manual_audit"):
                _record_generic_audit(
                    context,
                    status_code=status_code,
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                    exception=True,
                )
                context["manual_audit"] = True
            raise
        finally:
            if should_audit and not context.get("manual_audit"):
                _record_generic_audit(
                    context,
                    status_code=status_code,
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                    exception=False,
                )
            audit_context.clear_request()


def _scope_client_ip(scope: dict[str, Any]) -> str:
    def text(value: Any) -> str:
        if isinstance(value, bytes):
            return value.decode("latin-1")
        return str(value or "")

    headers = {
        text(key).lower(): text(value)
        for key, value in (scope.get("headers") or [])
    }
    forwarded = headers.get("x-forwarded-for", "").strip()
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first[:128]
    real_ip = headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip[:128]
    client = scope.get("client") or ()
    return str(client[0] if client else "")[:128]


def _record_generic_audit(
    context: dict[str, Any],
    *,
    status_code: int | None,
    elapsed_ms: int,
    exception: bool,
) -> None:
    status = int(status_code or 0)
    failed = exception or status == 0 or status >= 400
    try:
        store.add_audit(
            str(context.get("username") or ""),
            "api.request",
            {
                "method": context.get("method"),
                "path": context.get("path"),
                "status": status or None,
                "elapsed_ms": elapsed_ms,
            },
            f"error:{status}" if failed else f"ok:{status}",
            ip=str(context.get("ip") or ""),
        )
    except Exception:
        # Logging must never turn an otherwise successful business mutation into
        # a failed HTTP request.
        return
