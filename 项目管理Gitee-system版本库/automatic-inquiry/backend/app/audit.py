"""Audit request helpers and automatic operation-audit middleware."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import time
from typing import Any

from fastapi import Request

from . import audit_context, config, store


_AUDITED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_SKIP_PREFIXES = (
    "/api/health",
    "/api/audit/visits",
    "/api/internal/",
)


def client_ip(request: Request) -> str:
    """Resolve the browser IP from the direct client or a trusted reporting hop."""
    return _choose_client_ip(
        reported=request.headers.get("x-ais-client-ip"),
        forwarded=request.headers.get("x-forwarded-for"),
        real_ip=request.headers.get("x-real-ip"),
        fallback=request.client.host if request.client else "",
        signature=request.headers.get("x-ais-client-ip-signature", ""),
    )


class OperationAuditMiddleware:
    """Record every browser-facing API request, including read-only GET calls.

    Domain endpoints still write their descriptive business audit rows. This
    middleware adds the complete request-level trail (method, path, status and
    duration), which is especially useful for calls that never mutate data.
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
            method in _AUDITED_METHODS
            and path.startswith("/api/")
            and not path.startswith(_SKIP_PREFIXES)
        )
        context: dict[str, Any] = {
            "method": method,
            "path": path,
            "ip": _scope_client_ip(scope),
            "username": "",
            "display_name": "",
            "user_agent": _scope_header(scope, "user-agent")[:500],
            "generic_audit_recorded": False,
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
            if should_audit and not context.get("generic_audit_recorded"):
                _record_generic_audit(
                    context,
                    status_code=status_code,
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                    exception=True,
                )
                context["generic_audit_recorded"] = True
            raise
        finally:
            if should_audit and not context.get("generic_audit_recorded"):
                _record_generic_audit(
                    context,
                    status_code=status_code,
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                    exception=False,
                )
            audit_context.clear_request()


def _scope_client_ip(scope: dict[str, Any]) -> str:
    client = scope.get("client") or ()
    return _choose_client_ip(
        reported=_scope_header(scope, "x-ais-client-ip"),
        forwarded=_scope_header(scope, "x-forwarded-for"),
        real_ip=_scope_header(scope, "x-real-ip"),
        fallback=str(client[0] if client else ""),
        signature=_scope_header(scope, "x-ais-client-ip-signature"),
    )


def _scope_header(scope: dict[str, Any], name: str) -> str:
    for raw_key, raw_value in scope.get("headers") or []:
        key = raw_key.decode("latin-1") if isinstance(raw_key, bytes) else str(raw_key)
        if key.lower() != name:
            continue
        value = raw_value.decode("latin-1") if isinstance(raw_value, bytes) else str(raw_value)
        return value.strip()
    return ""


def _normalized_ip(
    value: Any,
    *,
    reject_loopback: bool = False,
    strict: bool = False,
) -> str:
    raw = str(value or "").split(",", 1)[0].strip()
    if not raw:
        return ""
    try:
        address = ipaddress.ip_address(raw)
    except ValueError:
        return "" if strict else raw[:128]
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if address.is_unspecified or (reject_loopback and address.is_loopback):
        return ""
    return str(address)


def _choose_client_ip(
    *,
    reported: Any,
    forwarded: Any,
    real_ip: Any,
    fallback: Any,
    signature: Any = "",
) -> str:
    # Docker Desktop / WSL port forwarding collapses the peer to 127.0.0.1 or
    # the bridge gateway. The browser-side host-agent probe reports the address
    # observed without that NAT layer; when present it is the best available IP.
    browser_reported = _verified_reported_ip(
        reported,
        signature,
    )
    if browser_reported:
        return browser_reported
    for candidate in (forwarded, real_ip, fallback):
        normalized = _normalized_ip(candidate)
        if normalized:
            return normalized
    return ""


def _verified_reported_ip(reported: Any, signature: Any) -> str:
    normalized = _normalized_ip(
        reported,
        reject_loopback=True,
        strict=True,
    )
    secret = str(config.HOST_AGENT_TOKEN or "")
    provided = str(signature or "").strip()
    if not normalized or not secret or not provided:
        return ""
    expected = hmac.new(
        secret.encode("utf-8"),
        f"ais-client-ip:{normalized}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return normalized if hmac.compare_digest(provided, expected) else ""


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
                "user_agent": context.get("user_agent") or "",
            },
            f"error:{status}" if failed else f"ok:{status}",
            ip=str(context.get("ip") or ""),
        )
    except Exception:
        # Logging must never turn an otherwise successful business mutation into
        # a failed HTTP request.
        return
