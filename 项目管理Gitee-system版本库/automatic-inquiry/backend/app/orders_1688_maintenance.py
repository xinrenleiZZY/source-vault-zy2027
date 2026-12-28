"""1688 账户 mtop token 定时体检与缺失刷新。"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from . import accounts, config, store
from .orders_1688 import (
    Orders1688Error,
    get_realtime_account_credentials,
    refresh_account_1688_page,
)


ROLE = "1688-token-refresh"


async def run_once() -> dict[str, Any]:
    """检查全部账户；只有 _m_h5_tk 缺失时，才刷新一次该账户页面。"""
    items: list[dict[str, Any]] = []
    for account in accounts.list_accounts():
        try:
            credential = await get_realtime_account_credentials(account.id)
        except Orders1688Error as exc:
            items.append({
                "account": account.id,
                "action": "error",
                "ok": False,
                "code": exc.code,
            })
            continue

        if credential.get("token_status") == "present":
            items.append({
                "account": account.id,
                "action": "skipped",
                "ok": True,
                "token_status": "present",
            })
            continue

        try:
            refreshed = await refresh_account_1688_page(
                account.id,
                wait_ms=config.ORDERS_1688_REFRESH_WAIT_MS,
            )
            items.append({
                "account": account.id,
                "action": "refreshed",
                "ok": refreshed.get("token_after") == "present",
                "token_before": refreshed.get("token_before"),
                "token_after": refreshed.get("token_after"),
                "page_url": refreshed.get("page_url"),
            })
        except Orders1688Error as exc:
            items.append({
                "account": account.id,
                "action": "refresh_failed",
                "ok": False,
                "code": exc.code,
            })

    return {
        "checked_at": int(time.time() * 1000),
        "items": items,
    }


async def token_refresh_worker(owner_token: str) -> None:
    """单实例领取租约后立即检查一次，之后按配置周期运行。"""
    interval = max(60, int(config.ORDERS_1688_REFRESH_CHECK_SEC))
    lease_ttl = interval + 300
    while True:
        try:
            if store.acquire_runtime_lease(ROLE, owner_token, lease_ttl):
                result = await run_once()
                summary = ", ".join(
                    f"{item.get('account')}={item.get('action')}"
                    for item in result.get("items", [])
                )
                level = (
                    "warn"
                    if any(not item.get("ok") for item in result.get("items", []))
                    else "info"
                )
                store.add_log(level, "1688-token", f"每小时 token 检查：{summary}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            store.add_log("warn", "1688-token", f"token 定时检查异常：{exc}")
        await asyncio.sleep(interval)
