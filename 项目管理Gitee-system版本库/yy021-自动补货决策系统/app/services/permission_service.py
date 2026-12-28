"""门户账号入库、内部权限方案与接口权限解析。"""

from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.portal_account import PermissionRoleTemplate, PortalAccount
from app.permissions import (
    ALL_PERMISSIONS,
    BUILTIN_LEVELS,
    DEFAULT_TEMPLATE_PERMISSIONS,
    LEVEL_LABELS,
    local_permissions_from_portal_codes,
    normalize_permissions,
    system_level_from_portal_roles,
)
from app.services.portal_assets import normalize_portal_avatar_url


_permission_cache: dict[tuple[int, int], tuple[float, dict[str, Any]]] = {}
_CACHE_SECONDS = 10
_LOCKED_LEVELS = set(DEFAULT_TEMPLATE_PERMISSIONS)
_SERVICE_SCOPE_PERMISSIONS = {
    "report:read": {
        "page.dashboard",
        "page.board",
        "page.products",
        "page.calculation",
        "page.daily_report",
        "page.plan_hall",
    },
}
_ADMIN_ONLY_PERMISSIONS = {"page.permissions", "func.permissions.manage"}
# 新权限点尚未完成门户目录导入前，按已确认的角色范围保证可见。
_ROLE_PERMISSION_FALLBACKS: dict[str, frozenset[str]] = {
    "page.advance_add_manage": frozenset({"admin", "viewer", "operator"}),
    # 审计为系统管理能力，默认仅管理员可见；门户目录导入后可按角色继续授权。
    "page.audit": frozenset({"admin"}),
    "func.audit.export": frozenset({"admin"}),
}


def _load_json_list(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def apply_role_permission_fallbacks(
    permissions: set[str] | frozenset[str],
    system_level: str,
) -> frozenset[str]:
    """应用已确认角色范围的新权限兼容授权。"""
    granted = set(permissions)
    for permission, levels in _ROLE_PERMISSION_FALLBACKS.items():
        if system_level in levels:
            granted.add(permission)
    return frozenset(granted)


def invalidate_permission_cache(*, portal_user_id: int | None = None) -> None:
    # 旧接口按 legacy user_id 操作，无法可靠推导租户键，统一清空缓存。
    _permission_cache.clear()


async def ensure_permission_templates(session: AsyncSession) -> list[PermissionRoleTemplate]:
    existing = {
        row.level: row
        for row in (await session.execute(select(PermissionRoleTemplate))).scalars().all()
    }
    changed = False
    for level in BUILTIN_LEVELS:
        default_permissions = sorted(DEFAULT_TEMPLATE_PERMISSIONS[level])
        row = existing.get(level)
        if row is None:
            row = PermissionRoleTemplate(
                level=level,
                permissions_json=json.dumps(default_permissions, ensure_ascii=False),
                updated_by="system",
            )
            session.add(row)
            existing[level] = row
            changed = True
        elif level in _LOCKED_LEVELS:
            current = set(_load_json_list(row.permissions_json))
            if current != set(default_permissions):
                row.permissions_json = json.dumps(default_permissions, ensure_ascii=False)
                row.updated_by = "system"
                changed = True
        elif row.updated_by == "system":
            # 仅刷新尚未被管理员定制的内置方案，保留人工配置和账号例外。
            current = set(_load_json_list(row.permissions_json))
            if current != set(default_permissions):
                row.permissions_json = json.dumps(default_permissions, ensure_ascii=False)
                changed = True
    if changed:
        await session.commit()
    return [existing[level] for level in BUILTIN_LEVELS]


async def _template_permissions(
    session: AsyncSession,
    level: str,
) -> frozenset[str]:
    await ensure_permission_templates(session)
    row = await session.get(PermissionRoleTemplate, level)
    if row is None:
        return frozenset()
    return normalize_permissions(_load_json_list(row.permissions_json))


def _effective_permissions(
    account: PortalAccount,
    templates: dict[str, frozenset[str]],
) -> frozenset[str]:
    if account.portal_is_admin or account.system_level == "admin":
        return ALL_PERMISSIONS
    if account.system_level == "denied":
        return frozenset()
    base = templates.get(account.system_level, frozenset())
    allowed = normalize_permissions(_load_json_list(account.permission_allow_json))
    denied = normalize_permissions(_load_json_list(account.permission_deny_json))
    return frozenset((set(base) | set(allowed)) - set(denied))


def account_to_dict(
    account: PortalAccount,
    permissions: set[str] | frozenset[str],
) -> dict[str, Any]:
    return {
        "id": account.id,
        "portal_user_id": account.portal_user_id,
        "portal_uid": account.portal_uid,
        "portal_tenant_id": account.portal_tenant_id,
        "username": account.username,
        "display_name": account.display_name,
        "avatar_url": normalize_portal_avatar_url(account.avatar_url),
        "portal_roles": _load_json_list(account.portal_roles_json),
        "portal_is_admin": account.portal_is_admin,
        "system_level": account.system_level,
        "system_level_label": LEVEL_LABELS.get(account.system_level, "自定义"),
        "base_permissions": sorted(
            ALL_PERMISSIONS
            if account.portal_is_admin or account.system_level == "admin"
            else frozenset()
            if account.system_level == "denied"
            else normalize_permissions(
                DEFAULT_TEMPLATE_PERMISSIONS.get(account.system_level, frozenset())
            )
        ),
        "allowed_permissions": sorted(
            normalize_permissions(_load_json_list(account.permission_allow_json))
        ),
        "denied_permissions": sorted(
            normalize_permissions(_load_json_list(account.permission_deny_json))
        ),
        "permissions": sorted(permissions),
        "permission_source": "local",
        "first_seen_at": account.first_seen_at.isoformat() if account.first_seen_at else None,
        "last_login_at": account.last_login_at.isoformat() if account.last_login_at else None,
        "last_seen_at": account.last_seen_at.isoformat() if account.last_seen_at else None,
    }


def default_system_level(roles: list[str]) -> str:
    return system_level_from_portal_roles(roles)


def _normalize_stored_identity(account: PortalAccount) -> bool:
    roles = _load_json_list(account.portal_roles_json)
    mapped = system_level_from_portal_roles(roles)
    if mapped == "denied":
        return False
    changed = False
    if account.system_level != mapped:
        account.system_level = mapped
        changed = True
    portal_admin = bool({"admin", "department_manager"} & set(roles))
    if account.portal_is_admin != portal_admin:
        account.portal_is_admin = portal_admin
        changed = True
    normalized_avatar = normalize_portal_avatar_url(account.avatar_url)
    if account.avatar_url != normalized_avatar:
        account.avatar_url = normalized_avatar
        changed = True
    return changed


def _portal_user_is_active(user: dict[str, Any]) -> bool:
    status = str(user.get("status") or "").strip().lower()
    if status:
        return status in {"active", "enabled"}
    return bool(user.get("enabled", True))


def _portal_role_codes(user: dict[str, Any]) -> list[str]:
    """读取 IAM 用户列表中的 role_code，忽略只有角色名称的快照。"""
    raw_roles = user.get("roles") or []
    if not isinstance(raw_roles, list):
        return []
    roles = [
        role.get("role_code")
        if isinstance(role, dict)
        else role
        for role in raw_roles
    ]
    return list(dict.fromkeys(
        role
        for role in roles
        if isinstance(role, str) and role
    ))


async def sync_logged_accounts_from_portal(
    session: AsyncSession,
    access_token: str,
) -> dict[str, Any]:
    """从门户用户管理刷新本系统已登录账号的角色快照。"""
    base_url = settings.PORTAL_API_BASE_URL.rstrip("/")
    headers = {"Authorization": f"Bearer {access_token}"}
    portal_users: dict[str, dict[str, Any]] = {}
    try:
        async with httpx.AsyncClient(timeout=settings.SSO_HTTP_TIMEOUT_SECONDS) as client:
            for page in range(1, 101):
                response = await client.get(
                    f"{base_url}/api/v1/iam/users",
                    params={"page": page, "page_size": 200},
                    headers=headers,
                )
                if response.status_code in (401, 403):
                    return {
                        "matched": 0,
                        "changed": 0,
                        "skipped": True,
                        "message": "当前门户账号没有用户管理读取权限",
                    }
                if response.status_code != 200:
                    raise RuntimeError(
                        f"门户 IAM 用户管理返回 HTTP {response.status_code}"
                    )
                payload = response.json()
                users = payload.get("items") if isinstance(payload, dict) else None
                if not isinstance(users, list):
                    raise RuntimeError("门户 IAM 用户管理返回格式无效")
                for user in users:
                    if not isinstance(user, dict):
                        continue
                    username = str(user.get("username") or "").strip()
                    if username:
                        portal_users[username] = user
                total_pages = payload.get("total_pages") if isinstance(payload, dict) else None
                if (
                    not users
                    or (isinstance(total_pages, int) and page >= total_pages)
                    or len(users) < 200
                ):
                    break
    except httpx.HTTPError as exc:
        raise RuntimeError("无法连接门户 IAM 用户管理") from exc

    accounts = (
        await session.execute(select(PortalAccount))
    ).scalars().all()
    matched = 0
    changed = 0
    for account in accounts:
        user = portal_users.get(account.username)
        if user is None:
            continue
        matched += 1
        roles = _portal_role_codes(user) if _portal_user_is_active(user) else []
        mapped = system_level_from_portal_roles(roles)
        portal_admin = bool({"admin", "department_manager"} & set(roles))
        new_roles = json.dumps(roles, ensure_ascii=False)
        portal_user_id = user.get("legacy_user_id", user.get("id"))
        new_display_name = user.get("display_name")
        new_avatar_url = normalize_portal_avatar_url(user.get("avatar_url"))
        if (
            account.portal_roles_json != new_roles
            or account.system_level != mapped
            or account.portal_is_admin != portal_admin
            or account.display_name != new_display_name
            or (
                new_avatar_url is not None
                and account.avatar_url != new_avatar_url
            )
        ):
            if portal_user_id is not None:
                account.portal_user_id = int(portal_user_id)
            account.portal_roles_json = new_roles
            account.system_level = mapped
            account.portal_is_admin = portal_admin
            account.display_name = new_display_name
            if new_avatar_url is not None:
                account.avatar_url = new_avatar_url
            changed += 1
    if changed:
        await session.commit()
        invalidate_permission_cache()
    return {
        "matched": matched,
        "changed": changed,
        "skipped": False,
        "message": f"已从门户刷新 {matched} 个账号，更新 {changed} 个",
    }


async def resolve_portal_account(
    session: AsyncSession,
    portal_user: dict[str, Any],
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    if portal_user.get("token_type") == "service":
        scopes = portal_user.get("scopes")
        scope_set = {
            scope for scope in scopes
            if isinstance(scope, str)
        } if isinstance(scopes, list) else set()
        permissions = set().union(*(
            _SERVICE_SCOPE_PERMISSIONS.get(scope, set())
            for scope in scope_set
        ))
        return {
            "id": 0,
            "portal_user_id": 0,
            "portal_uid": 0,
            "portal_tenant_id": 0,
            "username": str(portal_user.get("sub") or "service"),
            "display_name": "内部任务",
            "avatar_url": None,
            "portal_roles": [],
            "portal_is_admin": False,
            "system_level": "data_ops",
            "system_level_label": "内部服务",
            "base_permissions": sorted(permissions),
            "allowed_permissions": [],
            "denied_permissions": [],
            "permissions": sorted(permissions),
            "first_seen_at": None,
            "last_login_at": None,
            "last_seen_at": None,
        }

    portal_user_id = int(portal_user["user_id"])
    portal_uid = int(portal_user.get("portal_uid") or portal_user_id)
    portal_tenant_id = int(portal_user.get("tenant_id") or 1)
    cache_key = (portal_tenant_id, portal_uid)
    username = str(portal_user["sub"])
    now_monotonic = time.monotonic()
    if not force_refresh:
        cached = _permission_cache.get(cache_key)
        if cached and cached[0] > now_monotonic:
            return cached[1]

    account = (
        await session.execute(
            select(PortalAccount).where(
                PortalAccount.portal_tenant_id == portal_tenant_id,
                PortalAccount.portal_uid == portal_uid,
            )
        )
    ).scalar_one_or_none()
    if account is None:
        # v3 UID 与旧 user_id 不同，首次升级时按稳定用户名衔接历史权限。
        account = (
            await session.execute(
                select(PortalAccount).where(PortalAccount.username == username)
            )
        ).scalar_one_or_none()
    roles = list(portal_user.get("roles", []))
    is_portal_admin = bool({"admin", "department_manager"} & set(roles))
    mapped_level = default_system_level(roles)
    now = datetime.now()
    if account is None:
        account = PortalAccount(
            portal_user_id=portal_user_id,
            portal_uid=portal_uid,
            portal_tenant_id=portal_tenant_id,
            username=username,
            display_name=portal_user.get("display_name"),
            avatar_url=normalize_portal_avatar_url(portal_user.get("avatar_url")),
            portal_roles_json=json.dumps(roles, ensure_ascii=False),
            system_level=mapped_level,
            portal_is_admin=is_portal_admin,
            first_seen_at=now,
            last_login_at=now,
            last_seen_at=now,
        )
        session.add(account)
        await session.flush()
    else:
        account.portal_user_id = portal_user_id
        account.portal_uid = portal_uid
        account.portal_tenant_id = portal_tenant_id
        account.username = username
        account.display_name = portal_user.get("display_name")
        account.avatar_url = normalize_portal_avatar_url(portal_user.get("avatar_url"))
        account.portal_roles_json = json.dumps(roles, ensure_ascii=False)
        account.portal_is_admin = is_portal_admin
        account.system_level = mapped_level
        if mapped_level in {"admin", "denied"}:
            account.permission_allow_json = "[]"
            account.permission_deny_json = "[]"
        if force_refresh or (now - (account.last_seen_at or now)).total_seconds() >= 300:
            account.last_seen_at = now

    templates = {
        level: await _template_permissions(session, level)
        for level in BUILTIN_LEVELS
    }
    permissions = _effective_permissions(account, templates)
    permission_source = "local"
    portal_permission_codes: list[str] = []
    if settings.PORTAL_IAM_PERMISSIONS_ENABLED:
        portal_permission_codes = list(portal_user.get("portal_permissions") or [])
        permissions = (
            ALL_PERMISSIONS
            if portal_user.get("portal_is_platform_admin") or "*" in portal_permission_codes
            else local_permissions_from_portal_codes(portal_permission_codes)
        )
        permissions = apply_role_permission_fallbacks(permissions, mapped_level)
        permission_source = "portal_iam"
    await session.commit()
    result = account_to_dict(account, permissions)
    result["permission_source"] = permission_source
    result["portal_permission_codes"] = portal_permission_codes
    _permission_cache[cache_key] = (now_monotonic + _CACHE_SECONDS, result)
    return result


async def list_permission_templates(session: AsyncSession) -> list[dict[str, Any]]:
    rows = await ensure_permission_templates(session)
    return [
        {
            "level": row.level,
            "label": LEVEL_LABELS[row.level],
            "permissions": sorted(_load_json_list(row.permissions_json))
            if row.level != "admin"
            else sorted(ALL_PERMISSIONS),
            "locked": row.level in _LOCKED_LEVELS,
            "updated_by": row.updated_by,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in rows
    ]


async def update_permission_template(
    session: AsyncSession,
    level: str,
    permissions: list[str],
    operator: str,
) -> dict[str, Any]:
    raise ValueError("基础身份由门户角色锁定，不能在本系统修改")


async def list_accounts(
    session: AsyncSession,
    *,
    scope: str = "accounts",
) -> list[dict[str, Any]]:
    templates = {
        level: await _template_permissions(session, level)
        for level in BUILTIN_LEVELS
    }
    account_query = select(PortalAccount).where(
        PortalAccount.portal_user_id != 0,
        PortalAccount.username.not_in(("report-bot", "xiaohui-bot")),
    )
    if scope == "guests":
        account_query = account_query.where(PortalAccount.system_level == "guest")
    elif scope == "denied":
        account_query = account_query.where(PortalAccount.system_level == "denied")
    else:
        account_query = account_query.where(
            PortalAccount.system_level.not_in(("guest", "denied"))
        )
    accounts = (
        await session.execute(account_query.order_by(PortalAccount.last_seen_at.desc()))
    ).scalars().all()
    changed = False
    for account in accounts:
        changed = _normalize_stored_identity(account) or changed
    if changed:
        await session.commit()
    portal_iam = bool(settings.PORTAL_IAM_PERMISSIONS_ENABLED)
    results = []
    for account in accounts:
        item = account_to_dict(
            account,
            frozenset() if portal_iam else _effective_permissions(account, templates),
        )
        item["permission_source"] = "portal_iam" if portal_iam else "local"
        if portal_iam:
            item["base_permissions"] = []
            item["allowed_permissions"] = []
            item["denied_permissions"] = []
        results.append(item)
    return results


async def update_account_permissions(
    session: AsyncSession,
    portal_user_id: int,
    *,
    permissions: list[str],
    actor_account: dict[str, Any],
    operator: str,
) -> dict[str, Any]:
    if settings.PORTAL_IAM_PERMISSIONS_ENABLED:
        raise ValueError("完整门户 IAM 模式下，权限点由门户角色统一管理")
    account = (
        await session.execute(
            select(PortalAccount).where(PortalAccount.portal_user_id == portal_user_id)
        )
    ).scalar_one_or_none()
    if account is None:
        raise LookupError("账号不存在")
    _normalize_stored_identity(account)
    if actor_account.get("system_level") != "admin":
        raise PermissionError("只有管理员身份可以管理账号权限")
    actor_roles = set(actor_account.get("portal_roles", []))
    target_roles = set(_load_json_list(account.portal_roles_json))
    actor_is_portal_admin = "admin" in actor_roles
    target_is_privileged = bool({"admin", "department_manager"} & target_roles)
    if not actor_is_portal_admin and target_is_privileged:
        raise PermissionError("部门管理员只能管理普通业务账号")
    if account.portal_is_admin or account.system_level == "denied":
        raise ValueError("管理员和无访问许可账号不能设置账号级覆盖")

    base = set(await _template_permissions(session, account.system_level))
    selected = set(normalize_permissions(permissions))
    selected -= _ADMIN_ONLY_PERMISSIONS
    allow = selected - base
    deny = base - selected
    account.permission_allow_json = json.dumps(sorted(allow), ensure_ascii=False)
    account.permission_deny_json = json.dumps(sorted(deny), ensure_ascii=False)

    await session.commit()
    invalidate_permission_cache(portal_user_id=portal_user_id)
    templates = {
        builtin: await _template_permissions(session, builtin)
        for builtin in BUILTIN_LEVELS
    }
    return account_to_dict(account, _effective_permissions(account, templates))


def permission_granted(permissions: set[str] | frozenset[str], required: set[str] | None) -> bool:
    return not required or bool(permissions & required)


def is_sensitive_api_request(path: str, method: str) -> bool:
    if method.upper() not in {"POST", "PUT", "PATCH", "DELETE"}:
        return False
    return path.startswith((
        "/api/v1/permissions",
        "/api/v1/config",
        "/api/v1/sync-logs",
        "/api/v1/calculation/trigger",
        "/api/v1/calculation/task-hall",
        "/api/v1/calculation/full-analysis-report",
        "/api/v1/calculation/daily-report/push",
        "/api/v1/calculation/timeline/reset",
        "/api/v1/calculation/advance-add",
        "/api/v1/products",
        "/api/v1/product-cost",
        "/api/v1/operators",
        "/api/v1/festival-calendar",
        "/api/v1/category-leadtimes",
        "/api/v1/data-source",
        "/api/v1/export-center",
        "/api/v1/purchase-orders",
        "/api/v1/logistics-arrival",
        "/api/v1/plans",
    ))


def required_api_permissions(path: str, method: str) -> set[str] | None:
    """API 所需权限（集合内任一满足）。页面权限也在此对主要读取接口兜底。"""
    method = method.upper()

    if path == "/api/v1/app-info":
        return None
    if path == "/api/v1/audit/page-view":
        return None
    if path.startswith("/api/v1/audit"):
        if path.startswith("/api/v1/audit/export"):
            return {"func.audit.export"}
        return {"page.audit"}
    if path.startswith("/api/v1/permissions"):
        return {"func.permissions.manage"}

    if path.startswith("/api/v1/config"):
        if method == "GET":
            return {
                "page.dashboard", "page.products", "page.parameters",
                "page.settings", "page.inventory",
            }
        if (
            path == "/api/v1/config/fx_realtime_enabled"
            or path.startswith("/api/v1/config/startup_animation_")
        ):
            return {"func.settings.toggle"}
        return {"func.parameters.edit"}

    if path.startswith("/api/v1/products"):
        if path.startswith("/api/v1/products/stats/lifecycle"):
            return {"page.dashboard", "page.products", "page.calculation", "page.lifecycle"}
        if path.startswith("/api/v1/products/asin-list"):
            return {"page.asin_list", "page.products"}
        if path.startswith("/api/v1/products/export-"):
            return {"func.export.download", "func.export.create"}
        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            if "/cost" in path:
                return {"func.product_cost.edit"}
            if any(part in path for part in (
                "/upload-asins", "/compare-asins", "/exclude-asins",
                "/keep-asins", "/asin-lists/action",
            )):
                return {"func.asin_list.edit"}
            return {"func.product.edit"}
        if "/cost/list" in path or path.endswith("/cost"):
            return {"page.product_costs", "page.products"}
        return {"page.products", "page.calculation", "page.product_costs"}

    if path.startswith("/api/v1/sales"):
        return {"page.products", "page.calculation"}

    if path.startswith("/api/v1/calculation"):
        if path.startswith((
            "/api/v1/calculation/advance-add/management",
            "/api/v1/calculation/advance-add/exclusions",
        )):
            return {"page.advance_add_manage"}
        if path.startswith("/api/v1/calculation/advance-add"):
            return {"page.advance_add"}
        if path.startswith("/api/v1/calculation/inventory-health"):
            return {"page.inventory"}
        if path.startswith("/api/v1/calculation/results/export"):
            return {"func.export.create", "func.export.download"}
        if path.startswith("/api/v1/calculation/results/overview"):
            return {"page.calculation", "page.board"}
        if path.startswith("/api/v1/calculation/results/feedback"):
            return {"func.result.feedback"}
        if path.startswith("/api/v1/calculation/results/adopt"):
            return {"func.result.adopt"}
        if path.startswith("/api/v1/calculation/results/") and path.endswith(
            "/advance-add/refresh"
        ):
            return {"func.calc.single", "func.ai.evaluate"}
        if path.startswith("/api/v1/calculation/task-hall"):
            return {"func.calc.task_hall"} if method != "GET" else {"page.task_hall"}
        if path.startswith("/api/v1/calculation/daily-report/push"):
            return {"func.daily_report.push"}
        if path.startswith("/api/v1/calculation/full-analysis-report"):
            return {"func.calc.batch", "func.daily_report.push"}
        if path.startswith("/api/v1/calculation/refresh-foundation"):
            return {"func.calc.batch", "func.sync.run"}
        if path.startswith("/api/v1/calculation/timeline/reset"):
            return {"func.calc.timeline_reset"}
        if path.startswith("/api/v1/calculation/trigger/") and path.endswith("/notify"):
            return {"func.result.notify"}
        if any(path.startswith(prefix) for prefix in (
            "/api/v1/calculation/trigger/batch",
            "/api/v1/calculation/trigger/due",
            "/api/v1/calculation/trigger/level",
        )):
            return {"func.calc.batch"}
        if path.startswith("/api/v1/calculation/trigger/"):
            return {"func.calc.single"}
        if path.startswith("/api/v1/calculation/results"):
            return {"page.calculation", "page.products", "page.board"}
        if path.startswith("/api/v1/calculation/jobs"):
            return {"page.calculation", "page.task_hall"}
        return {
            "page.dashboard", "page.board", "page.calculation",
            "page.daily_report", "page.task_hall",
        }

    if path.startswith("/api/v1/plans"):
        if method == "GET":
            return {"page.plan_hall", "page.task_hall"}
        if path == "/api/v1/plans/asin-candidates":
            return {"page.plan_hall"}
        if path.endswith("/adopt"):
            return {"func.result.adopt"}
        if path.endswith("/tasks"):
            return {"func.calc.task_hall"}
        return {"func.plan.manage"}

    if path.startswith("/api/v1/analysis"):
        return {"page.analysis"}

    if path.startswith("/api/v1/festival-calendar"):
        if method == "GET":
            return {"page.festival_calendar", "page.lifecycle", "page.time_axis"}
        return {"func.festival.edit"}

    if path.startswith("/api/v1/category-leadtimes"):
        return {"page.category_leadtimes"} if method == "GET" else {"func.category_leadtime.edit"}

    if path.startswith("/api/v1/data-source"):
        return {"page.data_source"} if method == "GET" else {"func.data_source.edit"}

    if path.startswith("/api/v1/sync-logs"):
        return {"page.sync_logs", "page.sync_data"} if method == "GET" else {"func.sync.run"}

    if path.startswith("/api/v1/sync-overview"):
        return {"page.sync_data", "page.dashboard"}

    if path.startswith("/api/v1/operators"):
        if method == "GET":
            return {
                "page.products", "page.product_costs", "page.calculation",
                "page.inventory", "page.task_hall", "page.operators",
            }
        return {"func.operator.manage"}

    if path.startswith("/api/v1/ai"):
        if method == "GET":
            return {"page.calculation", "page.products", "page.daily_report"}
        return {"func.ai.evaluate"}

    if path == "/api/v1/ops/inventory-status":
        return {
            "page.dashboard", "page.board", "page.products", "page.calculation",
            "page.inventory", "page.advance_add", "page.daily_report", "page.task_hall",
        }
    if path.startswith("/api/v1/ops"):
        return {"page.sync_logs", "page.dashboard", "page.sync_data"}

    if path.startswith("/api/v1/purchase-orders"):
        return {"page.products"} if method == "GET" else {"func.purchase.sync"}

    if path.startswith("/api/v1/logistics-arrival"):
        return {"page.products", "page.inventory"}

    if path.startswith("/api/v1/export-center"):
        if path.endswith("/download"):
            return {"func.export.download"}
        if method == "DELETE":
            return {"func.export.delete"}
        if method == "POST":
            return {"func.export.create"}
        return {"page.export_center", "page.products", "page.product_costs", "page.calculation"}

    if path.startswith("/api/v1/semantic-classifications"):
        return {"page.semantic_classifications", "page.products"}

    if path.startswith("/api/v1/category-semantics"):
        return {"page.category_semantics", "page.products"}

    return None
