# -*- coding: utf-8 -*-
"""HCC Docker 服务端：Agent API + 管理 API + 静态管理页面。"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import re
import secrets
import threading
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from fastapi import Body, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles

from .boot_config import DEFAULTS, BootStore
from .portal_auth import COOKIE_NAME, PortalAuth, safe_internal_path
from .report import build_month_xlsx, prepare_month_report, report_sections, report_stats
from .store import RECYCLED_BINDING_STATUSES, UNBIND_KINDS, Store


APP_VERSION = "3.7.1"
RECYCLED_DETAIL = "设备已回收，请重新填写人员信息"
BASE_DIR = Path(__file__).resolve().parent
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
# GET / 注入幂等判定：只把“真正的赋值片段”视为已注入。index.html 的 hccBootGate
# 内联脚本会普通引用 window.__HCC_BOOT_CFG__（读取/回写），不能用裸标识符判断，
# 否则服务端配置将永远无法注入。
BOOT_CFG_INJECT_RE = re.compile(r"<script[^>]*>\s*window\.__HCC_BOOT_CFG__\s*=")


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _public_base(request: Request) -> str:
    configured = _env("HCC_PUBLIC_URL")
    if configured:
        return configured.rstrip("/")
    return str(request.base_url).rstrip("/")


def _safe_json(value: Any) -> str:
    """JSON 序列化并转义内联 <script> 中的危险字符，防止 </script> 提前闭合。

    - "<" → "\\u003c"：JSON 解析后仍是原文，但 HTML 解析器不会再看到 "<"；
    - U+2028 / U+2029 在部分旧浏览器里等同于换行，直接去掉（配置里本就不会出现）。
    """
    text = json.dumps(value, ensure_ascii=False)
    text = text.replace("<", "\\u003c")
    return text.replace("\u2028", "").replace("\u2029", "")


def create_app(db_path: str | None = None, artifact_dir: str | None = None,
               static_dir: str | None = None,
               portal_auth: PortalAuth | None = None) -> FastAPI:
    data_dir = Path(_env("HCC_DATA_DIR", str(BASE_DIR / "data")))
    data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(db_path or str(data_dir / "hcc.db"))
    artifacts = Path(artifact_dir or _env(
        "HCC_ARTIFACT_DIR", str(BASE_DIR / "artifacts")
    )).resolve()
    web_dir = Path(static_dir or str(BASE_DIR / "static")).resolve()
    portal = portal_auth or PortalAuth(
        api_url=_env("PORTAL_API_URL", "http://192.168.40.194:6681"),
        web_url=_env("PORTAL_WEB_URL", "http://192.168.40.194:6680"),
        iam_api_url=_env(
            "PORTAL_IAM_API_URL",
            _env("PORTAL_PUBLIC_API_URL", "http://host.docker.internal:6681"),
        ),
        allowed_roles=set(
            role.strip()
            for role in _env("HCC_ALLOWED_ROLES", "admin,gm,IT,HCC,人事").split(",")
            if role.strip()
        ),
        required_permissions=set(
            code.strip()
            for code in _env("HCC_REQUIRED_PERMISSIONS", "hcc:app:access").split(",")
            if code.strip()
        ),
    )

    boot = BootStore(data_dir)

    app = FastAPI(
        title="HCC 主机资产中心 API",
        version=APP_VERSION,
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.store = store
    app.state.portal_auth = portal
    app.state.boot = boot
    agent_package_cache: dict[str, object] = {}
    agent_package_lock = threading.Lock()

    def agent_package(base_url: str) -> bytes:
        source = artifacts / "HostCollector.zip"
        if not source.is_file():
            raise HTTPException(
                status_code=503,
                detail="安装包尚未生成，请管理员先在源码目录运行 build_release.ps1",
            )
        stat = source.stat()
        cache_key = "%s|%s|%s|%s" % (base_url, stat.st_mtime_ns, stat.st_size, APP_VERSION)
        with agent_package_lock:
            if agent_package_cache.get("key") == cache_key:
                return agent_package_cache["data"]  # type: ignore[return-value]
            output = io.BytesIO()
            seed = json.dumps(
                {
                    "server": base_url,
                    "fallback_server": "http://192.168.40.194:7700",
                    "register_token": "",
                    "collect_time": "09:30",
                },
                ensure_ascii=False,
            ).encode("utf-8")
            with zipfile.ZipFile(source, "r") as source_zip:
                with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target_zip:
                    for info in source_zip.infolist():
                        if info.filename == "agent_seed.json":
                            continue
                        target_zip.writestr(info, source_zip.read(info.filename))
                    # 固定时间戳：保证同一发布包在容器重启后字节完全一致，
                    # 清单 sha256 与下载字节永远不会因注入文件的 ZIP 时间戳而不一致。
                    seed_info = zipfile.ZipInfo("agent_seed.json", (1980, 1, 1, 0, 0, 0))
                    seed_info.compress_type = zipfile.ZIP_DEFLATED
                    target_zip.writestr(seed_info, seed)
            data = output.getvalue()
            agent_package_cache["key"] = cache_key
            agent_package_cache["data"] = data
            return data

    # --------------------------------------------------- 3.2 托盘自动更新清单
    source_manifest_cache: dict[str, dict] = {}
    source_manifest_lock = threading.Lock()

    def release_notes() -> str:
        """发布说明：优先环境变量 HCC_RELEASE_NOTES，默认 3.6 启动动画。"""
        return _env("HCC_RELEASE_NOTES", "3.6 启动动画（系统页面 + 管理端托盘）")

    def artifact_file(target: str) -> Path:
        """更新包产物路径；缺失时按契约返回 503。"""
        name = "HostCollector.zip" if target == "agent" else "HCCAdminTray.zip"
        path = artifacts / name
        if not path.is_file():
            raise HTTPException(
                status_code=503,
                detail="安装包尚未生成，请管理员先在源码目录运行 build_release.ps1",
            )
        return path

    def release_date(source: Path) -> str:
        """发布包日期：取产物文件修改时间（即 build_release.ps1 打包时间）。"""
        return dt.datetime.fromtimestamp(source.stat().st_mtime).strftime("%Y-%m-%d")

    def manifest_for_agent(base_url: str) -> dict:
        """agent 更新清单。

        sha256/size 必须与 /api/source/download?target=agent 完全相同的字节：
        复用 agent_package(base_url) 的动态注入结果，并额外按 base_url + 源码 zip 的
        mtime/size + APP_VERSION 缓存清单，避免每次请求重复哈希 29MB 包。
        """
        source = artifact_file("agent")
        stat = source.stat()
        cache_key = "agent|%s|%s|%s|%s" % (
            base_url, stat.st_mtime_ns, stat.st_size, APP_VERSION
        )
        with source_manifest_lock:
            cached = source_manifest_cache.get(cache_key)
        if cached:
            return dict(cached)
        data = agent_package(base_url)  # 内部已有字节缓存，下载与清单共用同一份
        manifest = {
            "version": APP_VERSION,
            "date": release_date(source),
            "target": "agent",
            "name": "HCC HostCollector",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "download": "/api/source/download?target=agent",
        }
        with source_manifest_lock:
            for key in [k for k in source_manifest_cache if k.startswith("agent|")]:
                source_manifest_cache.pop(key, None)
            source_manifest_cache[cache_key] = manifest
        return dict(manifest)

    def manifest_for_admin() -> dict:
        """admin 更新清单：sha256/size 取 HCCAdminTray.zip 文件字节，按 mtime/size/版本缓存。"""
        source = artifact_file("admin")
        stat = source.stat()
        cache_key = "admin|%s|%s|%s" % (stat.st_mtime_ns, stat.st_size, APP_VERSION)
        with source_manifest_lock:
            cached = source_manifest_cache.get(cache_key)
        if cached:
            return dict(cached)
        data = source.read_bytes()
        manifest = {
            "version": APP_VERSION,
            "date": release_date(source),
            "target": "admin",
            "name": "HCC AdminTray",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "download": "/api/source/download?target=admin",
        }
        with source_manifest_lock:
            for key in [k for k in source_manifest_cache if k.startswith("admin|")]:
                source_manifest_cache.pop(key, None)
            source_manifest_cache[cache_key] = manifest
        return dict(manifest)

    def package_manifest(target: str, base_url: str) -> dict:
        """组装清单：sha256/size/date 走缓存，notes 每次按环境变量取（便于发布说明热更新）。"""
        manifest = manifest_for_agent(base_url) if target == "agent" else manifest_for_admin()
        manifest["notes"] = release_notes()
        return manifest

    def version_package_fields(target: str, base_url: str) -> tuple[str, int, str]:
        """给 /api/version 追加 sha256/size/date；产物缺失时保持接口可用（返回空值）。"""
        if target not in ("agent", "admin"):
            return "", 0, ""
        try:
            manifest = package_manifest(target, base_url)
        except HTTPException:
            return "", 0, ""
        return manifest["sha256"], manifest["size"], manifest["date"]

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "service": "hcc-api",
            "version": APP_VERSION,
            "server_time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    @app.get("/api/auth/sso-redirect")
    def sso_redirect(request: Request, path: str = "/"):
        target = safe_internal_path(path)
        callback = _public_base(request) + "/api/auth/sso/callback"
        return RedirectResponse(portal.login_url(callback, target), status_code=302)

    @app.get("/api/auth/sso/callback")
    def sso_callback(request: Request, code: str = "", path: str = "/"):
        target = safe_internal_path(path)
        if not code:
            return RedirectResponse(
                "/api/auth/sso-redirect?path=" + _url_quote(target),
                status_code=302,
            )
        try:
            exchanged = portal.exchange(code)
            token = str(exchanged.get("access_token") or "")
            me = portal.fetch_me(token)
            roles = [str(r) for r in me.get("roles") or []]
            if not token or not portal.allowed_roles.intersection(roles):
                return _no_access_response(me)
        except HTTPException as exc:
            if exc.status_code in (401, 403):
                return _no_access_response({})
            raise
        response = RedirectResponse(target, status_code=302)
        response.set_cookie(
            COOKIE_NAME,
            token,
            max_age=max(60, int(exchanged.get("expires_in") or 8 * 3600)),
            httponly=True,
            secure=_env("HCC_COOKIE_SECURE", "false").lower() == "true",
            samesite="lax",
            path="/",
        )
        return response

    @app.get("/api/auth/me")
    def auth_me(request: Request):
        user = portal.user(request)
        user.pop("token", None)
        user["portal_url"] = portal.web_url
        return user

    @app.get("/api/auth/portal")
    def auth_portal():
        return {"web_url": portal.web_url}

    @app.post("/api/auth/logout")
    def auth_logout():
        response = JSONResponse({
            "ok": True,
            "portal_logout_url": portal.web_url.rstrip("/") + "/logout",
        })
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    @app.post("/api/agent/register")
    def register(
        payload: dict = Body(...),
        x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
        x_register_token: str | None = Header(default=None, alias="X-Register-Token"),
    ):
        fingerprint = str(payload.get("机器指纹") or payload.get("fingerprint") or "").strip()
        if not fingerprint:
            raise HTTPException(status_code=422, detail="缺少机器指纹")
        expected_register = _env("HCC_REGISTER_TOKEN")
        auth_state = store.machine_auth_state(fingerprint, x_agent_token)
        if auth_state == "deleted":
            raise HTTPException(status_code=410, detail="机器已从资产系统删除")
        existing = store.existing_token(fingerprint)
        token_ok = bool(existing and x_agent_token
                        and secrets.compare_digest(existing, x_agent_token))
        register_ok = bool(
            expected_register and x_register_token
            and secrets.compare_digest(expected_register, x_register_token)
        )
        identity_ok = bool(
            existing and store.registration_identity_matches(fingerprint, payload)
        )
        if existing and not token_ok and not register_ok and not identity_ok:
            raise HTTPException(status_code=403, detail="机器令牌无效")
        if not existing and expected_register and not register_ok:
            raise HTTPException(status_code=403, detail="注册令牌无效")
        token = existing if token_ok else Store.new_token()
        try:
            return store.register_machine(payload, token)
        except ValueError as exc:
            # 3.7.1 T1：姓名/部门/入职时间必填，资料不完整直接 422（不写脏数据）
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def agent_auth(fingerprint: str, token: str | None) -> None:
        auth_state = store.machine_auth_state(fingerprint, token)
        if auth_state == "deleted":
            raise HTTPException(status_code=410, detail="机器已从资产系统删除")
        if auth_state != "active":
            raise HTTPException(status_code=403, detail="机器令牌无效，请重新配置")

    def agent_active(fingerprint: str, token: str | None) -> None:
        """令牌校验 + 3.1 回收状态校验：push/heartbeat/归还申请需拦截已回收设备。"""
        agent_auth(fingerprint, token)
        if store.machine_binding_state(fingerprint) in RECYCLED_BINDING_STATUSES:
            raise HTTPException(status_code=409, detail=RECYCLED_DETAIL)

    @app.get("/api/agent/state")
    def agent_state(
        fingerprint: str = Query(default=""),
        x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
    ):
        """3.6 托盘轮询状态：绑定/归还状态 + 是否等待验收/需要重新登录（不改变 409 行为）。"""
        fingerprint = fingerprint.strip()
        if not fingerprint:
            raise HTTPException(status_code=422, detail="缺少机器指纹")
        auth_state = store.machine_auth_state(fingerprint, x_agent_token)
        if auth_state == "deleted":
            raise HTTPException(status_code=410, detail="机器已从资产系统删除")
        if auth_state == "unknown":
            raise HTTPException(status_code=404, detail="机器不存在")
        if auth_state != "active":
            raise HTTPException(status_code=403, detail="机器令牌无效，请重新配置")
        state = store.machine_agent_state(fingerprint)
        if not state:
            raise HTTPException(status_code=404, detail="机器不存在")
        return state

    @app.post("/api/agent/push")
    def push(
        payload: dict = Body(...),
        x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
    ):
        fingerprint = str(payload.get("机器指纹") or "").strip()
        agent_active(fingerprint, x_agent_token)
        try:
            return store.push_snapshot(payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/agent/heartbeat")
    def heartbeat(
        payload: dict = Body(...),
        x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
    ):
        fingerprint = str(payload.get("机器指纹") or "").strip()
        agent_active(fingerprint, x_agent_token)
        try:
            return store.heartbeat(payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/agent/return-request")
    def agent_return_request(
        payload: dict = Body(...),
        x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
    ):
        """员工端提交设备归还/离职设备归还申请。"""
        fingerprint = str(payload.get("机器指纹") or payload.get("fingerprint") or "").strip()
        if not fingerprint:
            raise HTTPException(status_code=422, detail="缺少机器指纹")
        agent_active(fingerprint, x_agent_token)
        try:
            item = store.submit_return_request(payload)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {
            "id": item["id"],
            "状态": item["status"],
            "提交时间": item["submitted_at"],
            "类型": item["kind"],
            # 3.7：离职设备归还会生成入职基线 vs 离职快照的硬件差异报告
            "report_id": item.get("report_id"),
            "report_status": item.get("report_status") or "",
        }

    @app.get("/api/agent/return-request")
    def agent_return_request_state(
        fingerprint: str = Query(default=""),
        x_agent_token: str | None = Header(default=None, alias="X-Agent-Token"),
    ):
        """员工端查询自己最近一条归还申请状态（待验收/已验收）。"""
        fingerprint = fingerprint.strip()
        if not fingerprint:
            raise HTTPException(status_code=422, detail="缺少机器指纹")
        agent_auth(fingerprint, x_agent_token)
        item = store.pending_return_request(fingerprint)
        if item:
            # 同时给出中文字段，兼容托盘端两种读取方式
            item = {
                **item,
                "状态": item.get("status", ""),
                "类型": item.get("kind", ""),
                "提交时间": item.get("submitted_at", ""),
            }
        return {"item": item}

    @app.get("/api/version")
    def version_info(request: Request, target: str = "agent"):
        """版本信息：3.2 追加 sha256/size/date（保留旧字段兼容）。"""
        if target not in ("agent", "admin", "web"):
            raise HTTPException(status_code=404, detail="未知版本目标")
        download = ""
        if target in ("agent", "admin"):
            download = "/api/source/download?target=" + target
        sha256, size, date = version_package_fields(target, _public_base(request))
        return {
            "version": APP_VERSION,
            "target": target,
            "download": download,
            "notes": _env("HCC_RELEASE_NOTES", "版本核对与更新提醒"),
            "sha256": sha256,
            "size": size,
            "date": date,
        }

    @app.get("/api/agent/version")
    def agent_version(request: Request):
        return version_info(request, "agent")

    @app.get("/api/overview")
    def overview(request: Request):
        portal.user(request)
        return store.overview(int(_env("HCC_ONLINE_MINUTES", "15")))

    @app.get("/api/boot-config")
    def get_boot_config(request: Request):
        """启动动画配置：登录用户可读（设置页与 / 注入共用同一份）。"""
        portal.user(request)
        return {"ok": True, "config": boot.load(), "defaults": dict(DEFAULTS)}

    @app.post("/api/boot-config")
    def update_boot_config(request: Request, payload: Any = Body(...)):
        """按 patch 合并并落盘；只接受 JSON 对象（未知键会被忽略）。"""
        portal.user(request)
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="请求体必须是 JSON 对象")
        return {"ok": True, "config": boot.save(payload), "defaults": dict(DEFAULTS)}

    @app.get("/api/machines")
    def machines(
        request: Request,
        q: str = "",
        department: str = "",
        state: str = "",
    ):
        portal.user(request)
        return {"items": store.machines(q, department, state)}

    @app.get("/api/machines/{fingerprint}")
    def machine_detail(
        fingerprint: str,
        request: Request,
    ):
        portal.user(request)
        item = store.machine(unquote(fingerprint))
        if not item:
            raise HTTPException(status_code=404, detail="机器不存在")
        return item

    @app.patch("/api/machines/{fingerprint}/enabled")
    def set_machine_enabled(
        fingerprint: str,
        request: Request,
        payload: dict = Body(...),
    ):
        portal.user(request)
        enabled = payload.get("enabled")
        if not isinstance(enabled, bool):
            raise HTTPException(status_code=422, detail="enabled 必须是布尔值")
        item = store.set_machine_enabled(unquote(fingerprint), enabled)
        if not item:
            raise HTTPException(status_code=404, detail="机器不存在")
        return item

    @app.delete("/api/machines/{fingerprint}")
    def delete_machine(fingerprint: str, request: Request):
        portal.user(request)
        if not store.delete_machine(unquote(fingerprint)):
            raise HTTPException(status_code=404, detail="机器不存在")
        return {
            "status": "deleted",
            "fingerprint": fingerprint,
            "tray_removal": "机器端将在下一次心跳时自动卸载托盘",
        }

    @app.post("/api/machines/{fingerprint}/unbind")
    def unbind_machine(
        fingerprint: str,
        request: Request,
        payload: dict | None = Body(default=None),
    ):
        """解除设备绑定：默认标记「设备回收」，可通过 body.kind 指定回收类型。"""
        user = portal.user(request)
        kind = str((payload or {}).get("kind") or "设备回收").strip()
        if kind not in UNBIND_KINDS:
            raise HTTPException(
                status_code=422,
                detail="解绑类型无效，应为：设备回收 / 离职设备回收 / 设备正常归还",
            )
        operator = user.get("display_name") or user.get("username") or ""
        try:
            item = store.unbind_machine(unquote(fingerprint), kind, operator)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not item:
            raise HTTPException(status_code=404, detail="机器不存在")
        return item

    @app.get("/api/return-requests")
    def return_requests(
        request: Request,
        status: str = "",
        limit: int = Query(default=100, ge=1),
    ):
        portal.user(request)
        return {"items": store.return_requests(status, limit)}

    @app.post("/api/return-requests/{request_id}/accept")
    def accept_return_request(request_id: int, request: Request):
        """管理员确认验收：解绑设备并标记离职设备回收/设备正常归还。"""
        user = portal.user(request)
        operator = user.get("display_name") or user.get("username") or ""
        try:
            result = store.accept_return_request(request_id, operator)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="归还申请不存在")
        request_item, machine_item = result
        return {"request": request_item, "machine": machine_item}

    def parse_date_range(raw_from: Any, raw_to: Any) -> tuple[str, str]:
        """校验 parts-changes 的 from/to（YYYY-MM-DD，可空）；非法/from>to -> 422。"""

        def parse(value: Any) -> str:
            text = str(value or "").strip()
            if not text:
                return ""
            # 严格 YYYY-MM-DD：strptime 会接受 2026-1-1，导致字符串范围比较错位
            if (len(text) != 10 or text[4] != "-" or text[7] != "-"
                    or not (text[:4].isdigit() and text[5:7].isdigit()
                            and text[8:].isdigit())):
                raise HTTPException(
                    status_code=422, detail="日期格式应为 YYYY-MM-DD"
                )
            try:
                dt.datetime.strptime(text, "%Y-%m-%d")
            except ValueError as exc:
                raise HTTPException(
                    status_code=422, detail="日期格式应为 YYYY-MM-DD"
                ) from exc
            return text

        first, last = parse(raw_from), parse(raw_to)
        if first and last and first > last:
            raise HTTPException(status_code=422, detail="开始日期不能晚于结束日期")
        return first, last

    @app.get("/api/parts-changes")
    def parts_changes(
        request: Request,
        part: str = "",
        limit: int = Query(default=100, ge=1),
        date_from: str = Query(default="", alias="from"),
        date_to: str = Query(default="", alias="to"),
        employee_id: int | None = None,
    ):
        portal.user(request)
        first, last = parse_date_range(date_from, date_to)
        return {"items": store.parts_changes(
            limit=limit, part=part, date_from=first, date_to=last,
            employee_id=employee_id,
        )}

    @app.put("/api/parts-changes/{change_id}/note")
    def update_parts_change_note(change_id: int, request: Request,
                                 payload: Any = Body(...)):
        """配件更换记录人工备注（审计）：空备注=清除；操作人取当前门户用户。"""
        user = portal.user(request)
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        operator = user.get("display_name") or user.get("username") or ""
        try:
            item = store.set_change_note(change_id, payload.get("note", ""), operator)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not item:
            raise HTTPException(status_code=404, detail="配件变更记录不存在")
        return item

    @app.get("/api/parts-changes/export.xlsx")
    def export_parts_changes(
        request: Request,
        part: str = "",
        date_from: str = Query(default="", alias="from"),
        date_to: str = Query(default="", alias="to"),
        employee_id: int | None = None,
    ):
        """按配件类别 + 检测日期范围 + 使用人导出配件更换记录（无记录也导出仅表头）。"""
        portal.user(request)
        first, last = parse_date_range(date_from, date_to)
        items = store.parts_changes_export(
            part=part, date_from=first, date_to=last, employee_id=employee_id
        )
        content = _parts_changes_xlsx(items)
        filename = "配件更换记录_%s_%s.xlsx" % (first or "全部", last or "全部")
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename*=UTF-8''%s"
                     % _url_quote(filename)},
        )

    @app.get("/api/employees")
    def employees(request: Request, include_deleted: bool = False):
        portal.user(request)
        return {"items": store.employees(include_deleted=include_deleted)}

    @app.delete("/api/employees/{employee_id}")
    def delete_employee(employee_id: int, request: Request):
        """3.6 软删除人员；仍有在绑设备返回 409，不存在返回 404。"""
        portal.user(request)
        employee = next(
            (item for item in store.employees(include_deleted=True)
             if item["id"] == employee_id),
            None,
        )
        ok, message = store.delete_employee(employee_id)
        if not ok:
            if message == "人员不存在":
                raise HTTPException(status_code=404, detail=message)
            raise HTTPException(status_code=409, detail=message)
        return {"status": "deleted",
                "name": (employee or {}).get("employee_name", "")}

    @app.post("/api/employees/{employee_id}/resign")
    def resign_employee(employee_id: int, request: Request):
        """3.7 离职确认：标记员工离职，并批量回收其全部在绑设备（离职设备回收）。"""
        user = portal.user(request)
        operator = user.get("display_name") or user.get("username") or ""
        result = store.resign_employee(employee_id, operator)
        if not result:
            raise HTTPException(status_code=404, detail="人员不存在")
        return result

    @app.get("/api/employees/{employee_id}/hardware-reports")
    def employee_hardware_reports(employee_id: int, request: Request):
        portal.user(request)
        return {"items": store.hardware_reports(employee_id=employee_id)}

    @app.get("/api/employees/{employee_id}/asset-history")
    def employee_asset_history(employee_id: int, request: Request):
        """3.7 设备资产查询：人员信息 + 在用设备 + 领用/归还历史 + 租约期配件变更。"""
        portal.user(request)
        item = store.employee_asset_history(employee_id)
        if not item:
            raise HTTPException(status_code=404, detail="人员不存在")
        return item

    @app.get("/api/machines/{fingerprint}/hardware-reports")
    def machine_hardware_reports(fingerprint: str, request: Request):
        portal.user(request)
        return {"items": store.hardware_reports(fingerprint=unquote(fingerprint))}

    @app.get("/api/hardware-reports")
    def hardware_reports(
        request: Request,
        employee_id: int | None = None,
        status: str = "",
        q: str = "",
    ):
        """3.7 硬件差异报告独立页面列表：支持人员/状态/关键字筛选，按报告时间倒序。"""
        portal.user(request)
        return {"items": store.hardware_reports(
            employee_id=employee_id, status=status, q=q
        )}

    @app.get("/api/employees/{employee_id}/hardware-reports/export.xlsx")
    def employee_hardware_reports_export(employee_id: int, request: Request):
        """3.7 人员级别聚合导出：汇总 sheet + 每份报告一个 sheet（主机名_报告id）。"""
        portal.user(request)
        employee = next(
            (item for item in store.employees(include_deleted=True)
             if item["id"] == employee_id),
            None,
        )
        if not employee:
            raise HTTPException(status_code=404, detail="人员不存在")
        items = store.hardware_reports(employee_id=employee_id)
        if not items:
            raise HTTPException(status_code=404, detail="暂无硬件差异报告")
        reports = [item for item in (store.hardware_report(row["id"]) for row in items)
                   if item]
        content = _hardware_reports_export_xlsx(items, reports)
        name = str(employee.get("employee_name") or "未知员工")
        filename = "硬件差异报告_%s_全部设备.xlsx" % name
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename*=UTF-8''%s"
                     % _url_quote(filename)},
        )

    @app.put("/api/hardware-reports/{report_id}/notes")
    def update_hardware_report_notes(report_id: int, request: Request,
                                     payload: Any = Body(...)):
        """3.7 增强：全量覆盖报告的差异项备注（items[].note）与管理员备注 remark。"""
        portal.user(request)
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="请求体必须是 JSON 对象")
        raw_items = payload.get("items", [])
        if raw_items is None:
            raw_items = []
        if not isinstance(raw_items, list):
            raise HTTPException(status_code=422, detail="items 必须是数组")
        try:
            item = store.set_hardware_report_notes(
                report_id, payload.get("remark", ""), raw_items
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not item:
            raise HTTPException(status_code=404, detail="硬件差异报告不存在")
        return item

    @app.get("/api/hardware-reports/{report_id}")
    def hardware_report_detail(report_id: int, request: Request):
        portal.user(request)
        item = store.hardware_report(report_id)
        if not item:
            raise HTTPException(status_code=404, detail="硬件差异报告不存在")
        return item

    @app.get("/api/hardware-reports/{report_id}/export.xlsx")
    def hardware_report_export(report_id: int, request: Request):
        portal.user(request)
        item = store.hardware_report(report_id)
        if not item:
            raise HTTPException(status_code=404, detail="硬件差异报告不存在")
        content = _hardware_report_xlsx(item)
        name = str((item.get("employee") or {}).get("name") or "未知员工")
        machine = item.get("machine") or {}
        serial = str(machine.get("device_serial") or machine.get("fingerprint") or "")
        filename = "硬件差异报告_%s_%s.xlsx" % (name, serial)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename*=UTF-8''%s"
                     % _url_quote(filename)},
        )

    # ----------------------------------------------------- 3.5 部门主数据
    @app.get("/api/departments")
    def departments(request: Request):
        portal.user(request)
        return {"items": store.departments()}

    @app.get("/api/public/departments")
    def public_departments():
        """免认证：员工端资料对话框下拉用，只返回有序名称数组，不暴露人员/设备计数。"""
        return {"items": store.department_names()}

    def _department_payload(payload: dict) -> tuple[bool, str | None, Any]:
        """解析部门提交体：返回 (是否有 name 字段, name, sort_order)。"""
        has_name = "name" in payload or "部门" in payload
        name = payload.get("name", payload.get("部门")) if has_name else None
        sort_order = payload.get("sort_order") if "sort_order" in payload else None
        if sort_order == "":
            sort_order = None
        return has_name, name, sort_order

    def _department_error(exc: ValueError) -> HTTPException:
        detail = str(exc)
        if "已存在" in detail or "冲突" in detail:
            return HTTPException(status_code=409, detail=detail)
        return HTTPException(status_code=422, detail=detail)

    @app.post("/api/departments", status_code=201)
    def add_department(request: Request, payload: dict = Body(...)):
        portal.user(request)
        _, name, sort_order = _department_payload(payload)
        try:
            return store.add_department(name or "", sort_order if sort_order is not None else 0)
        except ValueError as exc:
            raise _department_error(exc) from exc

    @app.patch("/api/departments/{department_id}")
    def update_department(
        department_id: int,
        request: Request,
        payload: dict = Body(...),
    ):
        portal.user(request)
        has_name, name, sort_order = _department_payload(payload)
        if has_name and name is None:
            raise HTTPException(status_code=422, detail="部门名称不能为空")
        if not has_name and sort_order is None:
            raise HTTPException(status_code=422, detail="无可更新的字段")
        try:
            item = store.rename_department(
                department_id,
                name if has_name else None,
                sort_order,
            )
        except ValueError as exc:
            raise _department_error(exc) from exc
        if not item:
            raise HTTPException(status_code=404, detail="部门不存在")
        return item

    @app.delete("/api/departments/{department_id}")
    def delete_department(department_id: int, request: Request):
        portal.user(request)
        item = next(
            (row for row in store.departments() if row["id"] == department_id), None
        )
        ok, message = store.delete_department(department_id)
        if not ok:
            if message == "部门不存在":
                raise HTTPException(status_code=404, detail=message)
            raise HTTPException(status_code=409, detail=message)
        return {"status": "deleted", "name": (item or {}).get("name", "")}


    @app.get("/api/changes")
    def changes(request: Request):
        portal.user(request)
        return {"items": store.changes()}

    @app.get("/api/records")
    def records(request: Request):
        portal.user(request)
        return {"items": store.records()}

    def parse_month(raw: str) -> str:
        """校验报表月份 YYYY-MM；空值取当前月，格式非法 -> 422。"""
        month = (raw or "").strip()
        if not month:
            return dt.date.today().strftime("%Y-%m")
        if not MONTH_RE.match(month):
            raise HTTPException(status_code=422, detail="月份格式应为 YYYY-MM")
        return month

    @app.get("/api/report/months")
    def report_months(request: Request):
        """有快照的月份（近 24 个）+ 当前月，供报表页月份下拉/chips。"""
        portal.user(request)
        return {"items": store.snapshot_months(24)}

    @app.get("/api/report/preview")
    def report_preview(request: Request, month: str = Query(default="")):
        """月度报表在线预览：数据与 /api/export/xlsx 同源。"""
        portal.user(request)
        month = parse_month(month)
        prepared = prepare_month_report(store, month)
        return {
            "month": month,
            "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stats": report_stats(prepared),
            "ledger": prepared["ledger"],
            "months": store.snapshot_months(24),
            "sections": report_sections(prepared),
        }

    @app.get("/api/export/xlsx")
    def export_xlsx(
        request: Request,
        month: str = Query(default=""),
    ):
        portal.user(request)
        month = parse_month(month)
        content = build_month_xlsx(store, month)
        filename = "主机资产报表_%s.xlsx" % month
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename*=UTF-8''%s"
                     % _url_quote(filename)},
        )

    @app.get("/api/source/version")
    def source_version(request: Request, target: str = "agent"):
        """托盘自动更新清单（免认证）：version/date/name/size/sha256/download/notes。"""
        if target not in ("agent", "admin"):
            raise HTTPException(status_code=404, detail="未知更新目标")
        return package_manifest(target, _public_base(request))

    @app.get("/api/source/download")
    def source_download(request: Request, target: str = "agent"):
        names = {
            "agent": "HostCollector.zip",
            "admin": "HCCAdminTray.zip",
            "source": "hcc-source.zip",
        }
        name = names.get(target)
        if not name:
            raise HTTPException(status_code=404, detail="未知下载目标")
        path = artifacts / name
        if target == "agent" and name == "HostCollector.zip":
            data = agent_package(_public_base(request))
            return Response(
                content=data,
                media_type="application/zip",
                headers={
                    "Content-Disposition": "attachment; filename*=UTF-8''%s"
                    % _url_quote(name)
                },
            )
        if not path.is_file():
            raise HTTPException(
                status_code=503,
                detail="安装包尚未生成，请管理员先在源码目录运行 build_release.ps1",
            )
        return FileResponse(
            path,
            media_type="application/octet-stream",
            filename=name,
        )

    @app.get("/api/source/install", response_class=HTMLResponse)
    def install_script(request: Request, target: str = "agent"):
        if target not in ("agent", "admin"):
            raise HTTPException(status_code=404, detail="未知安装目标")
        template_name = "install_agent.ps1" if target == "agent" else "install_admin.ps1"
        template = (BASE_DIR / "deploy" / template_name).read_text(encoding="utf-8")
        server_url = _public_base(request).replace("'", "''")
        script = (template
                  .replace("__HCC_SERVER__", server_url)
                  .replace("__HCC_PORTAL_API__",
                           _env("PORTAL_PUBLIC_API_URL", "http://192.168.40.194:6681")
                           .replace("'", "''"))
                  .replace("__HCC_REGISTER_TOKEN__", ""))
        return HTMLResponse(script, media_type="text/plain; charset=utf-8")

    @app.get("/api/source/installer.cmd")
    def installer_cmd(request: Request, target: str = "agent"):
        """3.7.1：双击即装入口（免认证）。

        返回 Windows .cmd 批处理附件：内部调用 /api/source/install 动态脚本并执行，
        便于管理员把下载的 .cmd 直接发给员工双击安装（无需手动执行 PowerShell）。
        """
        if target not in ("agent", "admin"):
            raise HTTPException(status_code=404, detail="未知安装目标")
        meta = _INSTALLER_TARGETS[target]
        content = _installer_cmd(target, _public_base(request))
        return Response(
            content=content,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": (
                    'attachment; filename="installer_%s.cmd"; filename*=UTF-8\'\'%s'
                    % (target, _url_quote(meta["filename"]))
                )
            },
        )

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    if (web_dir / "index.html").is_file():
        app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")

        @app.get("/", response_class=HTMLResponse)
        def index(request: Request):
            html = (web_dir / "index.html").read_text(encoding="utf-8")
            if not BOOT_CFG_INJECT_RE.search(html):
                snippet = "<script>window.__HCC_BOOT_CFG__=%s;</script>" % _safe_json(
                    boot.load()
                )
                if "</head>" in html:
                    html = html.replace("</head>", snippet + "</head>", 1)
                else:
                    html = snippet + html
            return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    return app


def _url_quote(value: str) -> str:
    from urllib.parse import quote
    return quote(value, safe="")


# ---------------------------------------------------------------- 一键安装 .cmd
_INSTALLER_TARGETS = {
    "agent": {
        "label": "员工端",
        "filename": "HCC员工端一键安装.cmd",
        "title": "HCC 主机资产中心 - 员工端一键安装",
        "hint": "安装完成后员工端托盘会自动运行，并按采集计划上报主机资产信息。",
    },
    "admin": {
        "label": "管理端",
        "filename": "HCC管理端一键安装.cmd",
        "title": "HCC 主机资产中心 - 管理端一键安装",
        "hint": "安装完成后管理端托盘会自动运行，用于每日汇总与推送。",
    },
}


def _cmd_safe_base(base_url: str) -> str:
    """清洗服务端 base：去掉会破坏批处理/注入的字符，非法时退回本地地址。"""
    base = str(base_url or "").strip().rstrip("/")
    base = re.sub(r'[\r\n"`]', "", base)
    if not re.match(r"^https?://", base, re.I):
        base = "http://127.0.0.1:7700"
    return base


def _cmd_echo_text(value: str) -> str:
    """echo 行里的批处理转义：^ & | < > 与百分号。"""
    text = str(value or "")
    text = text.replace("^", "^^").replace("%", "%%")
    for char in ("&", "|", "<", ">"):
        text = text.replace(char, "^" + char)
    return text


def _installer_cmd(target: str, base_url: str) -> bytes:
    """生成双击即装的 Windows .cmd 内容（UTF-8 + CRLF，内部调用 install 接口）。"""
    meta = _INSTALLER_TARGETS[target]
    base = _cmd_safe_base(base_url)
    # PowerShell 单引号字符串内：单引号翻倍；批处理里百分号转义
    url_ps = (base.replace("'", "''").replace("%", "%%")
              + "/api/source/install?target=" + target)
    base_echo = _cmd_echo_text(base)
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "title " + meta["title"],
        "setlocal",
        "echo ============================================================",
        "echo   " + meta["title"],
        "echo ============================================================",
        "echo.",
        "echo 服务端：" + base_echo,
        "echo 即将拉取安装脚本并执行，请稍候...",
        "echo 如出现 UAC 或安全软件提示，请选择「是 / 允许」。",
        "echo.",
        'powershell -NoProfile -ExecutionPolicy Bypass -Command '
        '"irm \'%s\' | iex"' % url_ps,
        'set "HCC_EXIT_CODE=%ERRORLEVEL%"',
        "echo.",
        'if not "%HCC_EXIT_CODE%"=="0" goto :failed',
        "echo [完成] 安装成功。",
        "echo " + _cmd_echo_text(meta["hint"]),
        "echo.",
        "echo 按任意键关闭窗口...",
        "pause >nul",
        "endlocal",
        "exit /b 0",
        "",
        ":failed",
        "echo [错误] 安装失败（退出码 %HCC_EXIT_CODE%）。",
        "echo 请确认本机能访问 " + base_echo + "，或联系 IT 管理员获取离线安装包。",
        "echo.",
        "pause",
        "endlocal",
        "exit /b %HCC_EXIT_CODE%",
    ]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def _parts_changes_xlsx(items: list) -> bytes:
    """配件更换记录导出：序号/检测时间/设备名/姓名/部门/配件类别/字段/变更前/变更后/备注/操作人/备注时间。"""
    from openpyxl import Workbook

    styles = _xlsx_styles()
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet("配件更换记录")
    headers = ["序号", "检测时间", "设备名", "姓名", "部门", "配件类别", "字段",
               "变更前", "变更后", "备注", "操作人", "备注时间"]
    rows = [[
        index,
        item.get("detected_at", ""),
        item.get("hostname", "") or item.get("fingerprint", ""),
        item.get("employee_name", ""),
        item.get("department", ""),
        item.get("part", ""),
        item.get("field", ""),
        item.get("old_value", ""),
        item.get("new_value", ""),
        item.get("note", ""),
        item.get("note_operator", ""),
        item.get("note_updated_at", ""),
    ] for index, item in enumerate(items, start=1)]
    _add_xlsx_table(ws, headers, rows,
                    [8, 20, 18, 14, 16, 12, 14, 32, 32, 30, 14, 20], styles)
    ws.freeze_panes = "A2"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _xlsx_styles() -> dict:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    thin = Side(style="thin", color="BFBFBF")
    return {
        "hdr_fill": PatternFill("solid", fgColor="D9E1F2"),
        "hdr_font": Font(bold=True, size=11),
        "title_font": Font(bold=True, size=12),
        "border": Border(left=thin, right=thin, top=thin, bottom=thin),
        "wrap": Alignment(vertical="center", wrap_text=True),
    }


def _add_xlsx_table(ws, headers: list, rows: list, widths: list,
                    styles: dict, start_row: int = 1) -> int:
    """从 start_row 开始写一个表格（表头+数据），返回下一个空行号。"""
    from openpyxl.utils import get_column_letter

    row_index = start_row
    for column, header in enumerate(headers, start=1):
        cell = ws.cell(row=row_index, column=column, value=header)
        cell.fill = styles["hdr_fill"]
        cell.font = styles["hdr_font"]
        cell.border = styles["border"]
        cell.alignment = styles["wrap"]
        if column - 1 < len(widths):
            ws.column_dimensions[get_column_letter(column)].width = widths[column - 1]
    row_index += 1
    for row in rows:
        for column, value in enumerate(row, start=1):
            cell = ws.cell(row=row_index, column=column, value=value)
            cell.border = styles["border"]
            cell.alignment = styles["wrap"]
        row_index += 1
    return row_index


def _report_info_rows(report: dict) -> list[list]:
    employee = report.get("employee") or {}
    machine = report.get("machine") or {}
    diff = report.get("diff") or {}
    return [
        ["报告编号", report.get("id", "")],
        ["员工姓名", employee.get("name", "")],
        ["员工工号", employee.get("id", "")],
        ["职务", employee.get("position", "")],
        ["主机名", machine.get("hostname", "")],
        ["设备序列号", machine.get("device_serial", "")],
        ["机器指纹", machine.get("fingerprint", "")],
        ["报告时间", report.get("created_at", "")],
        ["差异状态", diff.get("status", "")],
        ["差异项数", len(diff.get("items") or [])],
        ["管理员备注", report.get("remark", "")],
    ]


def _report_hardware_rows(report: dict, key: str) -> list[list]:
    block = report.get(key) or {}
    rows = [["采集时间", block.get("collected_at", "")]]
    for name in ("处理器", "内存", "硬盘", "显卡"):
        rows.append([name, (block.get("hardware") or {}).get(name, "")])
    return rows


def _report_diff_rows(report: dict) -> list[list]:
    diff = report.get("diff") or {}
    items = diff.get("items") or []
    rows = [[item.get("category", ""), item.get("change", ""),
             item.get("baseline", ""), item.get("current", ""),
             item.get("detail", ""), item.get("note", "")] for item in items]
    if not rows:
        status = str(diff.get("status") or report.get("status") or "")
        if (status == "资料不完整"
                or str(report.get("summary") or "").startswith("资料不完整")):
            rows = [["—", "资料不完整", "—", "—",
                     report.get("summary") or "缺少入职基线或离职硬件快照，资料不完整",
                     ""]]
        else:
            rows = [["—", "硬件一致", "—", "—",
                     "未发现硬件差异（入职基线与离职当前一致）", ""]]
    return rows


def _report_sheet_sections(report: dict) -> list[tuple]:
    return [
        ("报告信息", ["项目", "内容"], _report_info_rows(report)),
        ("入职基线", ["项目", "内容"], _report_hardware_rows(report, "baseline")),
        ("离职当前", ["项目", "内容"], _report_hardware_rows(report, "current")),
        ("差异清单", ["分类", "变更类型", "入职基线", "离职当前", "说明", "备注"],
         _report_diff_rows(report)),
    ]


def _hardware_report_xlsx(report: dict) -> bytes:
    """单份硬件差异报告 Excel：报告信息 / 入职基线 / 离职当前 / 差异清单。"""
    from openpyxl import Workbook

    styles = _xlsx_styles()
    wb = Workbook()
    wb.remove(wb.active)
    for title, headers, rows in _report_sheet_sections(report):
        ws = wb.create_sheet(title)
        widths = [18, 48] if title == "报告信息" else (
            [18, 72] if title in ("入职基线", "离职当前") else [12, 14, 34, 34, 46, 30]
        )
        _add_xlsx_table(ws, headers, rows, widths, styles)
        ws.freeze_panes = "A2"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _safe_report_sheet_name(hostname: str, report_id: Any,
                            existing: list[str]) -> str:
    """报告 sheet 名：`<主机名>_<报告id>`，替换 Excel 非法字符并保证唯一/≤31 字符。"""
    base = "%s_%s" % (str(hostname or "").strip() or "设备", report_id)
    base = re.sub(r"[\[\]:*?/\\]", "_", base).strip() or ("报告_%s" % report_id)
    name = base[:31]
    sequence = 2
    while name in existing:
        suffix = "_%d" % sequence
        name = base[:max(1, 31 - len(suffix))] + suffix
        sequence += 1
    return name


def _hardware_reports_export_xlsx(items: list, reports: list) -> bytes:
    """人员全部机器报告聚合导出：汇总 sheet + 每份报告一个 sheet（内容同单份导出）。"""
    from openpyxl import Workbook

    styles = _xlsx_styles()
    wb = Workbook()
    wb.remove(wb.active)
    summary_ws = wb.create_sheet("汇总")
    summary_rows = [
        [index, item.get("employee_name", ""), item.get("employee_id", ""),
         item.get("hostname", ""), item.get("device_serial", ""),
         item.get("status", ""), item.get("summary", ""),
         item.get("remark", ""), item.get("created_at", "")]
        for index, item in enumerate(items, start=1)
    ]
    _add_xlsx_table(
        summary_ws,
        ["序号", "员工姓名", "工号", "主机名", "设备序列号", "状态", "摘要",
         "管理员备注", "报告时间"],
        summary_rows, [8, 18, 10, 20, 22, 10, 36, 36, 20], styles,
    )
    summary_ws.freeze_panes = "A2"
    for item, report in zip(items, reports):
        name = _safe_report_sheet_name(item.get("hostname"), item.get("id"),
                                       wb.sheetnames)
        ws = wb.create_sheet(name)
        for column, width in zip("ABCDEF", (18, 40, 34, 34, 46, 30)):
            ws.column_dimensions[column].width = width
        row = 1
        for title, headers, rows in _report_sheet_sections(report):
            title_cell = ws.cell(row=row, column=1, value=title)
            title_cell.font = styles["title_font"]
            row += 1
            row = _add_xlsx_table(ws, headers, rows, [], styles, start_row=row)
            row += 1  # 分块之间留一个空行
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# 延迟创建 FastAPI 实例：测试/工具脚本 import 本模块时不再触发 create_app()
# 去碰默认数据目录（生产库），只有真正取用 `server.api:app`（uvicorn 启动）时才创建。
_app = None


def __getattr__(name: str):
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def _no_access_response(me: dict) -> HTMLResponse:
    import html
    username = html.escape(str(me.get("display_name") or me.get("username") or "当前账号"))
    roles = "、".join(html.escape(str(r)) for r in me.get("roles") or []) or "未分配角色"
    return HTMLResponse(
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>无访问权限</title>
<body style="margin:0;background:#080e19;color:#eef5ff;font-family:'Microsoft YaHei UI',sans-serif">
<main style="max-width:520px;margin:14vh auto;padding:34px;border:1px solid #243550;
border-radius:18px;background:#101b2d">
<h1 style="margin:0 0 12px;font-size:26px">无访问权限</h1>
<p style="color:#8ea1ba;line-height:1.8">账号 <b style="color:#eef5ff">%s</b>
的门户角色为 <b style="color:#eef5ff">%s</b>，当前角色未被授权进入主机资产中心。</p>
<p style="color:#6f89a5;font-size:13px">请联系门户管理员为对应角色分配 <b style="color:#eef5ff">hcc:app:access</b> 权限点（旧门户也可分配 admin、gm、IT、HCC、人事 角色）。</p>
<a href="%s" style="display:inline-block;margin-top:12px;padding:10px 16px;border-radius:9px;
background:#3277e8;color:white;text-decoration:none">返回企业门户</a>
</main></body></html>""" % (username, roles, _env(
            "PORTAL_WEB_URL", "http://192.168.40.194:6680"
        )),
        status_code=403,
    )
