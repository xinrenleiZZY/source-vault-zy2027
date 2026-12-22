"""一次性短信验证码通道。

验证码只保存在进程内存中，并由入队作业消费一次。作业表、日志和审计只记录
随机引用号，不记录验证码本身。后续接入短信/邮件/消息机器人渠道时，只需调用
`put_code()` 或使用已验证码提交 API。
"""

from __future__ import annotations

import asyncio
import secrets
import time

_CODES: dict[str, dict] = {}
_WAITERS: dict[str, asyncio.Queue] = {}
_TTL_MS = 5 * 60 * 1000


def _cleanup(now: int | None = None) -> None:
    stamp = int(now if now is not None else time.time() * 1000)
    for reference, item in list(_CODES.items()):
        if int(item.get("expires_at") or 0) <= stamp:
            _CODES.pop(reference, None)


def put_code(account_id: str, code: str) -> tuple[str, bool]:
    value = str(code or "").strip()
    if not value.isdigit() or not (4 <= len(value) <= 10):
        raise ValueError("验证码应为 4～10 位数字")
    now = int(time.time() * 1000)
    _cleanup(now)
    reference = "vc_" + secrets.token_urlsafe(18)
    _CODES[reference] = {
        "account_id": str(account_id),
        "code": value,
        "created_at": now,
        "expires_at": now + _TTL_MS,
    }
    waiter = _WAITERS.get(str(account_id))
    delivered = bool(waiter is not None)
    if waiter is not None:
        waiter.put_nowait(reference)
    return reference, delivered


def consume_code(reference: str, account_id: str) -> str:
    now = int(time.time() * 1000)
    _cleanup(now)
    item = _CODES.pop(str(reference), None)
    if not item:
        raise ValueError("验证码引用不存在或已过期")
    if str(item.get("account_id")) != str(account_id):
        raise ValueError("验证码引用与账户不匹配")
    return str(item["code"])


async def wait_for_code(account_id: str, timeout_sec: float = 300) -> str:
    """启动作业等待外部渠道提交验证码，返回一次性引用。"""
    key = str(account_id)
    waiter = _WAITERS.setdefault(key, asyncio.Queue())
    try:
        return str(await asyncio.wait_for(waiter.get(), timeout=max(1, timeout_sec)))
    finally:
        if waiter.empty() and _WAITERS.get(key) is waiter:
            _WAITERS.pop(key, None)


def has_waiter(account_id: str) -> bool:
    return str(account_id) in _WAITERS

