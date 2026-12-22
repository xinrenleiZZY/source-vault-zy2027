"""Redis-backed one-time SSO authorization codes with a bounded local fallback."""
from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import time
from typing import Any

from app.iam.settings import get_settings

TTL_SECONDS = 60
KEY_PREFIX = "iam:sso:code:"
_GETDEL = (
    "local v=redis.call('GET',KEYS[1]);"
    "if v then redis.call('DEL',KEYS[1]) end;"
    "return v"
)

_memory_codes: dict[str, tuple[float, str]] = {}
_memory_lock = asyncio.Lock()


def _key(code: str) -> str:
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    return f"{KEY_PREFIX}{digest}"


async def _redis_client():
    try:
        from redis.asyncio import from_url

        return from_url(get_settings().redis_url, decode_responses=True)
    except Exception:
        return None


async def issue_sso_code(payload: dict[str, Any]) -> str:
    code = secrets.token_urlsafe(32)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    client = await _redis_client()
    if client is not None:
        try:
            async with client:
                await client.set(_key(code), raw, ex=TTL_SECONDS)
            return code
        except Exception:
            pass

    async with _memory_lock:
        now = time.time()
        expired = [key for key, (expires_at, _) in _memory_codes.items() if expires_at <= now]
        for key in expired:
            _memory_codes.pop(key, None)
        _memory_codes[code] = (now + TTL_SECONDS, raw)
    return code


async def take_sso_code(code: str) -> dict[str, Any] | None:
    key = _key(code)
    client = await _redis_client()
    if client is not None:
        try:
            async with client:
                raw = await client.eval(_GETDEL, 1, key)
            if raw:
                return json.loads(raw)
        except Exception:
            pass

    async with _memory_lock:
        item = _memory_codes.pop(code, None)
    if item is None or item[0] <= time.time():
        return None
    return json.loads(item[1])
