"""IAM authentication, sessions, permissions, and audit services."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from passlib.context import CryptContext
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.crypto import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_token,
)
from app.iam.models import (
    IAMAuditLog,
    IAMLoginLog,
    IAMPermission,
    IAMRefreshToken,
    IAMRole,
    IAMRolePermission,
    IAMTenant,
    IAMUser,
    IAMUserRole,
    IAMUserSession,
    IAMUserTenant,
)
from app.iam.settings import get_settings
from app.validation import normalize_username, password_error, username_error

logger = logging.getLogger("portal-api.iam")
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

BASELINE_ROLE_CODE_BY_MEMBERSHIP = {
    "employee": "employee",
    "guest": "guest",
    "supplier": "supplier",
}
BASELINE_ROLE_CODES = frozenset(BASELINE_ROLE_CODE_BY_MEMBERSHIP.values())


def baseline_role_code(membership_type: str | None) -> str | None:
    return BASELINE_ROLE_CODE_BY_MEMBERSHIP.get(str(membership_type or ""))


class IAMError(Exception):
    def __init__(self, reason: str, status_code: int = 401, detail: str | None = None):
        super().__init__(reason)
        self.reason = reason
        self.status_code = status_code
        self.detail = detail or reason


@dataclass
class RequestMeta:
    ip: str = ""
    user_agent: str | None = None
    device_type: str = "web"
    device_fp: str | None = None
    request_id: str | None = None
    trace_id: str | None = None


@dataclass
class Principal:
    user_id: int
    legacy_user_id: int | None
    username: str
    display_name: str | None
    email: str | None
    avatar_url: str | None
    tenant_id: int
    tenant_code: str
    session_id: str
    perm_version: int
    role_codes: tuple[str, ...] = ()
    role_ids: tuple[int, ...] = ()
    permissions: frozenset[str] = frozenset()
    denied_permissions: frozenset[str] = frozenset()
    must_change_password: bool = False
    primary_org_id: int | None = None
    membership_type: str | None = None
    is_platform_admin: bool = False
    session_row_id: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def has_permission(self, code: str) -> bool:
        if any(permission_matches(item, code) for item in self.denied_permissions):
            return False
        return any(permission_matches(item, code) for item in self.permissions)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return bool(hashed) and pwd_context.verify(password, hashed)
    except Exception:
        return False


def validate_new_password(password: str) -> None:
    if error := password_error(password):
        raise IAMError("password_policy", 400, error)


def validate_username(value: str) -> str:
    username = normalize_username(value)
    if error := username_error(username):
        raise IAMError("username_policy", 400, error)
    return username


async def ensure_email_available(
    db: AsyncSession, email: str | None, exclude_user_id: int | None = None
) -> None:
    if not email:
        return
    stmt = select(IAMUser.id).where(
        func.lower(IAMUser.email) == email.strip().lower(),
        IAMUser.deleted_at.is_(None),
    )
    if exclude_user_id is not None:
        stmt = stmt.where(IAMUser.id != exclude_user_id)
    if (await db.execute(stmt)).scalar_one_or_none():
        raise IAMError("email_conflict", 409, "邮箱已被其他账号使用")


def permission_matches(owned: str, requested: str) -> bool:
    if owned == "*" or owned == requested:
        return True
    own = owned.split(":")
    req = requested.split(":")
    if len(own) != len(req):
        return False
    if any(left != "*" and left != right for left, right in zip(own, req)):
        return False
    return True


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def get_memberships(db: AsyncSession, user_id: int) -> list[IAMUserTenant]:
    rows = await db.execute(
        select(IAMUserTenant)
        .where(
            IAMUserTenant.user_id == user_id,
            IAMUserTenant.status == "active",
            IAMUserTenant.deleted_at.is_(None),
        )
        .order_by(IAMUserTenant.is_default.desc(), IAMUserTenant.id.asc())
    )
    return list(rows.scalars().all())


async def get_membership(
    db: AsyncSession, user_id: int, tenant_id: int
) -> IAMUserTenant | None:
    return (
        await db.execute(
            select(IAMUserTenant).where(
                IAMUserTenant.user_id == user_id,
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()


async def get_role_codes(
    db: AsyncSession, user_id: int, tenant_id: int
) -> tuple[tuple[str, ...], tuple[int, ...]]:
    rows = await db.execute(
        select(IAMRole.role_code, IAMRole.legacy_role_id)
        .join(IAMUserRole, IAMUserRole.role_id == IAMRole.id)
        .where(
            IAMUserRole.user_id == user_id,
            IAMUserRole.tenant_id == tenant_id,
            IAMUserRole.status == "active",
            IAMUserRole.deleted_at.is_(None),
            IAMUserRole.effective_from <= func.now(),
            or_(
                IAMUserRole.effective_to.is_(None),
                IAMUserRole.effective_to > func.now(),
            ),
            IAMRole.status == "enabled",
            IAMRole.deleted_at.is_(None),
        )
        .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
    )
    rows = rows.all()
    return (
        tuple(str(row[0]) for row in rows),
        tuple(int(row[1]) for row in rows if row[1] is not None),
    )


async def get_permissions(
    db: AsyncSession, user_id: int, tenant_id: int
) -> tuple[frozenset[str], frozenset[str], frozenset[int]]:
    from app.iam.models import IAMRoleInherit

    direct_role_ids = set(
        (
            await db.execute(
                select(IAMUserRole.role_id)
                .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
                .where(
                    IAMUserRole.user_id == user_id,
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                    IAMUserRole.effective_from <= func.now(),
                    or_(
                        IAMUserRole.effective_to.is_(None),
                        IAMUserRole.effective_to > func.now(),
                    ),
                    IAMRole.status == "enabled",
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    if not direct_role_ids:
        return frozenset(), frozenset(), frozenset()

    edges = list(
        (
            await db.execute(
                select(
                    IAMRoleInherit.role_id,
                    IAMRoleInherit.inherits_role_id,
                ).where(
                    IAMRoleInherit.tenant_id == tenant_id,
                    IAMRoleInherit.include_permissions.is_(True),
                    IAMRoleInherit.deleted_at.is_(None),
                )
            )
        ).all()
    )
    effective_role_ids = set(direct_role_ids)
    changed = True
    while changed:
        before = len(effective_role_ids)
        for role_id, parent_id in edges:
            if int(role_id) in effective_role_ids:
                effective_role_ids.add(int(parent_id))
        changed = len(effective_role_ids) != before

    rows = await db.execute(
        select(IAMPermission.code, IAMRolePermission.effect)
        .join(IAMRolePermission, IAMRolePermission.permission_id == IAMPermission.id)
        .where(
            IAMRolePermission.role_id.in_(effective_role_ids),
            IAMRolePermission.tenant_id == tenant_id,
            IAMRolePermission.deleted_at.is_(None),
            IAMPermission.status == "enabled",
            IAMPermission.deleted_at.is_(None),
        )
    )
    allowed: set[str] = set()
    denied: set[str] = set()
    for code, effect in rows.all():
        if effect == "deny":
            denied.add(str(code))
        else:
            allowed.add(str(code))
    return (
        frozenset(allowed - denied),
        frozenset(denied),
        frozenset(int(value) for value in effective_role_ids),
    )


async def get_tenant_code(db: AsyncSession, tenant_id: int) -> str:
    from app.iam.models import IAMTenant

    value = (
        await db.execute(
            select(IAMTenant.code).where(
                IAMTenant.id == tenant_id,
                IAMTenant.status == "active",
                IAMTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if value is None:
        raise IAMError("tenant_unavailable", 403, "租户不存在或已停用")
    return str(value)


async def build_principal(
    db: AsyncSession,
    user: IAMUser,
    membership: IAMUserTenant,
    session_id: str,
) -> Principal:
    tenant_code, role_codes, role_ids, permissions, denied = await _authorization_snapshot(
        db,
        int(user.id),
        int(membership.tenant_id),
        int(membership.perm_version),
    )
    return Principal(
        user_id=int(user.id),
        legacy_user_id=int(user.legacy_user_id) if user.legacy_user_id else None,
        username=str(user.username),
        display_name=user.display_name,
        email=user.email,
        avatar_url=user.avatar_url,
        tenant_id=int(membership.tenant_id),
        tenant_code=tenant_code,
        session_id=session_id,
        perm_version=int(membership.perm_version),
        role_codes=role_codes,
        role_ids=role_ids,
        permissions=permissions,
        denied_permissions=denied,
        must_change_password=bool(user.must_change_password),
        primary_org_id=int(membership.primary_org_id) if membership.primary_org_id else None,
        membership_type=str(membership.membership_type) if membership.membership_type else None,
        is_platform_admin=bool(user.is_platform_admin),
        session_row_id=None,
    )


async def _authorization_snapshot(
    db: AsyncSession,
    user_id: int,
    tenant_id: int,
    perm_version: int,
) -> tuple[
    str,
    tuple[str, ...],
    tuple[int, ...],
    frozenset[str],
    frozenset[str],
]:
    key = f"iam:principal:v2:{tenant_id}:{user_id}:{perm_version}"
    redis = await _redis()
    if redis is not None:
        try:
            async with redis:
                raw = await redis.get(key)
            if raw:
                data = json.loads(raw)
                return (
                    str(data["tenant_code"]),
                    tuple(data.get("roles") or ()),
                    tuple(int(value) for value in (data.get("role_ids") or ())),
                    frozenset(data.get("permissions") or ()),
                    frozenset(data.get("denied") or ()),
                )
        except Exception:
            pass

    tenant_code = await get_tenant_code(db, tenant_id)
    role_codes, _ = await get_role_codes(db, user_id, tenant_id)
    permissions, denied, role_ids = await get_permissions(db, user_id, tenant_id)
    settings = get_settings()
    if redis is not None and settings.principal_cache_ttl_seconds > 0:
        try:
            async with redis:
                await redis.set(
                    key,
                    json.dumps(
                        {
                            "tenant_code": tenant_code,
                            "roles": list(role_codes),
                            "role_ids": sorted(role_ids),
                            "permissions": sorted(permissions),
                            "denied": sorted(denied),
                        },
                        separators=(",", ":"),
                    ),
                    ex=settings.principal_cache_ttl_seconds,
                )
        except Exception:
            pass
    return tenant_code, role_codes, tuple(sorted(role_ids)), permissions, denied


async def resolve_principal_from_access(db: AsyncSession, token: str) -> Principal:
    try:
        payload = decode_access_token(token)
    except TokenError as exc:
        raise IAMError("invalid_token", 401, "登录已失效，请重新登录") from exc
    sid = str(payload.get("sid") or "")
    if not sid:
        # Legacy HS256 token: map the old numeric ID and recompute current
        # permissions.  Never trust the roles claim from an old token.
        legacy_id = payload.get("user_id")
        if not legacy_id:
            raise IAMError("invalid_token", 401, "登录已失效，请重新登录")
        user = (
            await db.execute(
                select(IAMUser).where(
                    IAMUser.legacy_user_id == int(legacy_id),
                    IAMUser.status == "active",
                    IAMUser.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if user is None:
            raise IAMError("legacy_user_unmapped", 401, "账号映射失败，请重新登录")
        memberships = await get_memberships(db, int(user.id))
        if not memberships:
            raise IAMError("no_tenant", 403, "账号没有有效租户")
        principal = await build_principal(db, user, memberships[0], "")
        principal.extra["legacy_token"] = True
        return principal

    row = (
        await db.execute(
            select(IAMUserSession, IAMUserTenant, IAMUser)
            .join(
                IAMUserTenant,
                and_(
                    IAMUserTenant.user_id == IAMUserSession.user_id,
                    IAMUserTenant.tenant_id == IAMUserSession.active_tenant_id,
                    IAMUserTenant.status == "active",
                    IAMUserTenant.deleted_at.is_(None),
                ),
            )
            .join(IAMUser, IAMUser.id == IAMUserSession.user_id)
            .where(
                IAMUserSession.session_id == sid,
                IAMUserSession.status == "active",
                IAMUserSession.deleted_at.is_(None),
                IAMUserSession.expires_at > func.now(),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None:
        raise IAMError("session_revoked", 401, "会话已失效，请重新登录")
    session, membership, user = row
    if int(payload.get("tid") or 0) != int(session.active_tenant_id or 0):
        raise IAMError("tenant_mismatch", 401, "租户会话已切换，请重新登录")
    if int(payload.get("uid") or 0) != int(session.user_id):
        raise IAMError("user_mismatch", 401, "令牌用户不匹配")
    if int(payload.get("pv") or 0) != int(membership.perm_version):
        raise IAMError("permission_changed", 401, "权限已变更，请重新登录")
    principal = await build_principal(db, user, membership, sid)
    principal.session_row_id = int(session.id)
    return principal


async def _new_session(
    db: AsyncSession,
    user: IAMUser,
    membership: IAMUserTenant,
    meta: RequestMeta,
    login_type: str,
    ttl_seconds: int,
    session_status: str = "active",
    ticket_hash: str | None = None,
) -> IAMUserSession:
    now = _now()
    session = IAMUserSession(
        tenant_id=0,
        user_id=user.id,
        session_id=secrets.token_urlsafe(32),
        active_tenant_id=membership.tenant_id if session_status == "active" else None,
        status=session_status,
        tenant_ticket_hash=ticket_hash,
        login_type=login_type,
        device_type=meta.device_type,
        device_fp=meta.device_fp,
        ip=meta.ip[:64],
        user_agent=(meta.user_agent or "")[:500] or None,
        login_at=now,
        last_active_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    db.add(session)
    await db.flush()
    return session


async def _new_refresh(
    db: AsyncSession,
    user_id: int,
    session_row_id: int,
    family_id: str | None = None,
    prev_token_id: int | None = None,
    seq: int = 0,
    meta: RequestMeta | None = None,
) -> tuple[str, IAMRefreshToken]:
    token = secrets.token_urlsafe(48)
    now = _now()
    settings = get_settings()
    row = IAMRefreshToken(
        tenant_id=0,
        user_id=user_id,
        session_id=session_row_id,
        token_hash=hash_token(token),
        token_family_id=family_id or secrets.token_urlsafe(24),
        prev_token_id=prev_token_id,
        rotate_seq=seq,
        ip=(meta.ip[:64] if meta and meta.ip else None),
        user_agent=((meta.user_agent or "")[:500] if meta and meta.user_agent else None),
        issued_at=now,
        expires_at=now + timedelta(seconds=settings.refresh_ttl_seconds),
        status="active",
    )
    db.add(row)
    await db.flush()
    return token, row


async def login(
    db: AsyncSession,
    username: str,
    password: str,
    meta: RequestMeta,
) -> dict[str, Any]:
    username = normalize_username(username)
    user = (
        await db.execute(
            select(IAMUser).where(
                IAMUser.username == username,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    membership_for_policy = (
        (
            await db.execute(
                select(IAMUserTenant)
                .where(
                    IAMUserTenant.user_id == user.id,
                    IAMUserTenant.deleted_at.is_(None),
                    IAMUserTenant.status == "active",
                )
                .order_by(
                    IAMUserTenant.is_default.desc(),
                    IAMUserTenant.id.asc(),
                )
            )
        )
        .scalars()
        .first()
        if user is not None
        else None
    )
    policy_tenant_id = int(membership_for_policy.tenant_id) if membership_for_policy else 0
    from app.iam.security_center import (
        get_security_policy,
        upsert_security_case,
    )

    policy = await get_security_policy(db, policy_tenant_id)
    if await is_locked(username, meta.ip, policy):
        await write_login_log(db, user, username, "password", "fail", "account_locked", meta)
        await db.commit()
        raise IAMError("account_locked", 423, "账号或 IP 已被临时锁定")

    if user is None or user.status != "active" or not verify_password(password, user.password_hash):
        user_count, ip_count = await record_login_failure(username, meta.ip, policy)
        if user is not None and user_count >= int(policy["user_lock_failures"]):
            await upsert_security_case(
                db,
                tenant_id=policy_tenant_id,
                case_type="login_user_locked",
                target_type="user",
                target_id=username,
                target_label=user.display_name or username,
                reason=f"{int(policy['user_lock_minutes'])} 分钟内登录失败 {user_count} 次",
                severity="warning",
                duration_minutes=int(policy["user_lock_minutes"]),
                metadata={"failure_count": user_count},
            )
        if ip_count >= int(policy["ip_lock_failures"]):
            await upsert_security_case(
                db,
                tenant_id=policy_tenant_id,
                case_type="login_ip_locked",
                target_type="ip",
                target_id=str(meta.ip or "unknown"),
                target_label=str(meta.ip or "unknown"),
                reason=f"{int(policy['ip_lock_minutes'])} 分钟内失败 {ip_count} 次",
                severity="warning",
                duration_minutes=int(policy["ip_lock_minutes"]),
                metadata={"failure_count": ip_count},
            )
        await write_login_log(
            db,
            user,
            username,
            "password",
            "fail",
            "bad_credential" if user else "user_not_found",
            meta,
        )
        await db.commit()
        raise IAMError("bad_credential", 401, "用户名或密码错误")

    if user.password_expires_at and user.password_expires_at <= _now():
        user.must_change_password = True

    await clear_login_failures(username)
    memberships = await get_memberships(db, int(user.id))
    if not memberships:
        await write_login_log(db, user, username, "password", "fail", "no_tenant", meta)
        await db.commit()
        raise IAMError("no_tenant", 403, "账号没有有效租户")

    user.last_login_at = _now()
    user.last_login_ip = meta.ip[:64] or None
    if len(memberships) > 1:
        ticket = secrets.token_urlsafe(32)
        session = await _new_session(
            db,
            user,
            memberships[0],
            meta,
            "password",
            get_settings().tenant_ticket_ttl_seconds,
            session_status="pending_tenant",
            ticket_hash=hash_token(ticket),
        )
        await write_login_log(
            db,
            user,
            username,
            "password",
            "success",
            None,
            meta,
            session_id=session.session_id,
        )
        await db.commit()
        tenant_rows = (
            await db.execute(
                select(IAMTenant).where(
                    IAMTenant.id.in_([m.tenant_id for m in memberships]),
                    IAMTenant.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        tenant_map = {int(row.id): row for row in tenant_rows}
        tenants = []
        for membership in memberships:
            tenant = tenant_map.get(int(membership.tenant_id))
            if tenant is None or tenant.status != "active":
                raise IAMError("tenant_unavailable", 403, "租户不存在或已停用")
            tenants.append(
                {
                    "tenant_id": int(membership.tenant_id),
                    "tenant_code": str(tenant.code),
                    "tenant_name": str(tenant.name),
                    "tenant_short_name": tenant.short_name,
                    "is_default": bool(membership.is_default),
                }
            )
        return {
            "access_token": None,
            "token_type": "bearer",
            "expires_in": 0,
            "requires_tenant_selection": True,
            "tenant_ticket": ticket,
            "tenants": tenants,
            "user": _user_payload(user, ()),
            "must_change_password": bool(user.must_change_password),
        }

    membership = memberships[0]
    session = await _new_session(
        db,
        user,
        membership,
        meta,
        "password",
        get_settings().refresh_ttl_seconds,
    )
    refresh_token, _ = await _new_refresh(db, int(user.id), int(session.id), meta=meta)
    membership.last_access_at = _now()
    principal = await build_principal(db, user, membership, str(session.session_id))
    principal.session_row_id = int(session.id)
    access_token, expires_in = create_access_token(principal)
    await write_login_log(
        db,
        user,
        username,
        "password",
        "success",
        None,
        meta,
        session_id=session.session_id,
    )
    await db.commit()
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "tenant_id": principal.tenant_id,
        "requires_tenant_selection": False,
        "user": _user_payload(user, principal.role_codes),
        "refresh_token": refresh_token,
        "must_change_password": bool(user.must_change_password),
    }


async def select_tenant(
    db: AsyncSession, ticket: str, tenant_id: int, meta: RequestMeta
) -> dict[str, Any]:
    session = (
        await db.execute(
            select(IAMUserSession)
            .where(
                IAMUserSession.tenant_ticket_hash == hash_token(ticket),
                IAMUserSession.status == "pending_tenant",
                IAMUserSession.deleted_at.is_(None),
                IAMUserSession.expires_at > func.now(),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if session is None:
        raise IAMError("ticket_invalid", 401, "租户选择票据无效或已过期")
    user = await db.get(IAMUser, session.user_id)
    membership = await get_membership(db, int(session.user_id), tenant_id)
    if user is None or user.status != "active" or membership is None:
        raise IAMError("not_member", 403, "账号不属于该租户")
    session.active_tenant_id = tenant_id
    session.status = "active"
    session.tenant_ticket_hash = None
    session.expires_at = _now() + timedelta(seconds=get_settings().refresh_ttl_seconds)
    refresh_token, _ = await _new_refresh(db, int(user.id), int(session.id), meta=meta)
    membership.last_access_at = _now()
    principal = await build_principal(db, user, membership, str(session.session_id))
    principal.session_row_id = int(session.id)
    access_token, expires_in = create_access_token(principal)
    await write_login_log(db, user, user.username, "select", "success", None, meta, session_id=session.session_id)
    await db.commit()
    return {
        "access_token": access_token,
        "expires_in": expires_in,
        "tenant_id": principal.tenant_id,
        "refresh_token": refresh_token,
        "user": _user_payload(user, principal.role_codes),
        "requires_tenant_selection": False,
    }


async def switch_tenant(
    db: AsyncSession, principal: Principal, tenant_id: int, meta: RequestMeta
) -> dict[str, Any]:
    if principal.tenant_id == tenant_id:
        access_token, expires_in = create_access_token(principal)
        return {"access_token": access_token, "expires_in": expires_in}
    membership = await get_membership(db, principal.user_id, tenant_id)
    if membership is None:
        raise IAMError("not_member", 403, "账号不属于该租户")
    session = await db.get(IAMUserSession, principal.session_row_id)
    user = await db.get(IAMUser, principal.user_id)
    if session is None or user is None or session.status != "active":
        raise IAMError("session_revoked", 401, "会话已失效")
    await revoke_refresh_for_session(db, int(session.id), "switch_tenant")
    session.active_tenant_id = tenant_id
    session.expires_at = _now() + timedelta(seconds=get_settings().refresh_ttl_seconds)
    refresh_token, _ = await _new_refresh(db, int(user.id), int(session.id), meta=meta)
    principal = await build_principal(db, user, membership, str(session.session_id))
    principal.session_row_id = int(session.id)
    access_token, expires_in = create_access_token(principal)
    await write_login_log(db, user, user.username, "switch", "success", None, meta, session_id=session.session_id)
    await db.commit()
    return {
        "access_token": access_token,
        "expires_in": expires_in,
        "refresh_token": refresh_token,
        "user": _user_payload(user, principal.role_codes),
        "tenant_id": tenant_id,
    }


def _refresh_result_key(token_hash: str) -> str:
    return f"iam:refresh:result:{token_hash}"


async def _get_refresh_result(token_hash: str) -> dict[str, Any] | None:
    client = await _redis()
    if client is None:
        return None
    try:
        async with client:
            raw = await client.get(_refresh_result_key(token_hash))
        return json.loads(raw) if raw else None
    except Exception:
        return None


async def _store_refresh_result(
    token_hash: str, payload: dict[str, Any], ttl_seconds: int
) -> None:
    client = await _redis()
    if client is None or ttl_seconds <= 0:
        return
    try:
        async with client:
            await client.set(
                _refresh_result_key(token_hash),
                json.dumps(payload, separators=(",", ":")),
                ex=max(1, ttl_seconds),
            )
    except Exception:
        pass


async def refresh(
    db: AsyncSession, refresh_token: str, meta: RequestMeta
) -> dict[str, Any]:
    token_hash = hash_token(refresh_token)
    row = (
        await db.execute(
            select(IAMRefreshToken).where(
                IAMRefreshToken.token_hash == token_hash,
                IAMRefreshToken.deleted_at.is_(None),
            ).with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise IAMError("refresh_invalid", 401, "刷新凭据无效")
    now = _now()
    if row.status == "used":
        if row.used_at and (now - row.used_at).total_seconds() <= get_settings().refresh_grace_seconds:
            if cached := await _get_refresh_result(token_hash):
                return cached
            # A concurrent request can observe "used" in the tiny interval
            # between the winning transaction commit and Redis result caching.
            # Reissue an access token from the same authoritative session rather
            # than forcing the browser into a retry/409 loop.
            session = await db.get(IAMUserSession, row.session_id)
            user = await db.get(IAMUser, row.user_id)
            membership = (
                await get_membership(
                    db, int(row.user_id), int(session.active_tenant_id or 0)
                )
                if session is not None
                else None
            )
            if (
                session is not None
                and session.status == "active"
                and session.expires_at > now
                and user is not None
                and user.status == "active"
                and membership is not None
            ):
                principal = await build_principal(
                    db, user, membership, str(session.session_id)
                )
                principal.session_row_id = int(session.id)
                access_token, expires_in = create_access_token(principal)
                return {
                    "access_token": access_token,
                    "expires_in": expires_in,
                    "refresh_token": None,
                    "user": _user_payload(user, principal.role_codes),
                    "refresh_reused": True,
                }
            raise IAMError("refresh_in_progress", 409, "刷新正在处理中，请重试")
        await revoke_refresh_family(db, row.token_family_id, "reuse_detected")
        await revoke_all_user_sessions(db, int(row.user_id), "refresh_reuse")
        from app.iam.security_center import upsert_security_case

        reused_user = await db.get(IAMUser, row.user_id)
        reused_membership = (
            await db.execute(
                select(IAMUserTenant)
                .where(
                    IAMUserTenant.user_id == row.user_id,
                    IAMUserTenant.deleted_at.is_(None),
                    IAMUserTenant.status == "active",
                )
                .order_by(
                    IAMUserTenant.is_default.desc(),
                    IAMUserTenant.id.asc(),
                )
            )
        ).scalars().first()
        await upsert_security_case(
            db,
            tenant_id=int(reused_membership.tenant_id) if reused_membership else 0,
            case_type="refresh_token_reuse",
            target_type="session",
            target_id=str(row.session_id),
            target_label=(
                (reused_user.display_name or reused_user.username)
                if reused_user
                else str(row.session_id)
            ),
            reason="检测到已使用 Refresh Token 被再次提交，已撤销其会话",
            severity="critical",
            metadata={
                "user_id": int(row.user_id),
                "token_family_id": str(row.token_family_id),
            },
        )
        await db.commit()
        raise IAMError("refresh_reuse", 401, "刷新凭据已被使用，已安全下线")
    if row.status != "active" or row.revoked_at is not None or row.expires_at <= now:
        raise IAMError("refresh_invalid", 401, "刷新凭据已过期或已撤销")
    session = await db.get(IAMUserSession, row.session_id)
    if session is None or session.status != "active" or session.expires_at <= now:
        raise IAMError("session_revoked", 401, "会话已失效")
    user = await db.get(IAMUser, row.user_id)
    membership = await get_membership(db, int(row.user_id), int(session.active_tenant_id or 0))
    if user is None or user.status != "active" or membership is None:
        raise IAMError("user_disabled", 401, "账号已停用")
    row.status = "used"
    row.used_at = now
    new_token, new_row = await _new_refresh(
        db,
        int(row.user_id),
        int(row.session_id),
        family_id=str(row.token_family_id),
        prev_token_id=int(row.id),
        seq=int(row.rotate_seq) + 1,
        meta=meta,
    )
    session.last_active_at = now
    principal = await build_principal(db, user, membership, str(session.session_id))
    principal.session_row_id = int(session.id)
    access_token, expires_in = create_access_token(principal)
    await db.commit()
    result = {
        "access_token": access_token,
        "expires_in": expires_in,
        "refresh_token": new_token,
        "token_id": int(new_row.id),
        "user": _user_payload(user, principal.role_codes),
    }
    await _store_refresh_result(
        token_hash, result, get_settings().refresh_grace_seconds
    )
    return result


async def logout(
    db: AsyncSession, refresh_token: str | None
) -> None:
    if not refresh_token:
        return
    row = (
        await db.execute(
            select(IAMRefreshToken).where(
                IAMRefreshToken.token_hash == hash_token(refresh_token),
                IAMRefreshToken.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row and row.session_id:
        await revoke_session(db, int(row.session_id), "logout")
        await db.commit()


async def revoke_refresh_for_session(db: AsyncSession, session_row_id: int, reason: str) -> None:
    now = _now()
    await db.execute(
        IAMRefreshToken.__table__.update()
        .where(
            IAMRefreshToken.session_id == session_row_id,
            IAMRefreshToken.status.in_(("active", "used")),
            IAMRefreshToken.revoked_at.is_(None),
        )
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )


async def revoke_refresh_family(db: AsyncSession, family_id: str, reason: str) -> None:
    now = _now()
    await db.execute(
        IAMRefreshToken.__table__.update()
        .where(
            IAMRefreshToken.token_family_id == family_id,
            IAMRefreshToken.revoked_at.is_(None),
        )
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )


async def revoke_session(db: AsyncSession, session_row_id: int, reason: str) -> None:
    now = _now()
    await db.execute(
        IAMUserSession.__table__.update()
        .where(IAMUserSession.id == session_row_id)
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )
    await revoke_refresh_for_session(db, session_row_id, reason)


async def revoke_all_user_sessions(db: AsyncSession, user_id: int, reason: str) -> None:
    now = _now()
    await db.execute(
        IAMUserSession.__table__.update()
        .where(IAMUserSession.user_id == user_id, IAMUserSession.deleted_at.is_(None))
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )
    await db.execute(
        IAMRefreshToken.__table__.update()
        .where(
            IAMRefreshToken.user_id == user_id,
            IAMRefreshToken.revoked_at.is_(None),
        )
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )


async def revoke_tenant_sessions(
    db: AsyncSession, user_id: int, tenant_id: int, reason: str
) -> None:
    """Revoke only sessions whose active tenant is the membership being removed."""
    now = _now()
    session_ids = list(
        (
            await db.execute(
                select(IAMUserSession.id).where(
                    IAMUserSession.user_id == user_id,
                    IAMUserSession.active_tenant_id == tenant_id,
                    IAMUserSession.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    await db.execute(
        IAMUserSession.__table__.update()
        .where(
            IAMUserSession.user_id == user_id,
            IAMUserSession.active_tenant_id == tenant_id,
            IAMUserSession.deleted_at.is_(None),
        )
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )
    if session_ids:
        await db.execute(
            IAMRefreshToken.__table__.update()
            .where(
                IAMRefreshToken.user_id == user_id,
                IAMRefreshToken.session_id.in_(session_ids),
                IAMRefreshToken.revoked_at.is_(None),
            )
            .values(
                status="revoked",
                revoked_at=now,
                revoke_reason=reason,
                updated_at=now,
            )
        )


async def revoke_all_tenant_sessions(
    db: AsyncSession, tenant_id: int, reason: str
) -> None:
    """Revoke every session and refresh token active in one tenant."""
    now = _now()
    session_ids = list(
        (
            await db.execute(
                select(IAMUserSession.id).where(
                    IAMUserSession.active_tenant_id == tenant_id,
                    IAMUserSession.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    await db.execute(
        IAMUserSession.__table__.update()
        .where(
            IAMUserSession.active_tenant_id == tenant_id,
            IAMUserSession.deleted_at.is_(None),
        )
        .values(status="revoked", revoked_at=now, revoke_reason=reason, updated_at=now)
    )
    if session_ids:
        await db.execute(
            IAMRefreshToken.__table__.update()
            .where(
                IAMRefreshToken.session_id.in_(session_ids),
                IAMRefreshToken.revoked_at.is_(None),
            )
            .values(
                status="revoked",
                revoked_at=now,
                revoke_reason=reason,
                updated_at=now,
            )
        )


async def write_login_log(
    db: AsyncSession,
    user: IAMUser | None,
    username: str,
    login_type: str,
    result: str,
    fail_reason: str | None,
    meta: RequestMeta,
    session_id: str | None = None,
) -> None:
    db.add(
        IAMLoginLog(
            tenant_id=0,
            user_id=user.id if user else None,
            username=(username or "")[:64],
            login_type=login_type,
            result=result,
            fail_reason=fail_reason,
            risk_level="low",
            ip=(meta.ip or "")[:64],
            user_agent=(meta.user_agent or "")[:500] or None,
            device_type=meta.device_type,
            device_fp=meta.device_fp,
            session_id=session_id,
            request_id=meta.request_id,
            trace_id=meta.trace_id,
            detail={},
        )
    )


async def write_audit(
    db: AsyncSession,
    principal: Principal | Any | None,
    module: str,
    action: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    result: str = "success",
    error: str | None = None,
) -> None:
    tenant_id = getattr(principal, "tenant_id", None)
    if tenant_id is None:
        tenant_id = getattr(principal, "iam_tenant_id", 0)
    user_id = getattr(principal, "user_id", None)
    if user_id is None:
        user_id = getattr(principal, "iam_user_id", None)
    db.add(
        IAMAuditLog(
            tenant_id=int(tenant_id or 0),
            user_id=int(user_id) if user_id is not None else None,
            username=getattr(principal, "username", None),
            module=module,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            result=result,
            before_data=before,
            after_data=after,
            error_msg=error,
            extra={},
        )
    )


async def _redis():
    try:
        from redis.asyncio import from_url

        return from_url(get_settings().redis_url, decode_responses=True)
    except Exception:
        return None


_local_failures: dict[str, tuple[int, datetime]] = {}
_local_lock = asyncio.Lock()


async def _incr_failure(key: str, ttl: int) -> int:
    redis = await _redis()
    if redis is not None:
        try:
            async with redis:
                count = await redis.incr(key)
                if count == 1:
                    await redis.expire(key, ttl)
                return int(count)
        except Exception:
            pass
    async with _local_lock:
        now = _now()
        count, expires = _local_failures.get(key, (0, now + timedelta(seconds=ttl)))
        if expires <= now:
            count, expires = 0, now + timedelta(seconds=ttl)
        count += 1
        _local_failures[key] = (count, expires)
        return count


async def record_login_failure(
    username: str, ip: str, policy: dict[str, Any] | None = None
) -> tuple[int, int]:
    user_minutes = int((policy or {}).get("user_lock_minutes") or 15)
    ip_minutes = int((policy or {}).get("ip_lock_minutes") or 10)
    user_count = await _incr_failure(
        f"iam:fail:user:{hashlib.sha256(username.encode()).hexdigest()}",
        user_minutes * 60,
    )
    ip_count = await _incr_failure(
        f"iam:fail:ip:{hashlib.sha256(ip.encode()).hexdigest()}",
        ip_minutes * 60,
    )
    return user_count, ip_count


async def is_locked(
    username: str, ip: str, policy: dict[str, Any] | None = None
) -> bool:
    redis = await _redis()
    user_key = f"iam:fail:user:{hashlib.sha256(username.encode()).hexdigest()}"
    ip_key = f"iam:fail:ip:{hashlib.sha256(ip.encode()).hexdigest()}"
    if redis is not None:
        try:
            async with redis:
                user_count = int(await redis.get(user_key) or 0)
                ip_count = int(await redis.get(ip_key) or 0)
                return (
                    user_count >= int((policy or {}).get("user_lock_failures") or 5)
                    or ip_count >= int((policy or {}).get("ip_lock_failures") or 20)
                )
        except Exception:
            pass
    now = _now()
    async with _local_lock:
        user_count, user_exp = _local_failures.get(user_key, (0, now))
        ip_count, ip_exp = _local_failures.get(ip_key, (0, now))
        return (
            (
                user_exp > now
                and user_count >= int((policy or {}).get("user_lock_failures") or 5)
            )
            or (
                ip_exp > now
                and ip_count >= int((policy or {}).get("ip_lock_failures") or 20)
            )
        )


async def clear_login_failures(username: str) -> None:
    redis = await _redis()
    key = f"iam:fail:user:{hashlib.sha256(username.encode()).hexdigest()}"
    if redis is not None:
        try:
            async with redis:
                await redis.delete(key)
        except Exception:
            pass
    async with _local_lock:
        _local_failures.pop(key, None)


def _user_payload(user: IAMUser, roles: Iterable[str]) -> dict[str, Any]:
    from app.security import resolve_avatar_url

    return {
        "id": int(user.legacy_user_id or user.id),
        "uid": int(user.id),
        "legacy_user_id": int(user.legacy_user_id) if user.legacy_user_id else None,
        "username": user.username,
        "display_name": user.display_name,
        "email": user.email,
        "avatar_url": resolve_avatar_url(user.avatar_url),
        "roles": list(roles),
        "must_change_password": bool(user.must_change_password),
    }

