"""Unified approval center and organization-join request APIs."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.dependencies import get_principal, require_permission
from app.iam.models import (
    IAMAccountUpgradeRequest,
    IAMOrg,
    IAMOrgJoinRequest,
    IAMPermission,
    IAMRole,
    IAMRolePermission,
    IAMTenant,
    IAMTenantJoinRequest,
    IAMUser,
    IAMUserOrg,
    IAMUserRole,
    IAMUserTenant,
)
from app.iam.service import Principal, get_membership, write_audit
from app.services.flow_service import (
    FlowServiceError,
    act_on_flow_task,
    list_flow_instances,
    list_flow_tasks,
    list_flow_templates,
)
from app.services.notifications import now_ms, upsert_notification

router = APIRouter(prefix="/api/v1/approval-center", tags=["Approval Center"])


class OrgJoinRequestCreate(BaseModel):
    org_id: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=500)


class OrgJoinDecision(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)


class TenantJoinRequestCreate(BaseModel):
    tenant_id: int | None = Field(default=None, gt=0)
    tenant_code: str | None = Field(
        default=None, min_length=2, max_length=32
    )
    reason: str | None = Field(default=None, max_length=500)


class TenantJoinDecision(BaseModel):
    approved: bool
    comment: str | None = Field(default=None, max_length=500)


class FlowTaskAction(BaseModel):
    action: Literal["approve", "reject", "transfer"]
    comment: str | None = Field(default=None, max_length=500)
    transfer_to: str | None = Field(default=None, max_length=128)


def _status_label(value: str | None) -> str:
    return {
        "pending": "待处理",
        "approved": "已通过",
        "rejected": "已驳回",
        "running": "进行中",
        "cancelled": "已取消",
        "transferred": "已转办",
    }.get(str(value or ""), str(value or "-"))


async def _org_join_approvers(
    db: AsyncSession, tenant_id: int, exclude_user_id: int
) -> list[IAMUser]:
    rows = (
        await db.execute(
            select(IAMUser)
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .join(IAMUserRole, IAMUserRole.user_id == IAMUser.id)
            .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
            .join(
                IAMRolePermission,
                IAMRolePermission.role_id == IAMRole.id,
            )
            .join(
                IAMPermission,
                IAMPermission.id == IAMRolePermission.permission_id,
            )
            .where(
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
                IAMUser.id != exclude_user_id,
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.tenant_id == tenant_id,
                IAMRole.status == "enabled",
                IAMRole.deleted_at.is_(None),
                IAMRolePermission.tenant_id == tenant_id,
                IAMRolePermission.effect == "allow",
                IAMRolePermission.deleted_at.is_(None),
                IAMPermission.status == "enabled",
                IAMPermission.deleted_at.is_(None),
                IAMPermission.code.in_(
                    ("iam:org:join:approve", "iam:org:manage", "*")
                ),
            )
            .order_by(IAMUser.id.asc())
        )
    ).scalars().unique().all()
    return list(rows)


async def _org_join_view(
    db: AsyncSession, row: IAMOrgJoinRequest
) -> dict[str, Any]:
    user = await db.get(IAMUser, row.user_id)
    org = await db.get(IAMOrg, row.org_id)
    approver = (
        await db.get(IAMUser, row.assigned_approver_user_id)
        if row.assigned_approver_user_id
        else None
    )
    decider = await db.get(IAMUser, row.decided_by) if row.decided_by else None
    return {
        "id": int(row.id),
        "kind": "org_join",
        "tenant_id": int(row.tenant_id),
        "user_id": int(row.user_id),
        "username": user.username if user else None,
        "display_name": user.display_name if user else None,
        "org_id": int(row.org_id),
        "org_name": org.name if org else None,
        "org_code": org.code if org else None,
        "status": row.status,
        "assigned_approver_user_id": (
            int(row.assigned_approver_user_id)
            if row.assigned_approver_user_id
            else None
        ),
        "assigned_approver_name": (
            approver.display_name or approver.username if approver else None
        ),
        "decided_by_name": (
            decider.display_name or decider.username if decider else None
        ),
        "reason": row.reason,
        "decision_comment": row.decision_comment,
        "requested_at": row.requested_at,
        "decided_at": row.decided_at,
    }


@router.get("/organizations")
async def my_organizations(
    principal: Principal = Depends(
        require_permission("iam:org:join:read")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    joined_rows = (
        await db.execute(
            select(IAMUserOrg, IAMOrg)
            .join(IAMOrg, IAMOrg.id == IAMUserOrg.org_id)
            .where(
                IAMUserOrg.tenant_id == principal.tenant_id,
                IAMUserOrg.user_id == principal.user_id,
                IAMUserOrg.deleted_at.is_(None),
                IAMOrg.deleted_at.is_(None),
            )
            .order_by(IAMUserOrg.is_primary.desc(), IAMOrg.path.asc())
        )
    ).all()
    joined_ids = {int(left.org_id) for left, _ in joined_rows}
    pending_rows = (
        await db.execute(
            select(IAMOrgJoinRequest).where(
                IAMOrgJoinRequest.tenant_id == principal.tenant_id,
                IAMOrgJoinRequest.user_id == principal.user_id,
                IAMOrgJoinRequest.status == "pending",
            )
        )
    ).scalars().all()
    pending_by_org = {int(row.org_id): int(row.id) for row in pending_rows}
    org_rows = (
        await db.execute(
            select(IAMOrg).where(
                IAMOrg.tenant_id == principal.tenant_id,
                IAMOrg.status == "enabled",
                IAMOrg.deleted_at.is_(None),
            ).order_by(IAMOrg.path.asc(), IAMOrg.sort_order.asc())
        )
    ).scalars().all()
    requests = (
        await db.execute(
            select(IAMOrgJoinRequest)
            .where(
                IAMOrgJoinRequest.tenant_id == principal.tenant_id,
                IAMOrgJoinRequest.user_id == principal.user_id,
            )
            .order_by(IAMOrgJoinRequest.requested_at.desc())
            .limit(20)
        )
    ).scalars().all()
    return {
        "items": [
            {
                "id": int(org.id),
                "code": org.code,
                "name": org.name,
                "org_type": org.org_type,
                "path": org.path,
                "joined": int(org.id) in joined_ids,
                "pending_request_id": pending_by_org.get(int(org.id)),
            }
            for org in org_rows
        ],
        "joined": [
            {
                "id": int(org.id),
                "code": org.code,
                "name": org.name,
                "org_type": org.org_type,
                "path": org.path,
                "is_primary": bool(link.is_primary),
            }
            for link, org in joined_rows
        ],
        "requests": [await _org_join_view(db, row) for row in requests],
        "can_request": principal.has_permission("iam:org:join:request"),
    }


@router.post("/organizations/requests", status_code=201)
async def create_org_join_request(
    req: OrgJoinRequestCreate,
    principal: Principal = Depends(
        require_permission("iam:org:join:request")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    membership = await get_membership(
        db, principal.user_id, principal.tenant_id
    )
    if membership is None or membership.status != "active":
        raise HTTPException(403, "当前租户成员关系无效")
    org = await db.get(IAMOrg, req.org_id)
    if (
        org is None
        or int(org.tenant_id) != principal.tenant_id
        or org.status != "enabled"
        or org.deleted_at is not None
    ):
        raise HTTPException(404, "组织不存在或已停用")
    existing_link = (
        await db.execute(
            select(IAMUserOrg.id).where(
                IAMUserOrg.tenant_id == principal.tenant_id,
                IAMUserOrg.user_id == principal.user_id,
                IAMUserOrg.org_id == org.id,
                IAMUserOrg.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing_link is not None:
        raise HTTPException(409, "已加入该组织")
    existing_request = (
        await db.execute(
            select(IAMOrgJoinRequest.id).where(
                IAMOrgJoinRequest.tenant_id == principal.tenant_id,
                IAMOrgJoinRequest.user_id == principal.user_id,
                IAMOrgJoinRequest.org_id == org.id,
                IAMOrgJoinRequest.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if existing_request is not None:
        raise HTTPException(409, "该组织已有待审批申请")
    approvers = await _org_join_approvers(
        db, principal.tenant_id, principal.user_id
    )
    if not approvers:
        raise HTTPException(503, "当前租户没有可用审批人")
    approver = secrets.choice(approvers)
    row = IAMOrgJoinRequest(
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        org_id=org.id,
        status="pending",
        assigned_approver_user_id=approver.id,
        reason=req.reason,
    )
    db.add(row)
    await db.flush()
    await write_audit(
        db,
        principal,
        "iam",
        "org_join_request",
        "iam_org_join_request",
        str(row.id),
        after={
            "org_id": int(org.id),
            "assigned_approver_user_id": int(approver.id),
        },
    )
    await db.commit()
    return await _org_join_view(db, row)


@router.post("/items/{kind}/{item_id}/remind")
async def remind_approval_item(
    kind: Literal["account_upgrade", "org_join"],
    item_id: int,
    principal: Principal = Depends(require_permission("portal:approval:read")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if kind == "account_upgrade":
        row = await db.get(IAMAccountUpgradeRequest, item_id)
        if row is None or int(row.tenant_id) != principal.tenant_id:
            raise HTTPException(404, "审批事项不存在")
        title = (
            "员工认证申请待审核"
            if row.requested_membership_type == "employee"
            else "供应商认证申请待审核"
        )
        item_name = title
    else:
        row = await db.get(IAMOrgJoinRequest, item_id)
        if row is None or int(row.tenant_id) != principal.tenant_id:
            raise HTTPException(404, "审批事项不存在")
        org = await db.get(IAMOrg, row.org_id)
        title = f"加入组织申请待审核：{org.name if org else row.org_id}"
        item_name = title

    if int(row.user_id) != principal.user_id:
        raise HTTPException(403, "只能提醒自己发起的申请")
    if row.status != "pending":
        raise HTTPException(409, "该申请已处理，无需再次提醒")
    if not row.assigned_approver_user_id:
        raise HTTPException(409, "该申请暂未分配审批人")
    approver = await db.get(IAMUser, row.assigned_approver_user_id)
    if (
        approver is None
        or approver.status != "active"
        or approver.deleted_at is not None
    ):
        raise HTTPException(409, "当前审批人不可用")

    requester = await db.get(IAMUser, principal.user_id)
    requester_name = (
        requester.display_name or requester.username
        if requester
        else principal.username
    )
    approver_name = approver.display_name or approver.username
    notification_id = f"approval-reminder-{kind}-{int(item_id)}"
    await upsert_notification(
        db,
        principal.tenant_id,
        approver.username,
        {
            "id": notification_id,
            "type": "warning",
            "title": f"审批提醒：{title}",
            "description": (
                f"{requester_name}提醒您尽快处理该申请。"
                "请进入审批中心 → 待我审批完成审核。"
            ),
            "href": "/approval/pending",
            "createdAt": now_ms(),
        },
        reset_state=True,
    )
    await write_audit(
        db,
        principal,
        "approval",
        "approval_reminder_send",
        kind,
        str(item_id),
        after={
            "assigned_approver_user_id": int(approver.id),
            "approver_name": approver_name,
        },
    )
    await db.commit()
    return {
        "ok": True,
        "approver_name": approver_name,
        "message": f"已提醒审批人 {approver_name}",
    }


@router.post("/organizations/requests/{request_id}/decision")
async def decide_org_join_request(
    request_id: int,
    req: OrgJoinDecision,
    principal: Principal = Depends(
        require_permission("iam:org:join:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(IAMOrgJoinRequest, request_id)
    if (
        row is None
        or int(row.tenant_id) != principal.tenant_id
        or row.status != "pending"
    ):
        raise HTTPException(404, "待审批申请不存在")
    if int(row.user_id) == principal.user_id:
        raise HTTPException(400, "不能审批自己的申请")
    now = datetime.now(timezone.utc)
    row.status = "approved" if req.approved else "rejected"
    row.decided_by = principal.user_id
    row.decided_at = now
    row.decision_comment = req.comment
    row.updated_at = now
    if req.approved:
        membership = await get_membership(
            db, int(row.user_id), int(row.tenant_id)
        )
        org = await db.get(IAMOrg, row.org_id)
        if membership is None or org is None or org.deleted_at is not None:
            raise HTTPException(409, "申请人或组织状态已变化")
        links = (
            await db.execute(
                select(IAMUserOrg)
                .where(
                    IAMUserOrg.tenant_id == row.tenant_id,
                    IAMUserOrg.user_id == row.user_id,
                    IAMUserOrg.org_id == row.org_id,
                )
                .order_by(IAMUserOrg.id.desc())
            )
        ).scalars().all()
        link = next(
            (item for item in links if item.deleted_at is None),
            links[0] if links else None,
        )
        make_primary = membership.primary_org_id is None
        if link is None:
            db.add(
                IAMUserOrg(
                    tenant_id=row.tenant_id,
                    user_id=row.user_id,
                    org_id=row.org_id,
                    is_primary=make_primary,
                    created_by=principal.user_id,
                )
            )
        else:
            link.deleted_at = None
            link.is_primary = bool(link.is_primary or make_primary)
        if make_primary:
            membership.primary_org_id = row.org_id
        membership.perm_version = int(membership.perm_version or 0) + 1
        membership.updated_at = now
    await write_audit(
        db,
        principal,
        "iam",
        "org_join_decision",
        "iam_org_join_request",
        str(row.id),
        after={"approved": req.approved, "org_id": int(row.org_id)},
    )
    await db.commit()
    return await _org_join_view(db, row)


async def _tenant_join_approvers(
    db: AsyncSession, tenant_id: int, exclude_user_id: int
) -> list[IAMUser]:
    rows = (
        await db.execute(
            select(IAMUser)
            .join(IAMUserTenant, IAMUserTenant.user_id == IAMUser.id)
            .join(IAMUserRole, IAMUserRole.user_id == IAMUser.id)
            .join(IAMRole, IAMRole.id == IAMUserRole.role_id)
            .join(
                IAMRolePermission,
                IAMRolePermission.role_id == IAMRole.id,
            )
            .join(
                IAMPermission,
                IAMPermission.id == IAMRolePermission.permission_id,
            )
            .where(
                IAMUserTenant.tenant_id == tenant_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMUser.status == "active",
                IAMUser.deleted_at.is_(None),
                IAMUser.id != exclude_user_id,
                IAMUserRole.tenant_id == tenant_id,
                IAMUserRole.status == "active",
                IAMUserRole.deleted_at.is_(None),
                IAMRole.tenant_id == tenant_id,
                IAMRole.status == "enabled",
                IAMRole.deleted_at.is_(None),
                IAMRolePermission.tenant_id == tenant_id,
                IAMRolePermission.effect == "allow",
                IAMRolePermission.deleted_at.is_(None),
                IAMPermission.status == "enabled",
                IAMPermission.deleted_at.is_(None),
                IAMPermission.code.in_(
                    ("iam:tenant:join:approve", "iam:tenant:manage", "*")
                ),
            )
            .order_by(IAMUser.id.asc())
        )
    ).scalars().unique().all()
    return list(rows)


async def _tenant_join_view(
    db: AsyncSession, row: IAMTenantJoinRequest
) -> dict[str, Any]:
    user = await db.get(IAMUser, row.user_id)
    target = await db.get(IAMTenant, row.target_tenant_id)
    source = await db.get(IAMTenant, row.source_tenant_id)
    approver = (
        await db.get(IAMUser, row.assigned_approver_user_id)
        if row.assigned_approver_user_id
        else None
    )
    decider = await db.get(IAMUser, row.decided_by) if row.decided_by else None
    return {
        "id": int(row.id),
        "kind": "tenant_join",
        "source_tenant_id": int(row.source_tenant_id),
        "source_tenant_name": source.name if source else None,
        "target_tenant_id": int(row.target_tenant_id),
        "target_tenant_code": target.code if target else None,
        "target_tenant_name": target.name if target else None,
        "user_id": int(row.user_id),
        "username": user.username if user else None,
        "display_name": user.display_name if user else None,
        "status": row.status,
        "assigned_approver_user_id": (
            int(row.assigned_approver_user_id)
            if row.assigned_approver_user_id
            else None
        ),
        "assigned_approver_name": (
            approver.display_name or approver.username if approver else None
        ),
        "decided_by_name": (
            decider.display_name or decider.username if decider else None
        ),
        "reason": row.reason,
        "decision_comment": row.decision_comment,
        "requested_at": row.requested_at,
        "decided_at": row.decided_at,
    }


@router.get("/tenants")
async def my_tenant_memberships(
    principal: Principal = Depends(
        require_permission("iam:tenant:join:read")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(IAMUserTenant, IAMTenant)
            .join(IAMTenant, IAMTenant.id == IAMUserTenant.tenant_id)
            .where(
                IAMUserTenant.user_id == principal.user_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
                IAMTenant.deleted_at.is_(None),
                IAMTenant.status == "active",
            )
            .order_by(IAMUserTenant.is_default.desc(), IAMTenant.id.asc())
        )
    ).all()
    joined_ids = {int(membership.tenant_id) for membership, _ in rows}
    requests = (
        await db.execute(
            select(IAMTenantJoinRequest)
            .where(IAMTenantJoinRequest.user_id == principal.user_id)
            .order_by(IAMTenantJoinRequest.requested_at.desc())
            .limit(30)
        )
    ).scalars().all()
    pending_by_tenant = {
        int(row.target_tenant_id): int(row.id)
        for row in requests
        if row.status == "pending"
    }
    tenant_rows = (
        await db.execute(
            select(IAMTenant)
            .where(
                IAMTenant.deleted_at.is_(None),
                IAMTenant.status == "active",
            )
            .order_by(IAMTenant.name.asc(), IAMTenant.id.asc())
        )
    ).scalars().all()
    return {
        "joined": [
            {
                "id": int(tenant.id),
                "code": tenant.code,
                "name": tenant.name,
                "is_default": bool(membership.is_default),
                "membership_type": membership.membership_type,
                "is_current": int(tenant.id) == principal.tenant_id,
            }
            for membership, tenant in rows
        ],
        "items": [
            {
                "id": int(tenant.id),
                "code": tenant.code,
                "name": tenant.name,
                "tenant_type": tenant.tenant_type,
                "joined": int(tenant.id) in joined_ids,
                "pending_request_id": pending_by_tenant.get(int(tenant.id)),
            }
            for tenant in tenant_rows
            if int(tenant.id) not in joined_ids
        ],
        "requests": [await _tenant_join_view(db, row) for row in requests],
        "can_request": principal.has_permission("iam:tenant:join:request"),
    }


@router.post("/tenants/requests", status_code=201)
async def create_tenant_join_request(
    req: TenantJoinRequestCreate,
    principal: Principal = Depends(
        require_permission("iam:tenant:join:request")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    target = None
    if req.tenant_id is not None:
        target = await db.get(IAMTenant, req.tenant_id)
    elif req.tenant_code:
        target = (
            await db.execute(
                select(IAMTenant).where(
                    func.lower(IAMTenant.code) == req.tenant_code.lower(),
                    IAMTenant.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
    if target is None or target.deleted_at is not None or target.status != "active":
        raise HTTPException(404, "目标租户不存在或已停用")
    if int(target.id) == principal.tenant_id:
        raise HTTPException(409, "已经属于当前租户")
    membership = (
        await db.execute(
            select(IAMUserTenant.id).where(
                IAMUserTenant.tenant_id == target.id,
                IAMUserTenant.user_id == principal.user_id,
                IAMUserTenant.status == "active",
                IAMUserTenant.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if membership is not None:
        raise HTTPException(409, "已加入该租户")
    pending = (
        await db.execute(
            select(IAMTenantJoinRequest.id).where(
                IAMTenantJoinRequest.user_id == principal.user_id,
                IAMTenantJoinRequest.target_tenant_id == target.id,
                IAMTenantJoinRequest.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if pending is not None:
        raise HTTPException(409, "该租户已有待审批申请")
    approvers = await _tenant_join_approvers(
        db, int(target.id), principal.user_id
    )
    if not approvers:
        raise HTTPException(503, "目标租户没有可用审批人")
    approver = secrets.choice(approvers)
    row = IAMTenantJoinRequest(
        source_tenant_id=principal.tenant_id,
        target_tenant_id=target.id,
        user_id=principal.user_id,
        status="pending",
        assigned_approver_user_id=approver.id,
        reason=req.reason,
    )
    db.add(row)
    await db.flush()
    await write_audit(
        db,
        principal,
        "iam",
        "tenant_join_request",
        "iam_tenant_join_request",
        str(row.id),
        after={
            "target_tenant_id": int(target.id),
            "assigned_approver_user_id": int(approver.id),
        },
    )
    await db.commit()
    return await _tenant_join_view(db, row)


@router.post("/tenants/requests/{request_id}/decision")
async def decide_tenant_join_request(
    request_id: int,
    req: TenantJoinDecision,
    principal: Principal = Depends(
        require_permission("iam:tenant:join:approve")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(IAMTenantJoinRequest, request_id)
    if (
        row is None
        or int(row.target_tenant_id) != principal.tenant_id
        or row.status != "pending"
    ):
        raise HTTPException(404, "待审批申请不存在")
    if int(row.user_id) == principal.user_id:
        raise HTTPException(400, "不能审批自己的申请")
    now = datetime.now(timezone.utc)
    row.status = "approved" if req.approved else "rejected"
    row.decided_by = principal.user_id
    row.decided_at = now
    row.decision_comment = req.comment
    row.updated_at = now
    if req.approved:
        user = await db.get(IAMUser, row.user_id)
        target = await db.get(IAMTenant, row.target_tenant_id)
        if (
            user is None
            or user.deleted_at is not None
            or user.status != "active"
            or target is None
            or target.deleted_at is not None
        ):
            raise HTTPException(409, "申请账号或租户状态已变化")
        existing = (
            await db.execute(
                select(IAMUserTenant).where(
                    IAMUserTenant.user_id == row.user_id,
                    IAMUserTenant.tenant_id == row.target_tenant_id,
                )
            )
        ).scalars().all()
        membership = next(
            (item for item in existing if item.deleted_at is None), None
        )
        if membership is None:
            membership = IAMUserTenant(
                tenant_id=row.target_tenant_id,
                user_id=row.user_id,
                membership_type="employee",
                is_default=False,
                perm_version=1,
                status="active",
                source="manual",
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            db.add(membership)
            await db.flush()
        else:
            membership.status = "active"
            membership.deleted_at = None
            membership.updated_at = now
        role = (
            await db.execute(
                select(IAMRole).where(
                    IAMRole.tenant_id == row.target_tenant_id,
                    IAMRole.role_code == "employee",
                    IAMRole.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if role is not None:
            assignment = (
                await db.execute(
                    select(IAMUserRole).where(
                        IAMUserRole.tenant_id == row.target_tenant_id,
                        IAMUserRole.user_id == row.user_id,
                        IAMUserRole.role_id == role.id,
                    )
                )
            ).scalars().all()
            active_assignment = next(
                (item for item in assignment if item.deleted_at is None), None
            )
            if active_assignment is None:
                db.add(
                    IAMUserRole(
                        tenant_id=row.target_tenant_id,
                        user_id=row.user_id,
                        role_id=role.id,
                        grant_source="workflow",
                        status="active",
                        granted_by=principal.user_id,
                    )
                )
    await write_audit(
        db,
        principal,
        "iam",
        "tenant_join_decision",
        "iam_tenant_join_request",
        str(row.id),
        after={
            "approved": req.approved,
            "target_tenant_id": int(row.target_tenant_id),
        },
    )
    await db.commit()
    return await _tenant_join_view(db, row)


async def _account_items(
    db: AsyncSession,
    principal: Principal,
    tab: str,
) -> list[dict[str, Any]]:
    filters = [IAMAccountUpgradeRequest.tenant_id == principal.tenant_id]
    if tab == "pending":
        if not (
            "admin" in principal.role_codes
            or principal.has_permission("iam:account-upgrade:approve")
        ):
            return []
        filters.append(IAMAccountUpgradeRequest.status == "pending")
    elif tab == "initiated":
        filters.append(IAMAccountUpgradeRequest.user_id == principal.user_id)
    else:
        filters.extend(
            [
                IAMAccountUpgradeRequest.decided_by == principal.user_id,
                IAMAccountUpgradeRequest.status.in_(("approved", "rejected")),
            ]
        )
    rows = (
        await db.execute(
            select(IAMAccountUpgradeRequest)
            .where(*filters)
            .order_by(IAMAccountUpgradeRequest.requested_at.desc())
            .limit(200)
        )
    ).scalars().all()
    output = []
    for row in rows:
        applicant = await db.get(IAMUser, row.user_id)
        approver = (
            await db.get(IAMUser, row.assigned_approver_user_id)
            if row.assigned_approver_user_id
            else None
        )
        decider = await db.get(IAMUser, row.decided_by) if row.decided_by else None
        is_proxy = bool(
            row.decided_by
            and row.assigned_approver_user_id
            and int(row.decided_by) != int(row.assigned_approver_user_id)
        )
        output.append(
            {
                "key": f"account_upgrade:{int(row.id)}",
                "kind": "account_upgrade",
                "id": int(row.id),
                "title": "账户认证申请",
                "applicant_user_id": int(row.user_id),
                "applicant_name": (
                    applicant.display_name or applicant.username
                    if applicant
                    else None
                ),
                "approver_name": (
                    approver.display_name or approver.username
                    if approver
                    else None
                ),
                "decided_by_name": (
                    decider.display_name or decider.username
                    if decider
                    else None
                ),
                "is_proxy": is_proxy,
                "status": row.status,
                "requested_membership_type": row.requested_membership_type,
                "summary": (
                    "员工认证"
                    if row.requested_membership_type == "employee"
                    else "供应商认证"
                ),
                "reason": row.reason,
                "requested_at": row.requested_at,
                "can_remind": bool(
                    tab == "initiated"
                    and row.status == "pending"
                    and row.assigned_approver_user_id
                ),
                "can_decide": (
                    tab == "pending"
                    and (
                        "admin" in principal.role_codes
                        or principal.has_permission(
                            "iam:account-upgrade:approve"
                        )
                    )
                ),
            }
        )
    return output


async def _org_join_items(
    db: AsyncSession,
    principal: Principal,
    tab: str,
) -> list[dict[str, Any]]:
    filters = [IAMOrgJoinRequest.tenant_id == principal.tenant_id]
    if tab == "pending":
        if not (
            "admin" in principal.role_codes
            or principal.has_permission("iam:org:join:approve")
        ):
            return []
        filters.append(IAMOrgJoinRequest.status == "pending")
    elif tab == "initiated":
        filters.append(IAMOrgJoinRequest.user_id == principal.user_id)
    else:
        filters.extend(
            [
                IAMOrgJoinRequest.decided_by == principal.user_id,
                IAMOrgJoinRequest.status.in_(("approved", "rejected")),
            ]
        )
    rows = (
        await db.execute(
            select(IAMOrgJoinRequest)
            .where(*filters)
            .order_by(IAMOrgJoinRequest.requested_at.desc())
            .limit(200)
        )
    ).scalars().all()
    output = []
    for row in rows:
        view = await _org_join_view(db, row)
        output.append(
            {
                "key": f"org_join:{int(row.id)}",
                "kind": "org_join",
                "id": int(row.id),
                "title": f"申请加入 {view['org_name'] or view['org_code']}",
                "applicant_user_id": view["user_id"],
                "applicant_name": view["display_name"] or view["username"],
                "approver_name": view["assigned_approver_name"],
                "status": row.status,
                "summary": view["org_name"],
                "reason": row.reason,
                "requested_at": row.requested_at,
                "can_remind": bool(
                    tab == "initiated"
                    and row.status == "pending"
                    and view["assigned_approver_user_id"]
                ),
                "can_decide": (
                    tab == "pending"
                    and (
                        "admin" in principal.role_codes
                        or principal.has_permission("iam:org:join:approve")
                    )
                ),
            }
        )
    return output


async def _tenant_join_items(
    db: AsyncSession,
    principal: Principal,
    tab: str,
) -> list[dict[str, Any]]:
    can_approve = (
        "admin" in principal.role_codes
        or principal.has_permission("iam:tenant:join:approve")
    )
    filters: list[Any] = []
    if tab == "pending":
        if not can_approve:
            return []
        filters.extend(
            [
                IAMTenantJoinRequest.target_tenant_id == principal.tenant_id,
                IAMTenantJoinRequest.status == "pending",
            ]
        )
    elif tab == "initiated":
        filters.append(IAMTenantJoinRequest.user_id == principal.user_id)
    else:
        filters.extend(
            [
                IAMTenantJoinRequest.target_tenant_id == principal.tenant_id,
                IAMTenantJoinRequest.decided_by == principal.user_id,
                IAMTenantJoinRequest.status.in_(("approved", "rejected")),
            ]
        )
    rows = (
        await db.execute(
            select(IAMTenantJoinRequest)
            .where(*filters)
            .order_by(IAMTenantJoinRequest.requested_at.desc())
            .limit(200)
        )
    ).scalars().all()
    output = []
    for row in rows:
        view = await _tenant_join_view(db, row)
        output.append(
            {
                "key": f"tenant_join:{int(row.id)}",
                "kind": "tenant_join",
                "id": int(row.id),
                "title": f"申请加入租户 {view['target_tenant_name'] or view['target_tenant_code']}",
                "applicant_user_id": view["user_id"],
                "applicant_name": view["display_name"] or view["username"],
                "approver_name": view["assigned_approver_name"],
                "status": row.status,
                "summary": view["target_tenant_name"],
                "reason": row.reason,
                "requested_at": row.requested_at,
                "can_decide": tab == "pending" and can_approve,
            }
        )
    return output


def _flow_task_item(task: dict[str, Any], can_decide: bool) -> dict[str, Any]:
    is_permission_import = task.get("template_code") == "permission"
    return {
        "key": f"{'permission_import' if is_permission_import else 'flow'}:{task.get('id')}",
        "kind": "permission_import" if is_permission_import else "flow",
        "id": task.get("id"),
        "task_id": task.get("id"),
        "instance_id": task.get("instance_id"),
        "title": task.get("title") or "审批任务",
        "applicant_user_id": task.get("applicant_id"),
        "applicant_name": task.get("applicant_name"),
        "status": task.get("status") or task.get("instance_status"),
        "summary": task.get("template_code"),
        "requested_at": task.get("created_at"),
        "can_decide": can_decide,
    }


def _flow_instance_item(instance: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": f"flow_instance:{instance.get('id')}",
        "kind": "flow_instance",
        "id": instance.get("id"),
        "instance_id": instance.get("id"),
        "title": instance.get("title") or "审批流程",
        "applicant_user_id": instance.get("applicant_id"),
        "applicant_name": instance.get("applicant_name"),
        "status": instance.get("status"),
        "summary": instance.get("template_code"),
        "requested_at": instance.get("started_at"),
        "can_decide": False,
    }


@router.get("/items")
async def approval_items(
    tab: Literal[
        "pending", "initiated", "completed", "cc", "config"
    ] = Query("pending"),
    principal: Principal = Depends(
        require_permission("portal:approval:read")
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if tab == "config":
        if "admin" not in principal.role_codes:
            raise HTTPException(403, "仅 admin 可查看流程配置")
        try:
            templates = await list_flow_templates()
            warning = None
        except FlowServiceError as exc:
            templates = []
            warning = str(exc)
        return {
            "tab": tab,
            "items": [],
            "total": 0,
            "templates": templates,
            "warning": warning,
        }
    if tab == "cc":
        return {
            "tab": tab,
            "items": [],
            "total": 0,
            "notice": "抄送能力保留，当前未启用抄送规则。",
        }

    items = await _account_items(db, principal, tab)
    items.extend(await _org_join_items(db, principal, tab))
    items.extend(await _tenant_join_items(db, principal, tab))
    warnings: list[str] = []
    can_approve_flow = (
        "admin" in principal.role_codes
        or principal.has_permission("iam:permission:assign")
    )
    try:
        if tab == "pending":
            if can_approve_flow:
                tasks = await list_flow_tasks(status_filter="pending")
                items.extend(_flow_task_item(task, True) for task in tasks)
        elif tab == "initiated":
            instances = await list_flow_instances(
                applicant_id=principal.user_id
            )
            items.extend(_flow_instance_item(row) for row in instances)
        elif can_approve_flow:
            tasks = await list_flow_tasks(
                actor_id=principal.user_id,
                status_filter=None,
            )
            items.extend(
                _flow_task_item(task, False)
                for task in tasks
                if task.get("status") in {"approved", "rejected", "transferred"}
            )
    except FlowServiceError as exc:
        warnings.append(str(exc))
    items.sort(
        key=lambda item: str(item.get("requested_at") or ""),
        reverse=True,
    )
    return {
        "tab": tab,
        "items": items,
        "total": len(items),
        "warnings": warnings,
    }


@router.post("/flow/tasks/{task_id}/actions")
async def approval_flow_action(
    task_id: str,
    req: FlowTaskAction,
    principal: Principal = Depends(
        require_permission("portal:approval:read")
    ),
) -> dict[str, Any]:
    if not (
        "admin" in principal.role_codes
        or principal.has_permission("iam:permission:assign")
    ):
        raise HTTPException(403, "没有流程审批权限")
    if req.action == "transfer":
        raise HTTPException(501, "转办能力暂未开放")
    try:
        return await act_on_flow_task(
            task_id,
            principal,
            action=req.action,
            comment=req.comment,
            override=True,
        )
    except FlowServiceError as exc:
        raise HTTPException(502, str(exc)) from exc
