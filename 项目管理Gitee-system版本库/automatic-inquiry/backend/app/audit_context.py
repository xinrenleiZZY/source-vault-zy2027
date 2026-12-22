"""Request-scoped audit metadata shared by dependencies and the audit middleware.

The context is intentionally dependency-free so ``store.add_audit`` can read it
without creating a circular import.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any


_AUDIT_CONTEXT: ContextVar[dict[str, Any] | None] = ContextVar(
    "ais_audit_context",
    default=None,
)


def bind_request(context: dict[str, Any]) -> None:
    _AUDIT_CONTEXT.set(context)


def clear_request() -> None:
    _AUDIT_CONTEXT.set(None)


def current_request() -> dict[str, Any] | None:
    return _AUDIT_CONTEXT.get()


def note_actor(user: dict[str, Any]) -> None:
    context = current_request()
    if context is None:
        return
    context["username"] = str(user.get("username") or "").strip()
    context["display_name"] = str(
        user.get("display_name") or context["username"]
    ).strip()
    context["user_id"] = user.get("id")


def note_manual_audit() -> None:
    context = current_request()
    if context is not None:
        context["manual_audit"] = True
