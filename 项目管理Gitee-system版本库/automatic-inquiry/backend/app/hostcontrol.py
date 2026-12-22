"""容器 API 与 Windows 宿主控制代理之间的客户端。

远程模式只改传输层：桥接命令、Chrome 启停和监听启停仍由宿主机上的原实现执行。
im.db 不由容器直接挂载；代理生成 SQLite 快照，容器读取稳定副本，避免跨 Windows/Linux
bind mount 使用 WAL 数据库。
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

import httpx

from . import accounts, config, db, legacy_migration, store


class HostAgentError(RuntimeError):
    pass


class HostAgentClient:
    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._status: dict[str, Any] = {}
        self._last_error = ""
        self._last_status_at = 0.0
        self._last_snapshot_at = 0.0
        self._snapshot_etags: dict[str, str] = {}
        self._tasks: list[asyncio.Task] = []
        self._snapshot_lock = asyncio.Lock()
        self._snapshot_lease_owner = f"snapshot:{os.getpid()}"

    @property
    def enabled(self) -> bool:
        return config.HOST_AGENT_REMOTE

    def _http(self) -> httpx.AsyncClient:
        if not self.enabled:
            raise HostAgentError("当前不是宿主代理远程模式")
        if not config.HOST_AGENT_TOKEN:
            raise HostAgentError("HOST_AGENT_TOKEN 未配置")
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=config.HOST_AGENT_URL,
                timeout=config.HOST_AGENT_TIMEOUT,
                headers={"X-AIS-Agent-Token": config.HOST_AGENT_TOKEN},
            )
        return self._client

    async def _request(self, method: str, path: str, *,
                       json: dict | None = None, params: dict | None = None,
                       timeout: float | None = None) -> Any:
        try:
            resp = await self._http().request(
                method, path, json=json, params=params,
                timeout=timeout or config.HOST_AGENT_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
        except HostAgentError:
            raise
        except httpx.HTTPStatusError as exc:
            detail = ""
            try:
                detail = (exc.response.json() or {}).get("detail") or ""
            except Exception:  # noqa: BLE001
                detail = exc.response.text[:300]
            raise HostAgentError(f"宿主代理 HTTP {exc.response.status_code}：{detail}") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise HostAgentError(f"宿主代理不可用：{exc}") from exc
        self._last_error = ""
        return data

    async def ping(self) -> dict:
        data = await self._request("GET", "/health", timeout=5.0)
        return data

    async def start(self) -> None:
        if not self.enabled:
            return
        await self.ping()

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        self._tasks.clear()
        store.release_runtime_lease(
            "business-snapshot-sync", self._snapshot_lease_owner
        )
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def rpc(self, cmd: str, args: dict | None = None,
                  timeout: float | None = None,
                  account_id: str | None = None) -> Any:
        data = await self._request(
            "POST", "/rpc",
            json={"cmd": cmd, "args": args or {}, "account_id": account_id or ""},
            timeout=float(timeout or config.BRIDGE_TIMEOUT),
        )
        return data.get("data")

    async def browser_account_action(self, account_id: str, action: str) -> dict:
        data = await self._request(
            "POST", "/browser/account",
            json={"account_id": account_id, "action": action},
            timeout=120.0,
        )
        return data.get("result") or {}

    async def browser_accounts_cdp(self) -> dict:
        data = await self._request(
            "POST", "/browser/accounts/cdp", json={}, timeout=15.0,
        )
        return data.get("items") or {}

    async def browser_action(self, action: str, *, chrome_path: str | None = None,
                             force: bool = False) -> dict:
        data = await self._request("POST", "/browser", json={
            "action": action,
            "chrome_path": chrome_path,
            "force": bool(force),
        }, timeout=120.0)
        return data.get("result") or {}

    async def monitor_action(self, action: str, *, interval_ms: int | None = None,
                             refresh_min: int | None = None) -> dict:
        data = await self._request("POST", "/monitor", json={
            "action": action,
            "interval_ms": interval_ms,
            "refresh_min": refresh_min,
        }, timeout=90.0)
        if isinstance(data.get("monitor"), dict):
            current = dict(self._status)
            current["monitor"] = data["monitor"]
            current["at"] = int(time.time() * 1000)
            self._status = current
        return data.get("result") or {}

    async def monitor_account_action(
        self,
        account_id: str,
        action: str,
        *,
        interval_ms: int | None = None,
        refresh_min: int | None = None,
    ) -> dict:
        data = await self._request(
            "POST", "/monitor/account",
            json={
                "account_id": account_id,
                "action": action,
                "interval_ms": interval_ms,
                "refresh_min": refresh_min,
            },
            timeout=90.0,
        )
        return data.get("result") or {}

    async def portal_exchange(self, code: str) -> dict:
        return await self._request(
            "POST", "/portal/exchange",
            json={"code": code},
            timeout=15.0,
        )

    # ------------------------------------------------------------------
    # 知识库：正式定义只在宿主侧 PostgreSQL，容器通过代理访问
    # ------------------------------------------------------------------
    async def knowledge_health(self) -> dict:
        return await self._request("GET", "/knowledge/health", timeout=10.0)

    async def knowledge_catalog(self, include_archived: bool = False) -> dict:
        return await self._request(
            "GET", "/knowledge/catalog",
            params={"include_archived": str(bool(include_archived)).lower()},
            timeout=30.0,
        )

    async def knowledge_create_rule(self, rule: dict, actor: str,
                                    expected_revision: int | None = None) -> dict:
        return await self._request(
            "POST", "/knowledge/rules",
            json={"rule": rule, "actor": actor, "expected_revision": expected_revision},
            timeout=30.0,
        )

    async def knowledge_update_rule(self, rule_id: str, rule: dict, actor: str,
                                    expected_revision: int | None = None) -> dict:
        return await self._request(
            "PUT", f"/knowledge/rules/{rule_id}",
            json={"rule": rule, "actor": actor, "expected_revision": expected_revision},
            timeout=30.0,
        )

    async def knowledge_archive_rule(self, rule_id: str, actor: str,
                                     reason: str = "",
                                     expected_revision: int | None = None) -> dict:
        return await self._request(
            "POST", f"/knowledge/rules/{rule_id}/archive",
            json={"actor": actor, "reason": reason,
                  "expected_revision": expected_revision}, timeout=30.0,
        )

    async def knowledge_restore_rule(self, rule_id: str, actor: str,
                                     reason: str = "",
                                     expected_revision: int | None = None) -> dict:
        return await self._request(
            "POST", f"/knowledge/rules/{rule_id}/restore",
            json={"actor": actor, "reason": reason,
                  "expected_revision": expected_revision}, timeout=30.0,
        )

    async def knowledge_delete_rule(self, rule_id: str, actor: str,
                                    reason: str = "") -> dict:
        return await self._request(
            "DELETE", f"/knowledge/rules/{rule_id}",
            params={"actor": actor, "reason": reason}, timeout=30.0,
        )

    async def knowledge_update_section(self, section: str, item_key: str, value: Any,
                                       actor: str, sort_order: int = 100,
                                       expected_revision: int | None = None) -> dict:
        return await self._request(
            "PUT", f"/knowledge/sections/{section}/{item_key}",
            json={"value": value, "actor": actor, "sort_order": sort_order,
                  "expected_revision": expected_revision},
            timeout=30.0,
        )

    async def knowledge_pending(self) -> dict:
        return await self._request(
            "GET", "/knowledge/publish-requests",
            params={"status": "pending", "limit": 50}, timeout=20.0,
        )

    async def knowledge_publish_requests(self, status: str | None = None,
                                         limit: int = 50) -> dict:
        params: dict[str, Any] = {"limit": int(limit)}
        if status:
            params["status"] = status
        return await self._request(
            "GET", "/knowledge/publish-requests", params=params, timeout=20.0,
        )

    async def knowledge_request_publish(self, safe_scope: str, actor: str,
                                        note: str = "") -> dict:
        return await self._request(
            "POST", "/knowledge/publish-requests",
            json={"safe_scope": safe_scope, "actor": actor, "note": note},
            timeout=30.0,
        )

    async def knowledge_cancel_publish(self, request_id: str, actor: str,
                                       reason: str = "") -> dict:
        return await self._request(
            "POST", f"/knowledge/publish-requests/{request_id}/cancel",
            json={"actor": actor, "reason": reason}, timeout=30.0,
        )

    async def knowledge_apply_publish(self, request_id: str, actor: str) -> dict:
        return await self._request(
            "POST", f"/knowledge/publish-requests/{request_id}/apply",
            json={"actor": actor}, timeout=60.0,
        )

    async def knowledge_versions(self, limit: int = 50) -> dict:
        return await self._request(
            "GET", "/knowledge/versions", params={"limit": int(limit)}, timeout=20.0,
        )

    async def knowledge_rollback(self, revision_id: int, safe_scope: str,
                                 actor: str, note: str = "") -> dict:
        return await self._request(
            "POST", f"/knowledge/versions/{int(revision_id)}/rollback",
            json={"safe_scope": safe_scope, "actor": actor, "note": note},
            timeout=30.0,
        )

    async def refresh_status(self) -> dict:
        data = await self._request("GET", "/status", timeout=10.0)
        self._status = data if isinstance(data, dict) else {}
        self._last_status_at = time.time()
        return self._status

    def cached_monitor(self) -> dict:
        data = self._status.get("monitor")
        if isinstance(data, dict):
            return {**data, "via": "host-agent"}
        return {
            "pid": None,
            "alive": False,
            "pid_file": "",
            "log_file": "",
            "log_tail": [],
            "interval_sec": config.MONITOR_INTERVAL_SEC,
            "refresh_min": config.MONITOR_REFRESH_MIN,
            "error": self._last_error or "宿主代理状态尚未同步",
            "via": "host-agent",
        }

    def cached_bridge(self) -> dict:
        data = self._status.get("bridge")
        if isinstance(data, dict):
            return {**data, "via": "host-agent"}
        return {
            "running": False,
            "pid": None,
            "script": "",
            "script_exists": False,
            "uptime_sec": 0,
            "restarts": 0,
            "calls": 0,
            "pending": 0,
            "last_error": self._last_error or "宿主代理状态尚未同步",
            "stderr_tail": [],
            "via": "host-agent",
        }

    async def _refresh_account_snapshot(
        self, account: accounts.BrowserAccount, required: bool
    ) -> Path:
        target = account.snapshot_db
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f"{target.name}.{os.getpid()}.download")
        etag = self._snapshot_etags.get(account.id, "")
        try:
            async with self._http().stream(
                "GET",
                "/db/snapshot",
                params={"account_id": account.id},
                headers={"If-None-Match": etag} if (etag and target.exists()) else None,
                timeout=httpx.Timeout(60.0, connect=10.0),
            ) as resp:
                if resp.status_code == 304 and target.exists():
                    if db.enabled():
                        await self._sync_postgres(
                            required, account.id, target
                        )
                    return target
                resp.raise_for_status()
                etag = resp.headers.get("etag") or ""
                with tmp.open("wb") as fh:
                    async for chunk in resp.aiter_bytes(256 * 1024):
                        if chunk:
                            fh.write(chunk)
            if not tmp.exists() or tmp.stat().st_size <= 0:
                raise HostAgentError("宿主代理返回了空数据库快照")
            conn = sqlite3.connect(str(tmp), timeout=5)
            try:
                conn.execute("PRAGMA query_only=ON")
                check = conn.execute("PRAGMA quick_check").fetchone()
                if not check or str(check[0]).lower() != "ok":
                    raise HostAgentError(f"数据库快照校验失败：{check}")
            finally:
                conn.close()
            os.replace(tmp, target)
            self._snapshot_etags[account.id] = etag
            if db.enabled():
                await self._sync_postgres(required, account.id, target)
            return target
        except HostAgentError:
            raise
        except httpx.HTTPStatusError as exc:
            raise HostAgentError(
                f"{account.id} 下载数据库快照失败：HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, sqlite3.Error, OSError) as exc:
            self._last_error = str(exc)
            if required:
                raise HostAgentError(
                    f"{account.id} 获取数据库快照失败：{exc}"
                ) from exc
            return target
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    async def refresh_snapshot(self, required: bool = False) -> Path:
        """按账户下载独立快照并同步；返回 NO1 快照以兼容旧调用。"""
        if not self.enabled:
            return config.IM_DB
        async with self._snapshot_lock:
            paths: dict[str, Path] = {}
            first_error: Exception | None = None
            for account in accounts.list_accounts():
                try:
                    paths[account.id] = await self._refresh_account_snapshot(
                        account, required
                    )
                except Exception as exc:
                    first_error = first_error or exc
                    self._last_error = str(exc)
            self._last_snapshot_at = time.time()
            if required and first_error:
                raise first_error
            return paths.get(
                accounts.default_account_id(),
                accounts.get_account(None).snapshot_db,
            )

    async def _sync_postgres(
        self,
        required: bool,
        account_id: str = "",
        path: Path | None = None,
    ) -> None:
        try:
            await asyncio.to_thread(
                legacy_migration.sync_business_snapshot,
                False,
                account_id,
                path,
            )
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"PostgreSQL 业务同步失败：{exc}"
            if required:
                raise HostAgentError(self._last_error) from exc

    async def _status_loop(self) -> None:
        while True:
            try:
                await self.refresh_status()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._last_error = str(exc)
            await asyncio.sleep(config.HOST_AGENT_STATUS_INTERVAL_SEC)

    async def _snapshot_loop(self) -> None:
        while True:
            try:
                if store.acquire_runtime_lease(
                    "business-snapshot-sync",
                    self._snapshot_lease_owner,
                    15,
                ):
                    await self.refresh_snapshot()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._last_error = str(exc)
            await asyncio.sleep(config.HOST_AGENT_SNAPSHOT_INTERVAL_SEC)

    def start_background(self) -> None:
        if not self.enabled or self._tasks:
            return
        self._tasks = [
            asyncio.create_task(self._status_loop(), name="host-agent-status"),
            asyncio.create_task(self._snapshot_loop(), name="host-agent-snapshot"),
        ]


host_agent = HostAgentClient()
