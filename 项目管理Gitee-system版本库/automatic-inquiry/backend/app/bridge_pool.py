"""每个浏览器账户一条独立 Node Bridge。"""

from __future__ import annotations

import asyncio

from . import accounts, config
from .bridge import NodeBridge

_BRIDGES: dict[str, NodeBridge] = {}
_LOCK = asyncio.Lock()


def bridge_for(account_id: str) -> NodeBridge:
    account = accounts.get_account(account_id)
    bridge = _BRIDGES.get(account.id)
    if bridge is None:
        account.profile_dir.mkdir(parents=True, exist_ok=True)
        bridge = NodeBridge(
            account_id=account.id,
            cdp_base=account.cdp_base,
            env_overrides={
                "CDP_BASE": account.cdp_base,
                "BROWSER_LOCK_FILE": str(account.lock_file),
                "IM_DB": str(account.im_db),
                "EVENT_LOG": str(account.event_log),
                "AIS_ACCOUNT_ID": account.id,
                "AIS_AI_GATEWAY_URL": config.AI_GATEWAY_URL,
                "AIS_AI_GATEWAY_TOKEN": config.AI_GATEWAY_TOKEN,
            },
        )
        _BRIDGES[account.id] = bridge
    return bridge


async def start_all() -> dict[str, str]:
    results: dict[str, str] = {}
    for account in accounts.list_accounts():
        try:
            await bridge_for(account.id).start()
            results[account.id] = "ok"
        except Exception as exc:  # noqa: BLE001
            results[account.id] = str(exc)
    return results


async def stop_all() -> None:
    if not _BRIDGES:
        return
    async with _LOCK:
        bridges = list(_BRIDGES.values())
        _BRIDGES.clear()
    await asyncio.gather(
        *(bridge.stop() for bridge in bridges),
        return_exceptions=True,
    )


def status_all() -> dict[str, dict]:
    return {
        account_id: bridge.status()
        for account_id, bridge in _BRIDGES.items()
    }

