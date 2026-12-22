"""多账户浏览器通道的启动和状态探测。"""

from __future__ import annotations

import asyncio
import socket
import subprocess
import sys
import time
from urllib.parse import urlparse

import httpx

from . import accounts, chromectl, config
from .bridge_pool import bridge_for


def port_info(account: accounts.BrowserAccount, timeout: float = 0.8) -> dict:
    """轻量判断专用调试端口是否在线；大屏轮询不应拉取完整浏览器状态。"""
    parsed = urlparse(account.cdp_base)
    host = parsed.hostname or "127.0.0.1"
    port = int(parsed.port or 6901)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {
                "reachable": True,
                "base": account.cdp_base,
                "host": host,
                "port": port,
                "method": "tcp",
            }
    except OSError as exc:
        return {
            "reachable": False,
            "base": account.cdp_base,
            "host": host,
            "port": port,
            "method": "tcp",
            "error": str(exc),
        }


async def cdp_info(account: accounts.BrowserAccount) -> dict:
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            response = await client.get(account.cdp_base + "/json/version")
            response.raise_for_status()
            data = response.json()
            return {
                "reachable": True,
                "base": account.cdp_base,
                "browser": data.get("Browser"),
                "protocol": data.get("Protocol-Version"),
            }
    except Exception as exc:  # noqa: BLE001
        return {
            "reachable": False,
            "base": account.cdp_base,
            "error": str(exc),
        }


async def probe(account: accounts.BrowserAccount, fresh: bool = False) -> dict:
    bridge = bridge_for(account.id)
    try:
        command = "browser.probe" if fresh else "browser.status"
        result = await bridge.call(
            command,
            ({"fresh": True} if command == "browser.status" else {}),
            timeout=90,
        )
    except Exception as exc:  # noqa: BLE001
        result = {
            "cdp": await cdp_info(account),
            "pages": [],
            "counts": {},
            "login": {
                "logged_in": False,
                "reason": f"账户桥接不可用：{exc}",
            },
            "verdict": {
                "state": "bridge_error",
                "ok": False,
                "label": "状态读取失败",
                "reason": str(exc),
            },
        }
    result["account"] = account.public()
    return result


async def all_status(fresh: bool = False) -> list[dict]:
    items = accounts.list_accounts()
    return list(await asyncio.gather(*(probe(item, fresh=fresh) for item in items)))


async def start(account: accounts.BrowserAccount, wait_sec: float = 20) -> dict:
    if config.HOST_AGENT_REMOTE:
        from .hostcontrol import host_agent
        return await host_agent.browser_account_action(account.id, "start")
    before = await cdp_info(account)
    if before.get("reachable"):
        return {"ok": True, "already_running": True, "cdp": before}

    chrome = await chromectl.chrome_info(refresh=True)
    exe = str(chrome.get("resolved") or "")
    if not exe:
        return {"ok": False, "error": "没有找到 chrome.exe"}
    account.profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        exe,
        f"--remote-debugging-port={account.cdp_port}",
        f"--user-data-dir={account.profile_dir}",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "about:blank",
    ]
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    subprocess.Popen(
        args,
        cwd=str(account.profile_dir),
        creationflags=flags,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    deadline = time.time() + max(2, wait_sec)
    last = {}
    while time.time() < deadline:
        await asyncio.sleep(0.5)
        last = await cdp_info(account)
        if last.get("reachable"):
            return {"ok": True, "launched": True, "cdp": last}
    return {
        "ok": False,
        "launched": True,
        "error": f"调试端口 {account.cdp_port} 在 {wait_sec:.0f}s 内未就绪",
        "cdp": last,
    }


async def start_all() -> list[dict]:
    return list(await asyncio.gather(
        *(start(account) for account in accounts.list_accounts())
    ))


async def stop(account: accounts.BrowserAccount) -> dict:
    if config.HOST_AGENT_REMOTE:
        from .hostcontrol import host_agent
        return await host_agent.browser_account_action(account.id, "stop")
    if not (await cdp_info(account)).get("reachable"):
        return {"closed": True, "already_stopped": True}
    try:
        result = await bridge_for(account.id).call("browser.close", {}, timeout=30)
        return result
    except Exception as exc:  # noqa: BLE001
        return {"closed": False, "error": str(exc)}

