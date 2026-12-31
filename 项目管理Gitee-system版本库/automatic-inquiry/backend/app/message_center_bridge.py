"""Dedicated Node Bridge pool for read-only message-center collection.

Campaign work already owns one serial Bridge per account. Reusing that process
would make chat polling wait behind long browser jobs, so message-center reads
use separate Bridge processes against the same CDP targets and the same already
initialized WebIM SDK.
"""

from __future__ import annotations

import asyncio
from typing import Any

from . import accounts, config
from .bridge import NodeBridge

_BRIDGES: dict[str, NodeBridge] = {}
_LOCK = asyncio.Lock()


def bridge_for(account_id: str) -> NodeBridge:
    account = accounts.get_account(account_id)
    current = _BRIDGES.get(account.id)
    if current is None:
        current = NodeBridge(
            cdp_base=account.cdp_base,
            env_overrides={
                "CDP_BASE": account.cdp_base,
                "BROWSER_LOCK_FILE": str(account.lock_file),
                "IM_DB": str(account.im_db),
                "EVENT_LOG": str(account.event_log),
                "AIS_ACCOUNT_ID": account.id,
            },
        )
        _BRIDGES[account.id] = current
    return current


async def call(
    account_id: str,
    cmd: str,
    args: dict[str, Any] | None = None,
    *,
    timeout: float = 30,
) -> Any:
    if config.HOST_AGENT_REMOTE:
        from .hostcontrol import host_agent

        return await host_agent.rpc(
            cmd,
            args or {},
            timeout=timeout,
            account_id=account_id,
        )
    return await bridge_for(account_id).call(cmd, args or {}, timeout=timeout)


async def stop_all() -> None:
    if not _BRIDGES:
        return
    async with _LOCK:
        bridges = list(_BRIDGES.values())
        _BRIDGES.clear()
    await asyncio.gather(
        *(item.stop() for item in bridges),
        return_exceptions=True,
    )

