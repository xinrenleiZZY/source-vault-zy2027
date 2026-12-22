"""Legacy user-management API backed by IAM.

The existing user page still sends legacy role IDs.  This router maps those IDs
to IAM role IDs and keeps the old users/roles shadow tables synchronized.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, delete, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from app.database import get_db
from app.iam.legacy import sync_user_and_roles
from app.iam.data_scope import resolve_data_scope
from app.iam.models import (
    IAMRole,
    IAMUser,
    IAMUserOrg,
    IAMUserRole,
    IAMUserTenant,
)
from app.iam.service import (
    BASELINE_ROLE_CODES,
    IAMError,
    baseline_role_code,
    build_principal,
    ensure_email_available,
    hash_password,
    revoke_all_user_sessions,
    permission_matches,
    validate_new_password,
    validate_username,
    verify_password,
    write_audit,
)
from app.iam.security_center import (
    get_security_policy,
    password_expiration,
    validate_password_for_policy,
)
from app.iam.user_lifecycle import (
    purge_user_account,
    unbind_user_from_tenant,
)
from app.models.notification import Notification
from app.services.notifications import create_onboarding_guide
from app.models.role import Role
from app.models.user import User
from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserRolesUpdate,
    UserUpdate,
    UserWithRoles,
)
from app.security import (
    get_current_user,
    require_any_iam_permission,
    require_iam_permission,
)

router = APIRouter(prefix="/users", tags=["users"])


async def _iam_by_legacy(db: AsyncSession, legacy_id: int) -> IAMUser | None:
    return (
        await db.execute(
            select(IAMUser).where(
                IAMUser.legacy_user_id == legacy_id,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()


async def _legacy_user(
    db: AsyncSession, iam_user: IAMUser, tenant_id: int
) -> User:
    legacy = await sync_user_and_roles(db, iam_user, tenant_id)
    await db.flush()
    await db.refresh(legacy)
    return legacy


def _role_items(roles: list[IAMRole]) -> list[dict]:
    return [
        {
            "id": int(role.id),
            "name": role.role_name,
            "role_code": role.role_code,
            "is_system": bool(role.is_system),
        }
        for role in roles
    ]


def _user_with_roles(
    user: User,
    roles: list[IAMRole],
    iam_user: IAMUser,
    membership: IAMUserTenant | None,
) -> UserWithRoles:
    return UserWithRoles(
        id=user.id,
        uid=int(iam_user.id),
        username=user.username,
        display_name=user.display_name,
        email=user.email,
        enabled=user.enabled,
        created_at=user.created_at,
        updated_at=user.updated_at,
        roles=_role_items(roles),
        user_type=iam_user.user_type,
        membership_type=membership.membership_type if membership else None,
    )


async def _roles_from_iam_ids(
    db: AsyncSession, role_ids: list[int], tenant_id: int
) -> list[IAMRole]:
    if not role_ids:
        return []
    roles = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == tenant_id,
                IAMRole.id.in_(role_ids),
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    if len(roles) != len(set(role_ids)):
        raise HTTPException(400, "部分 role_id 不存在")
    return list(roles)


async def _roles_for_user(
    db: AsyncSession, user_id: int, tenant_id: int
) -> list[IAMRole]:
    return list(
        (
            await db.execute(
                select(IAMRole)
                .join(IAMUserRole, IAMUserRole.role_id == IAMRole.id)
                .where(
                    IAMUserRole.user_id == user_id,
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                    IAMRole.deleted_at.is_(None),
                )
                .order_by(IAMRole.sort_order.asc(), IAMRole.id.asc())
            )
        ).scalars().all()
    )


async def _roles_for_users(
    db: AsyncSession, user_ids: list[int], tenant_id: int
) -> dict[int, list[IAMRole]]:
    if not user_ids:
        return {}
    rows = (
        await db.execute(
            select(IAMUserRole.user_id, IAMRole)
            .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
            .where(
                IAMUserRole.user_id.in_(user_ids),
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.tenant_id == tenant_id,
                IAMRole.deleted_at.is_(None),
            )
            .order_by(IAMUserRole.user_id.asc(), IAMRole.sort_order.asc(), IAMRole.id.asc())
        )
    ).all()
    result: dict[int, list[IAMRole]] = {int(user_id): [] for user_id in user_ids}
    for user_id, role in rows:
        result.setdefault(int(user_id), []).append(role)
    return result


async def _membership(
    db: AsyncSession, user_id: int, tenant_id: int
) -> IAMUserTenant | None:
    return (
        await db.execute(
            select(IAMUserTenant).where(
                IAMUserTenant.user_id == user_id,
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()


@router.get("", response_model=dict)
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: Optional[str] = Query(None),
    role_id: Optional[int] = Query(None, ge=1),
    membership_type: Optional[str] = Query(
        None, pattern="^(guest|employee|supplier|service)$"
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_any_iam_permission("iam:user:read", "iam:employee:read")
    ),
) -> dict:
    tenant_id = int(current_user.iam_tenant_id)
    filters = [
        IAMUser.deleted_at.is_(None),
        IAMUserTenant.tenant_id == tenant_id,
        IAMUserTenant.deleted_at.is_(None),
    ]
    principal = getattr(current_user, "iam_principal", None)
    if principal is None:
        principal_user = await db.get(IAMUser, current_user.iam_user_id)
        membership = await _membership(db, int(current_user.iam_user_id), tenant_id)
        if principal_user is None or membership is None:
            raise HTTPException(404, "用户不属于当前租户")
        principal = await build_principal(db, principal_user, membership, "")
    scope = await resolve_data_scope(db, principal, "iam:user")
    # Keep tenant/all independent from organization mappings; legacy imports
    # contain valid tenant members that do not yet have an iam_user_org row.
    if scope.get("scope_type") not in {"tenant", "all"}:
        scope_predicates = []
        if scope.get("include_self"):
            scope_predicates.append(IAMUser.id == principal.user_id)
        scoped_org_ids = scope.get("org_ids") or []
        if scoped_org_ids:
            scope_predicates.append(
                or_(
                    IAMUserTenant.primary_org_id.in_(scoped_org_ids),
                    IAMUser.id.in_(
                        select(IAMUserOrg.user_id).where(
                            IAMUserOrg.tenant_id == tenant_id,
                            IAMUserOrg.org_id.in_(scoped_org_ids),
                            IAMUserOrg.deleted_at.is_(None),
                        )
                    ),
                )
            )
        filters.append(
            or_(*scope_predicates) if scope_predicates else false()
        )
    if keyword:
        like = f"%{keyword.strip()}%"
        filters.append(
            (IAMUser.username.ilike(like))
            | (IAMUser.display_name.ilike(like))
            | (IAMUser.email.ilike(like))
        )
    if membership_type:
        filters.append(IAMUserTenant.membership_type == membership_type)
    if role_id is not None:
        filters.append(
            IAMUser.id.in_(
                select(IAMUserRole.user_id).where(
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.role_id == role_id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                )
            )
        )
    rows = (
        await db.execute(
            select(
                IAMUser,
                IAMUserTenant,
                User,
                func.count(IAMUser.id).over().label("row_total"),
            )
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .outerjoin(User, User.id == IAMUser.legacy_user_id)
            .options(noload(User.roles))
            .where(*filters)
            .order_by(
                case(
                    (func.lower(IAMUser.username) == "admin", 0),
                    (func.lower(IAMUser.username) == "zzy", 1),
                    else_=2,
                ),
                IAMUser.id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    total = int(rows[0].row_total or 0) if rows else 0
    user_ids = [int(iam_user.id) for iam_user, _, _, _ in rows]
    roles_by_user = await _roles_for_users(db, user_ids, tenant_id)
    items = []
    for iam_user, membership, legacy, _ in rows:
        if legacy is None:
            raise HTTPException(500, f"用户 {iam_user.username} 的兼容映射缺失")
        items.append(
            _user_with_roles(
                legacy,
                roles_by_user.get(int(iam_user.id), []),
                iam_user,
                membership,
            )
        )
    return {
        "items": items,
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (int(total or 0) + page_size - 1) // page_size),
    }


@router.post("", response_model=UserWithRoles, status_code=status.HTTP_201_CREATED)
async def create_user(
    req: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_iam_permission("iam:user:create")),
) -> UserWithRoles:
    tenant_id = int(current_user.iam_tenant_id)
    username = validate_username(req.username)
    validate_new_password(req.password)
    policy = await get_security_policy(db, tenant_id)
    try:
        validate_password_for_policy(req.password, policy)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if (
        await db.execute(
            select(IAMUser.id).where(
                IAMUser.username == username,
                IAMUser.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none():
        raise HTTPException(409, f"用户名 '{username}' 已存在")
    email = str(req.email).strip() if req.email else None
    try:
        await ensure_email_available(db, email)
    except IAMError as exc:
        raise HTTPException(exc.status_code, exc.detail) from exc
    requested_role_ids = req.iam_role_ids if req.iam_role_ids is not None else (req.role_ids or [])
    iam_roles = await _roles_from_iam_ids(db, requested_role_ids, tenant_id)
    if any(role.role_code == "admin" for role in iam_roles):
        raise HTTPException(403, "系统管理员角色只能由 admin 账户持有")
    iam_user = IAMUser(
        tenant_id=0,
        username=username,
        display_name=req.display_name,
        email=email,
        user_type="person",
        status="active" if req.enabled else "disabled",
        password_hash=hash_password(req.password),
        password_alg="bcrypt",
        password_expires_at=password_expiration(policy),
        must_change_password=True,
    )
    db.add(iam_user)
    await db.flush()
    membership = IAMUserTenant(
        tenant_id=tenant_id,
        user_id=iam_user.id,
        membership_type="employee",
        is_default=True,
        perm_version=1,
        status="active",
        source="manual",
    )
    db.add(membership)
    # The membership trigger runs on the user-role insert below; flush the
    # membership first so it is visible to the trigger in the same transaction.
    await db.flush()
    baseline = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == tenant_id,
                IAMRole.role_code == "employee",
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if baseline is None:
        raise HTTPException(500, "基础角色 employee 不存在")
    iam_roles = [
        role
        for role in iam_roles
        if role.role_code not in BASELINE_ROLE_CODES
        or role.role_code == "employee"
    ]
    if all(int(role.id) != int(baseline.id) for role in iam_roles):
        iam_roles.append(baseline)
    for role in iam_roles:
        db.add(
            IAMUserRole(
                tenant_id=tenant_id,
                user_id=iam_user.id,
                role_id=role.id,
                grant_source="manual",
                status="active",
            )
        )
    await db.flush()
    legacy = await sync_user_and_roles(db, iam_user, tenant_id)
    await create_onboarding_guide(db, tenant_id, username)
    await write_audit(
        db, current_user, "iam", "user_create", "iam_user", str(iam_user.id)
    )
    await db.commit()
    await db.refresh(legacy)
    await db.refresh(iam_user)
    return _user_with_roles(legacy, iam_roles, iam_user, membership)


@router.put("/{user_id}", response_model=UserWithRoles)
async def update_user(
    user_id: int,
    req: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserWithRoles:
    is_self = int(user_id) == int(current_user.id)
    permissions = set(getattr(current_user, "iam_permissions", ()) or ())
    iam_user = await _iam_by_legacy(db, user_id)
    if iam_user is None:
        raise HTTPException(404, "用户不存在")
    if not is_self:
        required = {"iam:user:update"}
        enabled_changed = (
            req.enabled is not None
            and req.enabled != (iam_user.status == "active")
        )
        if enabled_changed:
            required.add("iam:user:disable")
        if req.password:
            required.add("iam:user:reset-password")
        if not all(
            any(permission_matches(item, code) for item in permissions)
            for code in required
        ):
            raise HTTPException(
                403,
                "权限不足：" + "、".join(sorted(required)),
            )
    if is_self and req.password:
        raise HTTPException(400, "修改密码请使用 /api/auth/change-password")
    if req.display_name is not None:
        iam_user.display_name = req.display_name
    if req.email is not None:
        email = str(req.email).strip() or None
        try:
            await ensure_email_available(db, email, int(iam_user.id))
        except IAMError as exc:
            raise HTTPException(exc.status_code, exc.detail) from exc
        iam_user.email = email
    if req.enabled is not None and not is_self:
        iam_user.status = "active" if req.enabled else "disabled"
        if not req.enabled:
            await revoke_all_user_sessions(db, int(iam_user.id), "admin_disabled")
    if req.password:
        tenant_id = int(current_user.iam_tenant_id)
        policy = await get_security_policy(db, tenant_id)
        try:
            validate_password_for_policy(req.password, policy)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        iam_user.password_hash = hash_password(req.password)
        iam_user.password_changed_at = datetime.now(timezone.utc)
        iam_user.password_expires_at = password_expiration(policy)
        iam_user.must_change_password = True
        await revoke_all_user_sessions(db, int(iam_user.id), "admin_password_reset")
    tenant_id = int(current_user.iam_tenant_id)
    legacy = await sync_user_and_roles(db, iam_user, tenant_id)
    await db.commit()
    roles = await _roles_for_user(db, int(iam_user.id), tenant_id)
    membership = await _membership(db, int(iam_user.id), tenant_id)
    await db.refresh(legacy)
    await db.refresh(iam_user)
    return _user_with_roles(
        legacy,
        roles,
        iam_user,
        membership,
    )


@router.put("/{user_id}/roles", response_model=UserWithRoles)
async def set_user_roles(
    user_id: int,
    req: UserRolesUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_iam_permission("iam:role:assign")),
) -> UserWithRoles:
    tenant_id = int(current_user.iam_tenant_id)
    iam_user = await _iam_by_legacy(db, user_id)
    if iam_user is None:
        raise HTTPException(404, "用户不存在")
    requested_role_ids = req.iam_role_ids if req.iam_role_ids is not None else req.role_ids
    roles = await _roles_from_iam_ids(db, requested_role_ids, tenant_id)
    membership = await _membership(db, int(iam_user.id), tenant_id)
    if membership is None:
        raise HTTPException(404, "用户不属于当前租户")
    if int(iam_user.id) == int(current_user.iam_user_id):
        raise HTTPException(403, "不能修改当前账号自身的角色")
    if any(role.role_code == "admin" for role in roles):
        if (
            str(current_user.username).lower() != "admin"
            or str(iam_user.username).lower() != "admin"
        ):
            raise HTTPException(
                403,
                "系统管理员角色只能分配给 admin 账户，且只能由 admin 操作",
            )
    baseline_code = baseline_role_code(membership.membership_type)
    baseline = (
        await db.execute(
            select(IAMRole).where(
                IAMRole.tenant_id == tenant_id,
                IAMRole.role_code == baseline_code,
                IAMRole.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if baseline_code and baseline is None:
        raise HTTPException(500, f"基础角色 {baseline_code} 不存在")
    roles = [
        role
        for role in roles
        if role.role_code not in BASELINE_ROLE_CODES
        or role.role_code == baseline_code
    ]
    if baseline is not None and all(int(role.id) != int(baseline.id) for role in roles):
        roles.append(baseline)
    # A request cannot remove the last admin role.
    has_admin_before = bool(
        (
            await db.execute(
                select(IAMUserRole.id)
                .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
                .where(
                    IAMUserRole.user_id == iam_user.id,
                    IAMRole.role_code == "admin",
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
    )
    has_admin_after = any(role.role_code == "admin" for role in roles)
    if has_admin_before and not has_admin_after:
        admin_count = (
            await db.execute(
                select(func.count(IAMUserRole.id))
                .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
                .where(
                    IAMRole.role_code == "admin",
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                )
            )
        ).scalar_one()
        if int(admin_count or 0) <= 1:
            raise HTTPException(400, "不能移除最后一位管理员的 admin 角色")
    now = datetime.now(timezone.utc)
    await db.execute(
        IAMUserRole.__table__.update()
        .where(
            IAMUserRole.user_id == iam_user.id,
            IAMUserRole.tenant_id == tenant_id,
            IAMUserRole.deleted_at.is_(None),
        )
        .values(deleted_at=now, status="revoked", updated_at=now)
    )
    for role in roles:
        db.add(
            IAMUserRole(
                tenant_id=tenant_id,
                user_id=iam_user.id,
                role_id=role.id,
                grant_source="manual",
                status="active",
            )
        )
    await db.flush()
    legacy = await sync_user_and_roles(db, iam_user, tenant_id)
    await db.commit()
    return _user_with_roles(legacy, roles, iam_user, membership)


@router.delete("/{user_id}/membership", status_code=status.HTTP_200_OK)
async def unbind_user_membership(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_iam_permission("iam:user:delete")),
) -> None:
    """Remove only this tenant's membership; retain the global account."""
    if int(user_id) == int(current_user.id):
        raise HTTPException(400, "不能解绑当前登录账号")
    iam_user = await _iam_by_legacy(db, user_id)
    if iam_user is None:
        raise HTTPException(404, "用户不存在")
    tenant_id = int(current_user.iam_tenant_id)
    membership = await _membership(db, int(iam_user.id), tenant_id)
    if membership is None:
        raise HTTPException(404, "用户不属于当前租户")
    await unbind_user_from_tenant(db, int(iam_user.id), tenant_id)
    await sync_user_and_roles(db, iam_user, tenant_id)
    await write_audit(
        db,
        current_user,
        "iam",
        "user_tenant_unbind",
        "iam_user",
        str(iam_user.id),
        after={"tenant_id": tenant_id},
    )
    await db.commit()


@router.delete("/{user_id}", status_code=status.HTTP_200_OK)
async def permanently_delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_iam_permission("iam:user:purge")),
) -> None:
    """Permanently close the account and remove it from every tenant."""
    if int(user_id) == int(current_user.id):
        raise HTTPException(400, "不能删除当前登录账号")
    iam_user = await _iam_by_legacy(db, user_id)
    if iam_user is None:
        raise HTTPException(404, "用户不存在")
    tenant_id = int(current_user.iam_tenant_id)
    if await _membership(db, int(iam_user.id), tenant_id) is None:
        raise HTTPException(404, "用户不属于当前租户")
    await purge_user_account(db, iam_user)
    await sync_user_and_roles(db, iam_user, tenant_id)
    await write_audit(
        db,
        current_user,
        "iam",
        "user_purge",
        "iam_user",
        str(iam_user.id),
    )
    await db.commit()
