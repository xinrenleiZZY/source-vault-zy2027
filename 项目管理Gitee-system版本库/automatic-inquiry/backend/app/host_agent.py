"""Windows 宿主控制代理。

只允许受信任的应用容器或本机进程调用。代理负责：
  - Node bridge 命令转发；
  - Chrome / monitor 的 Windows 进程控制；
  - 为容器生成 im.db 稳定快照。
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
import httpx
from pydantic import BaseModel, Field

# 必须在 import config 前设置：即使 .env 里配了 HOST_AGENT_URL，代理本身也必须直连本机。
os.environ["HOST_AGENT_SERVER_MODE"] = "true"

from . import (  # noqa: E402
    __version__, account_monitor, account_storage, accounts, browser_accounts,
    chromectl, config, knowledge_store, monitorctl, store,
)
from .bridge import BridgeError, bridge  # noqa: E402
from .bridge_pool import bridge_for, start_all as start_account_bridges, stop_all as stop_account_bridges  # noqa: E402
from .proc import pid_alive  # noqa: E402

_snapshot_lock = threading.Lock()
_snapshot_source_signatures: dict[str, tuple] = {}
_snapshot_etags: dict[str, str] = {}
_kb_init_error = ""


def _tail(path: Path, n: int = 12) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except OSError:
        return []


def monitor_info() -> dict:
    pid: int | None = None
    if config.MONITOR_PID_FILE.exists():
        try:
            pid = int(config.MONITOR_PID_FILE.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            pid = None
    return {
        "pid": pid,
        "alive": pid_alive(pid),
        "pid_file": str(config.MONITOR_PID_FILE),
        "log_file": str(config.MONITOR_OUT_LOG),
        "log_tail": _tail(config.MONITOR_OUT_LOG),
        "interval_sec": config.MONITOR_INTERVAL_SEC,
        "refresh_min": config.MONITOR_REFRESH_MIN,
    }


def require_token(x_ais_agent_token: str = Header(default="")) -> None:
    expected = config.HOST_AGENT_TOKEN
    if not expected:
        raise HTTPException(status_code=503, detail="宿主代理未配置 HOST_AGENT_TOKEN")
    if not hmac.compare_digest(x_ais_agent_token, expected):
        raise HTTPException(status_code=401, detail="宿主代理令牌无效")


class RpcBody(BaseModel):
    cmd: str = Field(min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)
    account_id: str = ""


class BrowserBody(BaseModel):
    action: str = Field(pattern="^(status|start|stop|checkpath)$")
    chrome_path: str | None = None
    force: bool = False


class BrowserAccountBody(BaseModel):
    account_id: str = Field(min_length=1)
    action: str = Field(pattern="^(status|cdp|start|stop)$")


class MonitorBody(BaseModel):
    action: str = Field(pattern="^(status|start|stop)$")
    interval_ms: int | None = None
    refresh_min: int | None = None


class AccountMonitorBody(BaseModel):
    account_id: str = Field(min_length=1)
    action: str = Field(pattern="^(status|start|stop)$")
    interval_ms: int | None = None
    refresh_min: int | None = None


class PortalExchangeBody(BaseModel):
    code: str = Field(min_length=1)


class KnowledgeRuleBody(BaseModel):
    rule: dict[str, Any] = Field(default_factory=dict)
    actor: str = ""
    expected_revision: int | None = None


class KnowledgeSectionBody(BaseModel):
    value: Any = None
    sort_order: int = 100
    actor: str = ""
    expected_revision: int | None = None


class KnowledgeArchiveBody(BaseModel):
    actor: str = ""
    reason: str = ""
    expected_revision: int | None = None


class KnowledgePublishBody(BaseModel):
    safe_scope: str = Field(pattern="^(job|flow)$")
    actor: str = ""
    note: str = ""


class KnowledgeApplyBody(BaseModel):
    actor: str = ""


class KnowledgeRollbackBody(BaseModel):
    safe_scope: str = Field(pattern="^(job|flow)$")
    actor: str = ""
    note: str = ""


def _source_signature(source: Path) -> tuple:
    parts = []
    for path in (source, Path(str(source) + "-wal")):
        try:
            st = path.stat()
            parts.append((str(path), st.st_size, st.st_mtime_ns))
        except OSError:
            parts.append((str(path), 0, 0))
    return tuple(parts)


def _create_snapshot(account_id: str = "") -> tuple[Path, str]:
    account = accounts.get_account(account_id or accounts.default_account_id())
    source = account.im_db
    if not source.is_file():
        raise FileNotFoundError(f"事实库不存在：{source}")
    target = account.snapshot_db
    tmp = target.with_name(target.name + ".tmp")
    target.parent.mkdir(parents=True, exist_ok=True)
    with _snapshot_lock:
        signature = _source_signature(source)
        etag = _snapshot_etags.get(account.id, "")
        if (
            target.is_file()
            and signature == _snapshot_source_signatures.get(account.id)
            and etag
        ):
            return target, etag
        try:
            tmp.unlink(missing_ok=True)
            with sqlite3.connect(str(source), timeout=30) as conn:
                conn.execute("PRAGMA busy_timeout=30000")
                escaped = str(tmp).replace("'", "''")
                conn.execute(f"VACUUM INTO '{escaped}'")
            os.replace(tmp, target)
            digest = hashlib.sha256(repr(signature).encode("utf-8")).hexdigest()[:24]
            etag = f'"{digest}"'
            _snapshot_etags[account.id] = etag
            _snapshot_source_signatures[account.id] = signature
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    return target, etag


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    global _kb_init_error
    config.ensure_dirs()
    store.init_db()
    store.seed_ai_from_env()
    account_storage.ensure_account_databases()
    await bridge.start()
    await start_account_bridges()
    try:
        await asyncio.to_thread(knowledge_store.init_db)
        _kb_init_error = ""
    except Exception as exc:  # noqa: BLE001
        _kb_init_error = str(exc)
        store.add_log("error", "knowledge", f"PostgreSQL 知识库初始化失败：{exc}")
    yield
    await stop_account_bridges()
    await bridge.stop()


app = FastAPI(
    title="Automatic Inquiry System · Windows Host Agent",
    version=__version__,
    lifespan=lifespan,
)

_CLIENT_IP_CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Private-Network": "true",
    "Cache-Control": "no-store",
}


@app.get("/client-ip", include_in_schema=False)
async def client_ip_probe(request: Request) -> JSONResponse:
    """Return the direct browser peer so the Docker app can record its real IP.

    This host process is not behind Docker's port-forwarding NAT. The response
    contains only the caller's own address and no agent secrets.
    """
    ip = request.client.host if request.client else ""
    signature = hmac.new(
        str(config.HOST_AGENT_TOKEN or "").encode("utf-8"),
        f"ais-client-ip:{ip}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return JSONResponse(
        {"ip": ip, "signature": signature},
        headers=_CLIENT_IP_CORS_HEADERS,
    )


@app.options("/client-ip", include_in_schema=False)
async def client_ip_probe_options() -> Response:
    return Response(status_code=204, headers=_CLIENT_IP_CORS_HEADERS)


@app.get("/health", dependencies=[Depends(require_token)])
async def health() -> dict:
    return {
        "ok": True,
        "service": "automatic-inquiry-host-agent",
        "platform": sys.platform,
        "pid": os.getpid(),
        "at": int(time.time() * 1000),
    }


@app.get("/status", dependencies=[Depends(require_token)])
async def status() -> dict:
    return {
        "ok": True,
        "bridge": bridge.status(),
        "monitor": monitor_info(),
        "im_db": str(config.IM_DB),
        "knowledge": {
            "ok": not bool(_kb_init_error),
            "error": _kb_init_error,
            "runtime_file": str(config.KB_RUNTIME_FILE),
            "sop_runtime_file": str(config.SOP_RUNTIME_FILE),
        },
        "at": int(time.time() * 1000),
    }


@app.post("/rpc", dependencies=[Depends(require_token)])
async def rpc(body: RpcBody) -> dict:
    try:
        if body.cmd.startswith("messageCenter."):
            if not body.account_id:
                raise HTTPException(status_code=422, detail="消息中心命令缺少账户")
            from .message_center_bridge import bridge_for as message_bridge_for

            target = message_bridge_for(body.account_id)
        else:
            target = bridge_for(body.account_id) if body.account_id else bridge
        data = await target.call(body.cmd, body.args)
    except BridgeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"ok": True, "data": data}


@app.post("/browser/account", dependencies=[Depends(require_token)])
async def browser_account_action(body: BrowserAccountBody) -> dict:
    try:
        account = accounts.get_account(body.account_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if body.action == "cdp":
        result = await browser_accounts.cdp_info(account)
    elif body.action == "status":
        result = await browser_accounts.probe(account)
    elif body.action == "start":
        result = await browser_accounts.start(account)
    else:
        result = await browser_accounts.stop(account)
    return {"ok": bool(result.get("ok", result.get("closed", True))), "result": result}


@app.post("/browser/accounts/cdp", dependencies=[Depends(require_token)])
async def browser_accounts_cdp() -> dict:
    """大屏轮询专用：一次返回全部账户的轻量调试端口在线状态。"""
    items = {}
    for account in accounts.list_accounts():
        items[account.id] = browser_accounts.port_info(account)
    return {"items": items}


@app.post("/browser", dependencies=[Depends(require_token)])
async def browser_action(body: BrowserBody) -> dict:
    result = await chromectl.run_action(
        body.action, chrome_path=body.chrome_path, force=body.force,
    )
    return {"ok": bool(result.get("ok")), "result": result}


@app.post("/monitor", dependencies=[Depends(require_token)])
async def monitor_action(body: MonitorBody) -> dict:
    if body.action == "status":
        result = await monitorctl.status()
    elif body.action == "start":
        interval = body.interval_ms or config.MONITOR_INTERVAL_SEC * 1000
        refresh = config.MONITOR_REFRESH_MIN if body.refresh_min is None else body.refresh_min
        result = await monitorctl.start(int(interval), int(refresh))
    else:
        result = await monitorctl.stop()
    return {"ok": bool(result.get("ok")), "result": result, "monitor": monitor_info()}


@app.post("/monitor/account", dependencies=[Depends(require_token)])
async def monitor_account_action(body: AccountMonitorBody) -> dict:
    try:
        account = accounts.get_account(body.account_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if body.action == "start":
        result = await account_monitor.start(
            account,
            body.interval_ms or config.MONITOR_INTERVAL_SEC * 1000,
            body.refresh_min if body.refresh_min is not None else config.MONITOR_REFRESH_MIN,
        )
    elif body.action == "stop":
        result = await account_monitor.stop(account)
    else:
        result = account_monitor.status(account)
    return {"ok": bool(result.get("ok")), "result": result}


@app.post("/portal/exchange", dependencies=[Depends(require_token)])
async def portal_exchange(body: PortalExchangeBody) -> dict:
    """由 Windows 宿主访问内网门户，避开 Docker 到门户网段的 NAT 路由差异。"""
    url = config.PORTAL_API_BASE_URL.rstrip("/") + "/api/auth/sso-exchange"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json={"code": body.code})
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"宿主访问门户失败：{exc}") from exc
    try:
        payload = resp.json()
    except ValueError:
        payload = {"detail": resp.text[:500]}
    return {"ok": 200 <= resp.status_code < 300, "status": resp.status_code, "data": payload}


@app.get("/db/snapshot", dependencies=[Depends(require_token)])
async def db_snapshot(request: Request) -> Response:
    account_id = str(request.query_params.get("account_id") or "")
    try:
        path, etag = await asyncio.to_thread(_create_snapshot, account_id)
    except (FileNotFoundError, OSError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail=f"生成数据库快照失败：{exc}") from exc
    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=304,
            headers={"Cache-Control": "no-store", "ETag": etag},
        )
    return FileResponse(
        str(path),
        media_type="application/vnd.sqlite3",
        filename="im.snapshot.db",
        headers={"Cache-Control": "no-store", "ETag": etag},
    )


# --------------------------------------------------------------------------
# 知识库：PostgreSQL 定义库与运行时快照只由宿主代理读写
# --------------------------------------------------------------------------
@app.get("/knowledge/health", dependencies=[Depends(require_token)])
async def knowledge_health() -> dict:
    try:
        return await asyncio.to_thread(knowledge_store.health)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"知识库数据库不可用：{exc}") from exc


@app.post("/knowledge/init", dependencies=[Depends(require_token)])
async def knowledge_init() -> dict:
    global _kb_init_error
    try:
        out = await asyncio.to_thread(knowledge_store.init_db)
        _kb_init_error = ""
        return out
    except Exception as exc:  # noqa: BLE001
        _kb_init_error = str(exc)
        raise HTTPException(status_code=503, detail=f"知识库初始化失败：{exc}") from exc


@app.get("/knowledge/catalog", dependencies=[Depends(require_token)])
async def knowledge_catalog(include_archived: bool = False) -> dict:
    try:
        return await asyncio.to_thread(lambda: {
            "draft": knowledge_store.draft_catalog(),
            "rules": knowledge_store.list_rules(include_archived=include_archived),
            "sections": knowledge_store.list_sections(),
            "state": knowledge_store.get_state(),
            "pending": knowledge_store.list_publish_requests(status="pending"),
            "versions": knowledge_store.list_versions(30),
        })
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取知识库失败：{exc}") from exc


@app.post("/knowledge/rules", dependencies=[Depends(require_token)])
async def knowledge_create_rule(body: KnowledgeRuleBody) -> dict:
    try:
        rule = await asyncio.to_thread(
            knowledge_store.save_rule, body.rule, actor=body.actor, create=True,
            expected_revision=body.expected_revision,
        )
        return {"rule": rule}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put("/knowledge/rules/{rule_id}", dependencies=[Depends(require_token)])
async def knowledge_update_rule(rule_id: str, body: KnowledgeRuleBody) -> dict:
    try:
        rule = await asyncio.to_thread(
            knowledge_store.save_rule,
            {**body.rule, "id": rule_id}, actor=body.actor, create=False,
            expected_revision=body.expected_revision,
        )
        return {"rule": rule}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/knowledge/rules/{rule_id}/archive", dependencies=[Depends(require_token)])
async def knowledge_archive_rule(rule_id: str, body: KnowledgeArchiveBody) -> dict:
    try:
        return {"rule": await asyncio.to_thread(
            knowledge_store.set_rule_archived,
            rule_id, archived=True, actor=body.actor, reason=body.reason,
            expected_revision=body.expected_revision,
        )}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/knowledge/rules/{rule_id}/restore", dependencies=[Depends(require_token)])
async def knowledge_restore_rule(rule_id: str, body: KnowledgeArchiveBody) -> dict:
    try:
        return {"rule": await asyncio.to_thread(
            knowledge_store.set_rule_archived,
            rule_id, archived=False, actor=body.actor, reason=body.reason,
            expected_revision=body.expected_revision,
        )}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/knowledge/rules/{rule_id}", dependencies=[Depends(require_token)])
async def knowledge_delete_rule(rule_id: str, actor: str = "", reason: str = "") -> dict:
    try:
        return await asyncio.to_thread(
            knowledge_store.delete_rule_draft,
            rule_id, actor=actor, reason=reason,
        )
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.put(
    "/knowledge/sections/{section}/{item_key}",
    dependencies=[Depends(require_token)],
)
async def knowledge_update_section(section: str, item_key: str,
                                   body: KnowledgeSectionBody) -> dict:
    try:
        return await asyncio.to_thread(
            knowledge_store.update_section_item,
            section, item_key, body.value,
            sort_order=body.sort_order, actor=body.actor,
            expected_revision=body.expected_revision,
        )
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/knowledge/publish-requests", dependencies=[Depends(require_token)])
async def knowledge_publish_requests(status: str | None = None,
                                     limit: int = 50) -> dict:
    try:
        return {"items": await asyncio.to_thread(
            knowledge_store.list_publish_requests, status=status, limit=limit,
        )}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取发布申请失败：{exc}") from exc


@app.post("/knowledge/publish-requests", dependencies=[Depends(require_token)])
async def knowledge_create_publish(body: KnowledgePublishBody) -> dict:
    try:
        return {"request": await asyncio.to_thread(
            knowledge_store.create_publish_request,
            safe_scope=body.safe_scope, actor=body.actor, note=body.note,
        )}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post(
    "/knowledge/publish-requests/{request_id}/cancel",
    dependencies=[Depends(require_token)],
)
async def knowledge_cancel_publish(request_id: str,
                                   body: KnowledgeArchiveBody) -> dict:
    try:
        return {"request": await asyncio.to_thread(
            knowledge_store.cancel_publish_request,
            request_id, actor=body.actor, reason=body.reason,
        )}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post(
    "/knowledge/publish-requests/{request_id}/apply",
    dependencies=[Depends(require_token)],
)
async def knowledge_apply_publish(request_id: str,
                                  body: KnowledgeApplyBody) -> dict:
    try:
        return await asyncio.to_thread(
            knowledge_store.apply_publish_request,
            request_id, actor=body.actor,
        )
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/knowledge/versions", dependencies=[Depends(require_token)])
async def knowledge_versions(limit: int = 50) -> dict:
    try:
        return {"items": await asyncio.to_thread(
            knowledge_store.list_versions, limit,
        )}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"读取版本失败：{exc}") from exc


@app.post(
    "/knowledge/versions/{revision_id}/rollback",
    dependencies=[Depends(require_token)],
)
async def knowledge_rollback(revision_id: int, body: KnowledgeRollbackBody) -> dict:
    try:
        return {"request": await asyncio.to_thread(
            knowledge_store.create_rollback_request,
            revision_id, safe_scope=body.safe_scope,
            actor=body.actor, note=body.note,
        )}
    except knowledge_store.KnowledgeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def main() -> None:
    import uvicorn

    if not config.HOST_AGENT_TOKEN:
        raise SystemExit("HOST_AGENT_TOKEN 不能为空；请用 deploy/start-host-agent.ps1 启动")
    uvicorn.run(
        "app.host_agent:app",
        host=config.HOST_AGENT_BIND,
        port=config.HOST_AGENT_PORT,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
