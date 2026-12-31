"""系统状态：健康检查 / 总览 / 命令清单 / 配置快照 / 日志 / 审计。"""

import asyncio
import time

import httpx
from fastapi import APIRouter, Depends

from .. import (
    VERSION_UPDATED_AT, __version__, ai_usage, browserprobe, config, db,
    hostcontrol, repo, store,
)
from ..proc import pid_alive
from ..bridge import bridge
from ..knowledge_service import knowledge_service
from ..queue import known_types, queue
from ..security import get_current_user

router = APIRouter(prefix="/api/system", tags=["system"])


def monitor_info() -> dict:
    if config.HOST_AGENT_REMOTE:
        return hostcontrol.host_agent.cached_monitor()
    pid: int | None = None
    if config.MONITOR_PID_FILE.exists():
        try:
            pid = int(config.MONITOR_PID_FILE.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            pid = None
    tail: list[str] = []
    if config.MONITOR_OUT_LOG.exists():
        try:
            lines = config.MONITOR_OUT_LOG.read_text(encoding="utf-8", errors="replace").splitlines()
            tail = lines[-12:]
        except OSError:
            tail = []
    return {
        "pid": pid,
        "alive": pid_alive(pid),
        "pid_file": str(config.MONITOR_PID_FILE),
        "log_file": str(config.MONITOR_OUT_LOG),
        "log_tail": tail,
        "interval_sec": config.MONITOR_INTERVAL_SEC,
        "refresh_min": config.MONITOR_REFRESH_MIN,
    }


_CDP_CACHE: dict = {"at": 0.0, "data": None}


async def cdp_info(ttl: float = 2.0) -> dict:
    """探测 Chrome 调试端口。

    两个要点：
      1. 必须是 async —— 之前用同步 httpx 会阻塞事件循环，健康检查一慢，
         仪表盘其它请求就全被拖住（表现为"组件全异常"）；
      2. 加 2 秒缓存 —— 健康检查每 5 秒轮询一次，没必要每次都真去问 CDP。
    """
    now = time.time()
    cached = _CDP_CACHE.get("data")
    if cached is not None and now - float(_CDP_CACHE.get("at") or 0) < ttl:
        return cached  # type: ignore[return-value]
    if config.HOST_AGENT_REMOTE:
        probe = await browserprobe.raw_status(ttl=ttl)
        raw = probe.get("cdp") or {}
        out = {
            **raw,
            "reachable": bool(raw.get("reachable")),
            "base": raw.get("base") or config.CDP_BASE,
            "via": "host-agent-bridge",
        }
        _CDP_CACHE["at"] = now
        _CDP_CACHE["data"] = out
        return out
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(config.CDP_BASE.rstrip("/") + "/json/version")
            if r.status_code == 200:
                data = r.json()
                out = {
                    "reachable": True,
                    "browser": data.get("Browser"),
                    "protocol": data.get("Protocol-Version"),
                    "base": config.CDP_BASE,
                }
            else:
                out = {"reachable": False, "base": config.CDP_BASE, "error": f"HTTP {r.status_code}"}
    except httpx.HTTPError as exc:
        out = {"reachable": False, "base": config.CDP_BASE, "error": str(exc)}
    _CDP_CACHE["at"] = now
    _CDP_CACHE["data"] = out
    return out


async def browser_login_info(timeout: float = 8.0) -> dict:
    """第七项体检：**1688 到底还登录着没有**。

    为什么必须单独有这么一项：Chrome 起在那里、6901 端口通、其它六项全绿，
    但账号早就掉线时，仪表盘看起来一切正常，实际所有业务动作都做不了
    （2026-10-08 就出现过"静默失效 45 小时、面板全绿"）。
    取数走 browserprobe（CDP + 服务端探测），带缓存，不会把健康检查拖慢。
    """
    try:
        data = await asyncio.wait_for(browserprobe.raw_status(), timeout=timeout)
    except Exception as exc:  # noqa: BLE001  —— 测不到也要给个明确结论
        data = {"login": {"logged_in": False, "reason": f"登录态检测超时或失败：{exc}"},
                "verdict": {"label": "检测失败", "reason": str(exc)}}
    login = data.get("login") or {}
    verdict = data.get("verdict") or {}
    return {
        "ok": bool(login.get("logged_in")),
        "logged_in": bool(login.get("logged_in")),
        "account": login.get("account") or "",
        "validity": login.get("validity") or "unknown",
        "verdict": verdict.get("label") or "",
        "reason": login.get("reason") or verdict.get("reason") or "",
        "at": data.get("at"),
    }


@router.get("/health")
async def health() -> dict:
    im_ok = False
    im_error = None
    try:
        with repo.connect_im() as conn:
            conn.execute("SELECT 1").fetchone()
        im_ok = True
    except Exception as exc:  # noqa: BLE001
        im_error = str(exc)
    try:
        store.get_settings()
        system_db_ok = True
        system_db_error = None
    except Exception as exc:  # noqa: BLE001
        system_db_ok = False
        system_db_error = str(exc)
    mon = monitor_info()
    cdp = await cdp_info()
    br = bridge.status()
    bl = await browser_login_info()
    try:
        kb = {**await knowledge_service.health(), "ok": True}
    except Exception as exc:  # noqa: BLE001
        kb = {"ok": False, "error": str(exc)}
    return {
        "version": __version__,
        "version_updated_at": VERSION_UPDATED_AT,
        # 总开关跟着"能不能干活"走：端口通但 1688 掉线，就不能算健康
        "ok": bool(im_ok and cdp.get("reachable") and bl.get("ok") and kb.get("ok")),
        "components": {
            "im_db": {
                "ok": im_ok,
                "engine": "postgresql" if db.enabled() else "sqlite",
                "path": (
                    f"{config.BUSINESS_DB_SCHEMA} schema"
                    if db.enabled() else str(config.IM_DB)
                ),
                "staging_path": str(config.IM_DB),
                "error": im_error,
            },
            "api_db": {
                "ok": system_db_ok,
                "engine": "postgresql" if db.enabled() else "sqlite",
                "path": (
                    f"{config.SYSTEM_DB_SCHEMA} schema"
                    if db.enabled() else str(config.API_DB)
                ),
                "error": system_db_error,
            },
            "cdp": cdp,
            "bridge": {"ok": br["running"], "pid": br["pid"], "restarts": br["restarts"]},
            "queue": {"ok": queue.running, "depth": queue.status()["depth"]},
            "monitor": {"ok": mon["alive"], "pid": mon["pid"]},
            "browser_login": bl,
            "knowledge_db": kb,
        },
        "at": int(time.time() * 1000),
    }


@router.get("/status")
async def status() -> dict:
    st = repo.stats()
    return {
        "stats": st,
        "counts": st.get("counts", {}),
        "queue": queue.status(),
        "bridge": bridge.status(),
        "monitor": monitor_info(),
        "cdp": await cdp_info(),
        "jobs": {"queued": store.count_jobs("queued"), "running": store.count_jobs("running"),
                 "total": store.count_jobs()},
        "at": int(time.time() * 1000),
    }


@router.get("/commands")
async def commands(user: dict = Depends(get_current_user)) -> dict:
    """把桥接层的能力暴露给前端（做功能菜单用）。"""
    data = await bridge.call("bridge.commands")
    return {"bridge": data, "job_types": known_types()}


@router.get("/config")
async def get_config(user: dict = Depends(get_current_user)) -> dict:
    # settings 用 public_settings()：里面剔掉了登录密码这类敏感项
    return {"runtime": config.summary(), "settings": store.public_settings()}


@router.get("/logs")
async def logs(limit: int = 200, source: str | None = None,
               user: dict = Depends(get_current_user)) -> dict:
    return {"items": store.list_logs(limit, source)}


@router.get("/audit")
async def audit(limit: int = 200, user: dict = Depends(get_current_user)) -> dict:
    return {"items": store.list_audit(limit)}


@router.get("/audit/visitors")
async def visitor_audit(
    page: int = 1,
    page_size: int = 50,
    frm: int | None = None,
    to: int | None = None,
    q: str = "",
    event_type: str = "",
    dedupe_ip: bool = False,
    user: dict = Depends(get_current_user),
) -> dict:
    """访客页面访问与关键点击记录。"""
    return store.list_visitor_audit_page(
        page=page,
        page_size=page_size,
        frm=frm,
        to=to,
        q=q,
        event_type=event_type,
        dedupe_ip=dedupe_ip,
    )


@router.get("/audit/operations")
async def operation_audit(
    page: int = 1,
    page_size: int = 50,
    frm: int | None = None,
    to: int | None = None,
    q: str = "",
    username: str = "",
    anonymous: bool | None = None,
    action: str = "",
    is_api: bool | None = None,
    user: dict = Depends(get_current_user),
) -> dict:
    """业务动作与全部 HTTP API 请求审计。"""
    return store.list_audit_page(
        page=page,
        page_size=page_size,
        frm=frm,
        to=to,
        q=q,
        username=username,
        anonymous=anonymous,
        action=action,
        is_api=is_api,
    )


@router.get("/audit/actors")
async def operation_audit_actors(
    limit: int = 500,
    user: dict = Depends(get_current_user),
) -> dict:
    """操作审计用户筛选下拉：返回实际出现过的用户与匿名调用数量。"""
    return store.list_audit_actors(limit=limit)


@router.get("/ai-calls")
async def ai_calls(limit: int = 100, source: str | None = None,
                   status: str | None = None, campaign_id: int | None = None,
                   conv_key: str | None = None, job_id: str | None = None,
                   provider_id: str | None = None,
                   model_config_id: int | None = None,
                   account_id: str | None = None,
                   portal_username: str | None = None,
                   user: dict = Depends(get_current_user)) -> dict:
    """AI 调用的提示词、响应、厂商、模型、用量、成本与业务上下文。"""
    if db.enabled():
        items = ai_usage.list_calls(
            limit=max(1, min(limit, 1000)),
            source=source or "",
            status=status or "",
            campaign_id=campaign_id,
            conv_key=conv_key or "",
            job_id=job_id or "",
            provider_id=provider_id or "",
            model_config_id=model_config_id,
            account_id=account_id or "",
            portal_username=portal_username or "",
        )
        return {"items": items, "count": len(items)}
    return await bridge.call("ai.calls", {
        "limit": max(1, min(limit, 1000)),
        "source": source or "",
        "status": status or "",
        "campaignId": campaign_id,
        "convKey": conv_key or "",
        "jobId": job_id or "",
    })


@router.get("/events")
async def events(limit: int = 100, user: dict = Depends(get_current_user)) -> dict:
    return {"items": repo.events(limit)}


@router.get("/news")
async def news(limit: int = 40, user: dict = Depends(get_current_user)) -> dict:
    """最近事件（新闻）：客户回复新增了比价表字段才算，不是聊天记录。"""
    return {"items": repo.news(limit)}
