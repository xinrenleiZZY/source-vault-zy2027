"""Portal RBAC, fine-grained permissions and business-object ownership."""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from typing import Any, Iterable

import httpx
from fastapi import Depends, HTTPException, Request, status

from . import audit_context, config, security, store


def _code(resource: str, action: str) -> str:
    return f"{config.PORTAL_APP_CODE}:{resource}:{action}"


def _permission(
    resource: str,
    action: str,
    name: str,
    *,
    kind: str = "api",
    description: str = "",
    method: str = "*",
    path_pattern: str = "",
    sort_order: int = 0,
) -> dict[str, Any]:
    return {
        "code": _code(resource, action),
        "name": name,
        "type": kind,
        "resource": resource,
        "action": action,
        "description": description,
        "http_method": method,
        "path_pattern": path_pattern,
        "sort_order": sort_order,
    }


PERMISSIONS: list[dict[str, Any]] = [
    _permission("data_scope", "all", "查看和管理全部业务数据", kind="field", description="授予后不受创建人限制；未授予时仅能访问本人的方案、客户、任务关联数据和素材。", method="*", sort_order=5),
    _permission("dashboard", "read", "查看首页仪表盘", method="GET", path_pattern="/api/data/stats", sort_order=10),
    _permission("flow", "read", "查看实时流程大屏", method="GET", path_pattern="/api/flows", sort_order=20),
    _permission("monitor", "read", "查看系统状态监控", method="GET", path_pattern="/api/browser/status", sort_order=30),
    _permission("monitor", "execute", "启动、停止和调试浏览器/监听/队列", method="POST", path_pattern="/api/browser*", sort_order=40),
    _permission("task", "read", "查看任务、流程结果和日志", method="GET", path_pattern="/api/campaigns*", sort_order=50),
    _permission("task", "create", "创建任务", method="POST", path_pattern="/api/campaigns", sort_order=60),
    _permission("task", "update", "修改任务和任务参数", method="PUT", path_pattern="/api/campaigns/*", sort_order=70),
    _permission("task", "delete", "归档或删除任务", method="DELETE", path_pattern="/api/campaigns/*", sort_order=80),
    _permission("task", "execute", "启动、采集、追问、终止和补发", method="POST", path_pattern="/api/campaigns/*", sort_order=90),
    _permission("task", "export", "导出比价任务数据", method="GET", path_pattern="/api/campaigns/*/price-report*", sort_order=100),
    _permission("pricing_plan", "read", "查看比价配置方案", method="GET", path_pattern="/api/pricing-templates", sort_order=110),
    _permission("pricing_plan", "create", "创建或复制比价配置方案", method="POST", path_pattern="/api/pricing-templates", sort_order=120),
    _permission("pricing_plan", "update", "修改比价配置方案", description="管理员、主管和 GM 可修改全部方案；采购岗位仅限本人创建的方案。", method="PUT", path_pattern="/api/pricing-templates/*", sort_order=130),
    _permission("pricing_plan", "delete", "删除比价配置方案", description="管理员、主管和 GM 可删除全部方案；采购岗位仅限本人创建的方案。", method="DELETE", path_pattern="/api/pricing-templates/*", sort_order=140),
    _permission("compare", "read", "查看比价表和报价台账", method="GET", path_pattern="/api/data/compare", sort_order=150),
    _permission("compare", "export", "导出比价表", method="GET", path_pattern="/api/data/export/compare*", sort_order=160),
    _permission("customer", "read", "查看客户、会话和消息", description="管理员、主管和 GM 可查看全部客户；采购岗位仅限本人任务关联的客户。", method="GET", path_pattern="/api/data/customer*", sort_order=170),
    _permission("customer", "manage", "维护客户名单和跟进状态", method="POST", path_pattern="/api/settings/lists", sort_order=180),
    _permission("customer", "export", "导出客户数据", description="管理员、主管和 GM 可导出全部客户；采购岗位仅限本人任务关联的客户。", method="GET", path_pattern="/api/data/export/customer*", sort_order=190),
    _permission("image", "read", "查看图片库", description="管理员、主管和 GM 可查看全部图片；采购岗位仅限本人上传的图片。", method="GET", path_pattern="/api/library/images*", sort_order=200),
    _permission("image", "create", "上传图片", description="管理员、主管和 GM 可维护全部图片；采购岗位可上传本人图片。", method="POST", path_pattern="/api/library/images*", sort_order=210),
    _permission("image", "update", "修改图片绑定", description="管理员、主管和 GM 可修改全部图片；采购岗位仅限本人上传的图片。", method="PUT", path_pattern="/api/library/images*", sort_order=220),
    _permission("image", "delete", "删除图片", description="管理员、主管和 GM 可删除全部图片；采购岗位仅限本人上传的图片。", method="DELETE", path_pattern="/api/library/images*", sort_order=230),
    _permission("phrase", "read", "查看快捷短语", description="管理员、主管和 GM 可查看全部短语；采购岗位仅限本人创建的短语。", method="GET", path_pattern="/api/phrases", sort_order=240),
    _permission("phrase", "create", "创建快捷短语", description="管理员、主管和 GM 可维护全部短语；采购岗位可创建本人短语。", method="POST", path_pattern="/api/phrases", sort_order=250),
    _permission("phrase", "update", "修改快捷短语", description="管理员、主管和 GM 可修改全部短语；采购岗位仅限本人创建的短语。", method="PUT", path_pattern="/api/phrases/*", sort_order=260),
    _permission("phrase", "delete", "删除快捷短语", description="管理员、主管和 GM 可删除全部短语；采购岗位仅限本人创建的短语。", method="DELETE", path_pattern="/api/phrases/*", sort_order=270),
    _permission("knowledge", "read", "查看知识库", method="GET", path_pattern="/api/knowledge*", sort_order=280),
    _permission("knowledge", "create", "新增知识库规则", method="POST", path_pattern="/api/knowledge*", sort_order=290),
    _permission("knowledge", "update", "修改知识库规则", method="PUT", path_pattern="/api/knowledge*", sort_order=300),
    _permission("knowledge", "delete", "归档或删除知识库规则", method="DELETE", path_pattern="/api/knowledge*", sort_order=310),
    _permission("knowledge", "publish", "发布或回滚知识库", method="POST", path_pattern="/api/knowledge*", sort_order=320),
    _permission("logs", "read", "查看日志、审计和 AI 调用留痕", method="GET", path_pattern="/api/system/*", sort_order=330),
    _permission("settings", "read", "查看参数设置", method="GET", path_pattern="/api/settings", sort_order=340),
    _permission("settings", "update", "修改系统参数和名单", method="PUT", path_pattern="/api/settings*", sort_order=350),
    _permission("it_config", "read", "查看 IT 配置", method="GET", path_pattern="/api/it/*", sort_order=360),
    _permission("it_config", "update", "修改 IT、飞书和 AI 配置", method="PUT", path_pattern="/api/it/*", sort_order=370),
    _permission("ai", "read", "查看 AI 分析能力", method="GET", path_pattern="/api/ai/*", sort_order=380),
    _permission("ai", "execute", "执行 AI 分析和回复草稿", method="POST", path_pattern="/api/ai/*", sort_order=390),
    _permission("account", "read", "查看个人账户配置", method="GET", path_pattern="/api/account/*", sort_order=400),
    _permission("account", "update", "修改个人账户配置", method="PUT", path_pattern="/api/account/*", sort_order=410),
]


@dataclass(frozen=True)
class AccessState:
    user: dict[str, Any]
    permissions: frozenset[str]


_PERMISSION_CACHE: dict[str, tuple[float, frozenset[str]]] = {}


class PortalPermissionError(RuntimeError):
    pass


def manifest() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "app_code": config.PORTAL_APP_CODE,
        "app_name": "自动询价系统",
        "permissions": PERMISSIONS,
    }


def user_permissions(user: dict[str, Any]) -> frozenset[str]:
    return frozenset(
        str(item) for item in (user.get("_portal_permissions") or [])
        if str(item).strip()
    )


def has_all_data_scope(user: dict[str, Any]) -> bool:
    permissions = user_permissions(user)
    return "*" in permissions or _code("data_scope", "all") in permissions


def username(user: dict[str, Any]) -> str:
    return str(user.get("username") or "").strip()


def _same_owner(user: dict[str, Any], owner: Any) -> bool:
    target = str(owner or "").strip().casefold()
    me = username(user).casefold()
    return bool(target and me and target == me)


def can_access_owner(user: dict[str, Any], owner: Any) -> bool:
    return has_all_data_scope(user) or _same_owner(user, owner)


def require_owner(user: dict[str, Any], owner: Any, *, detail: str = "Not Found") -> None:
    if not can_access_owner(user, owner):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def visible_campaign_ids(user: dict[str, Any]) -> set[int] | None:
    if has_all_data_scope(user):
        return None
    me = username(user).casefold()
    return {
        int(cid)
        for cid, meta in store.get_campaign_creators().items()
        if str(meta.get("created_by") or "").strip().casefold() == me
    }


def require_campaign(user: dict[str, Any], campaign_id: int) -> None:
    owner = store.get_campaign_creators().get(int(campaign_id), {}).get("created_by")
    require_owner(user, owner)


def owned_library_keys(user: dict[str, Any], resource_type: str) -> set[str] | None:
    if has_all_data_scope(user):
        return None
    me = username(user).casefold()
    return {
        str(key)
        for key, item in store.get_library_creators(resource_type).items()
        if str(item.get("created_by") or "").strip().casefold() == me
    }


def require_library_owner(
    user: dict[str, Any],
    resource_type: str,
    resource_key: Any,
) -> None:
    item = store.get_library_creators(resource_type).get(
        str(resource_key or ""),
        {},
    )
    require_owner(user, item.get("created_by"))


def _portal_permissions_sync(token: str) -> frozenset[str]:
    key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.monotonic()
    cached = _PERMISSION_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]
    url = str(config.PORTAL_PERMISSIONS_URL or "").strip()
    if not url:
        raise PortalPermissionError("未配置门户权限点接口")
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=8.0,
        )
    except httpx.HTTPError as exc:
        raise PortalPermissionError(f"门户权限点接口不可用：{exc}") from exc
    if response.status_code == 401:
        raise PortalPermissionError("门户登录已过期")
    if response.status_code >= 400:
        raise PortalPermissionError(
            f"门户权限点接口返回 HTTP {response.status_code}"
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise PortalPermissionError("门户权限点接口返回非 JSON") from exc
    items = payload.get("items") if isinstance(payload, dict) else payload
    permissions = frozenset(
        str(
            item.get("code") if isinstance(item, dict) else item
        ).strip()
        for item in (items or [])
        if str(
            item.get("code") if isinstance(item, dict) else item
        ).strip()
    )
    _PERMISSION_CACHE[key] = (
        now + max(5, int(config.PORTAL_RBAC_CACHE_SEC)),
        permissions,
    )
    return permissions


async def portal_permissions(token: str) -> frozenset[str]:
    import asyncio

    return await asyncio.to_thread(_portal_permissions_sync, token)


async def access_state(user: dict[str, Any], token: str) -> AccessState:
    try:
        permissions = await portal_permissions(token)
    except PortalPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    app_prefix = f"{config.PORTAL_APP_CODE}:"
    if "*" not in permissions and not any(
        item.startswith(app_prefix) for item in permissions
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    user["_portal_permissions"] = sorted(permissions)
    return AccessState(user=user, permissions=permissions)


_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("GET", re.compile(r"^/api/account(?:/.*)?$"), _code("account", "read")),
    ("PUT", re.compile(r"^/api/account(?:/.*)?$"), _code("account", "update")),
    ("GET", re.compile(r"^/api/notifications(?:/.*)?$"), _code("account", "read")),
    ("POST", re.compile(r"^/api/notifications(?:/.*)?$"), _code("account", "update")),
    ("GET", re.compile(r"^/api/system/ai-calls$"), _code("ai", "read")),
    ("GET", re.compile(r"^/api/system(?:/.*)?$"), _code("logs", "read")),
    ("GET", re.compile(r"^/api/data/stats$"), _code("dashboard", "read")),
    ("GET", re.compile(r"^/api/data/export/compare"), _code("compare", "export")),
    ("GET", re.compile(r"^/api/data/export/customer"), _code("customer", "export")),
    ("GET", re.compile(r"^/api/data/export/quotes"), _code("compare", "export")),
    ("GET", re.compile(r"^/api/data/(?:compare|quotes|offers)$"), _code("compare", "read")),
    ("GET", re.compile(r"^/api/data/(?:customers|chat|messages)$"), _code("customer", "read")),
    ("GET", re.compile(r"^/api/data/(?:image-searches|image-contacts|phrase-sends|auto-replies)$"), _code("task", "read")),
    ("GET", re.compile(r"^/api/message-center(?:/.*)?$"), _code("customer", "read")),
    ("POST", re.compile(r"^/api/message-center(?:/.*)?$"), _code("task", "execute")),
    ("GET", re.compile(r"^/api/phrases"), _code("phrase", "read")),
    ("POST", re.compile(r"^/api/phrases"), _code("phrase", "create")),
    ("PUT", re.compile(r"^/api/phrases"), _code("phrase", "update")),
    ("DELETE", re.compile(r"^/api/phrases"), _code("phrase", "delete")),
    ("GET", re.compile(r"^/api/library/(?:images|file)"), _code("image", "read")),
    ("POST", re.compile(r"^/api/library/(?:images|file)"), _code("image", "create")),
    ("PUT", re.compile(r"^/api/library/(?:images|file)"), _code("image", "update")),
    ("DELETE", re.compile(r"^/api/library/(?:images|file)"), _code("image", "delete")),
    ("GET", re.compile(r"^/api/pricing-templates"), _code("pricing_plan", "read")),
    ("POST", re.compile(r"^/api/pricing-templates"), _code("pricing_plan", "create")),
    ("PUT", re.compile(r"^/api/pricing-templates"), _code("pricing_plan", "update")),
    ("DELETE", re.compile(r"^/api/pricing-templates"), _code("pricing_plan", "delete")),
    ("GET", re.compile(r"^/api/campaigns/[^/]+/price-report"), _code("task", "export")),
    ("GET", re.compile(r"^/api/campaigns"), _code("task", "read")),
    ("POST", re.compile(r"^/api/campaigns$"), _code("task", "create")),
    ("DELETE", re.compile(r"^/api/campaigns"), _code("task", "delete")),
    ("PUT", re.compile(r"^/api/campaigns"), _code("task", "update")),
    ("POST", re.compile(r"^/api/campaigns"), _code("task", "execute")),
    ("GET", re.compile(r"^/api/flows"), _code("flow", "read")),
    ("POST", re.compile(r"^/api/flows"), _code("monitor", "execute")),
    ("GET", re.compile(r"^/api/jobs"), _code("task", "read")),
    ("POST", re.compile(r"^/api/jobs"), _code("task", "execute")),
    ("GET", re.compile(r"^/api/browser/probe$"), _code("monitor", "read")),
    ("GET", re.compile(r"^/api/browser"), _code("monitor", "read")),
    ("POST", re.compile(r"^/api/browser"), _code("monitor", "execute")),
    ("POST", re.compile(r"^/api/send"), _code("task", "execute")),
    ("GET", re.compile(r"^/api/search"), _code("task", "read")),
    ("POST", re.compile(r"^/api/search"), _code("task", "execute")),
    ("GET", re.compile(r"^/api/outreach"), _code("task", "read")),
    ("POST", re.compile(r"^/api/outreach"), _code("task", "execute")),
    ("GET", re.compile(r"^/api/settings/lists"), _code("customer", "read")),
    ("POST", re.compile(r"^/api/settings/lists"), _code("customer", "manage")),
    ("DELETE", re.compile(r"^/api/settings/lists"), _code("customer", "manage")),
    ("POST", re.compile(r"^/api/customers/[^/]+/(?:drop|restore)$"), _code("customer", "manage")),
    ("GET", re.compile(r"^/api/settings"), _code("settings", "read")),
    ("PUT", re.compile(r"^/api/settings"), _code("settings", "update")),
    ("POST", re.compile(r"^/api/settings"), _code("settings", "update")),
    ("DELETE", re.compile(r"^/api/settings"), _code("settings", "update")),
    ("GET", re.compile(r"^/api/it"), _code("it_config", "read")),
    ("POST", re.compile(r"^/api/it"), _code("it_config", "update")),
    ("PUT", re.compile(r"^/api/it"), _code("it_config", "update")),
    ("DELETE", re.compile(r"^/api/it"), _code("it_config", "update")),
    ("GET", re.compile(r"^/api/knowledge"), _code("knowledge", "read")),
    ("POST", re.compile(r"^/api/knowledge"), _code("knowledge", "publish")),
    ("PUT", re.compile(r"^/api/knowledge"), _code("knowledge", "update")),
    ("DELETE", re.compile(r"^/api/knowledge"), _code("knowledge", "delete")),
    ("GET", re.compile(r"^/api/ai"), _code("ai", "read")),
    ("POST", re.compile(r"^/api/ai"), _code("ai", "execute")),
)


def permission_for_request(method: str, path: str) -> str:
    verb = str(method or "GET").upper()
    for expected_method, pattern, code in _RULES:
        if verb == expected_method and pattern.search(path):
            return code
    return _code("system", "read")


async def require_business_action(
    request: Request,
    user: dict[str, Any] = Depends(security.get_current_user),
) -> dict[str, Any]:
    token = security.extract_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或登录已过期")
    state = await access_state(user, token)
    code = permission_for_request(request.method, request.url.path)
    if code not in state.permissions and "*" not in state.permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="没有该操作权限")
    request.state.rbac = state
    request.state.portal_permissions = state.permissions
    audit_context.note_actor(user)
    return user


async def require_permission(
    request: Request,
    user: dict[str, Any] = Depends(security.get_current_user),
) -> dict[str, Any]:
    """给 /auth/me 使用：校验身份并返回门户有效权限，不套用 API 路径映射。"""
    token = security.extract_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或登录已过期")
    state = await access_state(user, token)
    request.state.rbac = state
    request.state.portal_permissions = state.permissions
    audit_context.note_actor(user)
    return user


def can_access_permission(user: dict[str, Any], permissions: Iterable[str], code: str) -> bool:
    values = set(permissions or [])
    return code in values or "*" in values
