"""Effective organization/data-scope resolution for the current principal."""
from __future__ import annotations

from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.iam.models import (
    IAMOrg,
    IAMObjectGrant,
    IAMRole,
    IAMRoleDataScope,
    IAMRoleInherit,
    IAMUserDataScope,
    IAMUserOrg,
    IAMUserRole,
)
from app.iam.service import Principal

async def primary_org_id(
    db: AsyncSession, user_id: int, tenant_id: int
) -> int | None:
    # Principal already carries membership.primary_org_id. This helper is only
    # used as a compatibility fallback for legacy memberships without it.
    value = (
        await db.execute(
            select(IAMUserOrg.org_id).where(
                IAMUserOrg.user_id == user_id,
                IAMUserOrg.tenant_id == tenant_id,
                IAMUserOrg.is_primary.is_(True),
                IAMUserOrg.deleted_at.is_(None),
            ).limit(1)
        )
    ).scalar_one_or_none()
    return int(value) if value else None


async def effective_role_ids(
    db: AsyncSession, user_id: int, tenant_id: int
) -> set[int]:
    direct = set(
        (
            await db.execute(
                select(IAMUserRole.role_id).where(
                    IAMUserRole.user_id == user_id,
                    IAMUserRole.tenant_id == tenant_id,
                    IAMUserRole.status == "active",
                    IAMUserRole.deleted_at.is_(None),
                    IAMUserRole.effective_from <= func.now(),
                    or_(
                        IAMUserRole.effective_to.is_(None),
                        IAMUserRole.effective_to > func.now(),
                    ),
                    IAMUserRole.role_id.in_(
                        select(IAMRole.id).where(
                            IAMRole.tenant_id == tenant_id,
                            IAMRole.status == "enabled",
                            IAMRole.deleted_at.is_(None),
                        )
                    ),
                )
            )
        ).scalars().all()
    )
    if not direct:
        return set()
    edges = (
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
    effective = set(int(value) for value in direct)
    while True:
        before = len(effective)
        for child, parent in edges:
            if int(child) in effective:
                effective.add(int(parent))
        if len(effective) == before:
            break
    enabled = set(
        (
            await db.execute(
                select(IAMRole.id).where(
                    IAMRole.tenant_id == tenant_id,
                    IAMRole.id.in_(effective),
                    IAMRole.status == "enabled",
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    return {int(value) for value in enabled}


def _overridden_rows(rows: list[Any], resource_code: str) -> list[Any]:
    exact = [
        row
        for row in rows
        if str(row.resource_code) == resource_code
    ]
    return exact if exact else [
        row for row in rows if str(row.resource_code) == "*"
    ]


def _per_role_effective_scopes(
    rows: list[IAMRoleDataScope], resource_code: str
) -> list[IAMRoleDataScope]:
    grouped: dict[int, list[IAMRoleDataScope]] = {}
    for row in rows:
        grouped.setdefault(int(row.role_id), []).append(row)
    effective: list[IAMRoleDataScope] = []
    for role_rows in grouped.values():
        effective.extend(_overridden_rows(role_rows, resource_code))
    return effective


def _materialize_rows(
    rows: list[Any],
    user_org_id: int | None,
    org_paths: dict[int, str],
    all_org_ids: set[int],
) -> tuple[bool, set[int], set[str], dict[str, Any]]:
    include_self = False
    org_ids: set[int] = set()
    source_types: set[str] = set()
    field_mask: dict[str, Any] = {}
    for row in rows:
        scope_type = str(row.scope_type)
        source_types.add(scope_type)
        if bool(getattr(row, "include_self", False)):
            include_self = True
        if scope_type == "self":
            include_self = True
        elif scope_type == "department":
            if user_org_id is not None:
                org_ids.add(user_org_id)
        elif scope_type == "department_tree":
            if user_org_id is not None:
                prefix = org_paths.get(user_org_id, "")
                if prefix:
                    org_ids.update(
                        org_id
                        for org_id, path in org_paths.items()
                        if path.startswith(prefix)
                    )
        elif scope_type == "custom":
            org_ids.update(
                int(value)
                for value in (getattr(row, "org_ids", None) or [])
                if int(value) in all_org_ids
            )
        elif scope_type in {"tenant", "all"}:
            org_ids.update(all_org_ids)
        if getattr(row, "field_mask", None):
            field_mask.update(row.field_mask)
    return include_self, org_ids & all_org_ids, source_types, field_mask


def _summarize_scope_type(
    include_self: bool,
    org_ids: set[int],
    all_org_ids: set[int],
    source_types: set[str],
    user_org_id: int | None,
) -> str:
    if not org_ids:
        return "self" if include_self else "none"
    if all_org_ids and org_ids == all_org_ids:
        return "all" if "all" in source_types else "tenant"
    if include_self:
        return "custom"
    if len(org_ids) == 1 and user_org_id in org_ids:
        return "department"
    if user_org_id is not None and "department_tree" in source_types:
        return "department_tree"
    return "custom"


def _combine_scope_rows(
    role_rows: list[Any],
    allow_rows: list[Any],
    deny_rows: list[Any],
    user_org_id: int | None,
    org_paths: dict[int, str],
    all_org_ids: set[int],
) -> tuple[bool, set[int], set[str], dict[str, Any]]:
    role_self, role_org_ids, role_types, role_mask = _materialize_rows(
        role_rows, user_org_id, org_paths, all_org_ids
    )
    allow_self, allow_org_ids, allow_types, allow_mask = _materialize_rows(
        allow_rows, user_org_id, org_paths, all_org_ids
    )
    deny_self, deny_org_ids, deny_types, deny_mask = _materialize_rows(
        deny_rows, user_org_id, org_paths, all_org_ids
    )
    include_self = (role_self or allow_self) and not deny_self
    effective_org_ids = (role_org_ids | allow_org_ids) - deny_org_ids
    return (
        include_self,
        effective_org_ids,
        role_types | allow_types | deny_types,
        {**role_mask, **allow_mask, **deny_mask},
    )


async def resolve_data_scope(
    db: AsyncSession,
    principal: Principal,
    resource_code: str,
) -> dict[str, Any]:
    # Principal is built from the same permission snapshot used for the
    # request. Reuse its effective role ids instead of repeating role,
    # inheritance, and enabled-role queries on every data-scope calculation.
    role_ids = set(principal.role_ids)
    role_scopes: list[IAMRoleDataScope] = []
    if role_ids:
        role_scopes = list(
            (
                await db.execute(
                    select(IAMRoleDataScope)
                    .where(
                        IAMRoleDataScope.tenant_id == principal.tenant_id,
                        IAMRoleDataScope.role_id.in_(role_ids),
                        IAMRoleDataScope.resource_code.in_(
                            ("*", resource_code)
                        ),
                        IAMRoleDataScope.deleted_at.is_(None),
                    )
                    .order_by(IAMRoleDataScope.id.asc())
                )
            ).scalars().all()
        )

    now = func.now()
    user_scopes = list(
        (
            await db.execute(
                select(IAMUserDataScope).where(
                    IAMUserDataScope.tenant_id == principal.tenant_id,
                    IAMUserDataScope.user_id == principal.user_id,
                    IAMUserDataScope.resource_code.in_(("*", resource_code)),
                    IAMUserDataScope.effective_from <= now,
                    or_(
                        IAMUserDataScope.effective_to.is_(None),
                        IAMUserDataScope.effective_to > now,
                    ),
                    IAMUserDataScope.deleted_at.is_(None),
                ).order_by(IAMUserDataScope.id.asc())
            )
        ).scalars().all()
    )
    effective_role_scopes = _per_role_effective_scopes(
        role_scopes, resource_code
    )
    allow_user_scopes = _overridden_rows(
        [row for row in user_scopes if row.effect == "allow"],
        resource_code,
    )
    deny_user_scopes = _overridden_rows(
        [row for row in user_scopes if row.effect == "deny"],
        resource_code,
    )

    org_rows = (
        await db.execute(
            select(IAMOrg.id, IAMOrg.path).where(
                IAMOrg.tenant_id == principal.tenant_id,
                IAMOrg.status == "enabled",
                IAMOrg.deleted_at.is_(None),
            )
        )
    ).all()
    org_paths = {int(org_id): str(path) for org_id, path in org_rows}
    all_org_ids = set(org_paths)

    is_super = principal.is_platform_admin or principal.has_permission("*")
    user_org_id = principal.primary_org_id
    if user_org_id is None:
        user_org_id = await primary_org_id(
            db, principal.user_id, principal.tenant_id
        )
    configured = bool(effective_role_scopes or user_scopes)
    (
        include_self,
        effective_org_ids,
        source_types,
        field_mask,
    ) = _combine_scope_rows(
        effective_role_scopes,
        allow_user_scopes,
        deny_user_scopes,
        user_org_id,
        org_paths,
        all_org_ids,
    )

    if is_super:
        include_self = True
        effective_org_ids = set(all_org_ids)
        scope_type = "all"
        field_mask = {}
    elif not configured:
        include_self = True
        scope_type = "self"
    else:
        scope_type = _summarize_scope_type(
            include_self,
            effective_org_ids,
            all_org_ids,
            source_types,
            user_org_id,
        )

    user_only = include_self and not effective_org_ids
    return {
        "tenant_id": principal.tenant_id,
        "user_id": principal.user_id,
        "resource_code": resource_code,
        "scope_type": scope_type,
        "user_only": user_only,
        "include_self": include_self,
        "configured": configured or is_super,
        "has_scope": bool(include_self or effective_org_ids),
        "primary_org_id": user_org_id,
        "org_ids": sorted(int(value) for value in effective_org_ids),
        "field_mask": field_mask,
        "effective_role_ids": sorted(role_ids),
    }


def user_scope_filter(scope: dict[str, Any], tenant_model, user_model):
    from sqlalchemy import exists

    org_ids = scope.get("org_ids") or []
    predicates = []
    if scope.get("include_self"):
        predicates.append(user_model.id == int(scope.get("user_id") or 0))
    if org_ids:
        predicates.append(
            or_(
                tenant_model.primary_org_id.in_(org_ids),
                exists(
                    select(IAMUserOrg.id).where(
                        IAMUserOrg.tenant_id == scope["tenant_id"],
                        IAMUserOrg.user_id == user_model.id,
                        IAMUserOrg.org_id.in_(org_ids),
                        IAMUserOrg.deleted_at.is_(None),
                    )
                ),
            )
        )
    return or_(*predicates) if predicates else user_model.id == 0


def _object_decisions(
    grants: list[Any],
) -> dict[tuple[str, str], str]:
    decisions: dict[tuple[str, str], str] = {}
    for grant in grants:
        key = (str(grant.object_id), str(grant.action_code))
        if grant.effect == "deny":
            decisions[key] = "deny"
        elif decisions.get(key) != "deny":
            decisions[key] = "allow"
    return decisions


async def resolve_object_permissions(
    db: AsyncSession,
    principal: Principal,
    resource_code: str,
    checks: list[dict[str, str]],
) -> dict[str, Any]:
    row_scope = await resolve_data_scope(db, principal, resource_code)
    normalized: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in checks:
        key = (item["object_id"], item["action_code"])
        if key in seen:
            continue
        seen.add(key)
        normalized.append(
            {"object_id": key[0], "action_code": key[1]}
        )

    decisions: dict[tuple[str, str], str] = {}
    if not (
        principal.is_platform_admin or principal.has_permission("*")
    ):
        object_ids = {item["object_id"] for item in normalized}
        action_codes = {item["action_code"] for item in normalized}
        role_ids = [
            int(value)
            for value in row_scope.get("effective_role_ids", [])
        ]
        subject_conditions = [
            and_(
                IAMObjectGrant.subject_type == "user",
                IAMObjectGrant.subject_id == principal.user_id,
            )
        ]
        if role_ids:
            subject_conditions.append(
                and_(
                    IAMObjectGrant.subject_type == "role",
                    IAMObjectGrant.subject_id.in_(role_ids),
                )
            )
        grants = list(
            (
                await db.execute(
                    select(IAMObjectGrant).where(
                        IAMObjectGrant.tenant_id == principal.tenant_id,
                        IAMObjectGrant.resource_code == resource_code,
                        IAMObjectGrant.object_id.in_(object_ids),
                        IAMObjectGrant.action_code.in_(action_codes),
                        IAMObjectGrant.effective_from <= func.now(),
                        or_(
                            IAMObjectGrant.effective_to.is_(None),
                            IAMObjectGrant.effective_to > func.now(),
                        ),
                        IAMObjectGrant.deleted_at.is_(None),
                        or_(*subject_conditions),
                    )
                )
            ).scalars().all()
        )
        decisions = _object_decisions(grants)

    items = [
        {
            **item,
            "decision": decisions.get(
                (item["object_id"], item["action_code"]), "inherit"
            ),
        }
        for item in normalized
    ]
    return {"row_scope": row_scope, "items": items}
