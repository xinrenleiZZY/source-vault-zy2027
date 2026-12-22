"""Small Redis JSON cache helpers for non-authoritative read models."""
from __future__ import annotations

import json
import os
from typing import Any

_client_instance = None


def _client():
    global _client_instance
    if _client_instance is not None:
        return _client_instance
    try:
        from redis.asyncio import from_url

        _client_instance = from_url(
            os.getenv("REDIS_URL", "redis://redis:6379/0"),
            decode_responses=True,
        )
    except Exception:
        _client_instance = None
    return _client_instance


async def get_json(key: str) -> Any | None:
    client = _client()
    if client is None:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw else None
    except Exception:
        return None


async def set_json(key: str, value: Any, ttl_seconds: int) -> None:
    if ttl_seconds <= 0:
        return
    client = _client()
    if client is None:
        return
    try:
        await client.set(
            key,
            json.dumps(value, separators=(",", ":")),
            ex=ttl_seconds,
        )
    except Exception:
        pass


async def delete(key: str) -> None:
    client = _client()
    if client is None:
        return
    try:
        await client.delete(key)
    except Exception:
        pass
