"""Personal-setting HR employee confirmation and detail endpoints."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.iam.models import IAMTenant
from app.iam.dependencies import get_principal, require_permission
from app.iam.security_center import upsert_security_case
from app.iam.service import Principal, write_audit
from app.models.employee_binding import (
    EmployeeBinding,
    EmployeeProfileConfirmationHistory,
)
from app.models.user import User
from app.security import get_current_user
from app.services.employee_refresh import refresh_employee_binding
from app.services.hr_attendance import (
    EmployeeMatchError,
    HRAttendanceAPIError,
    api_configured,
    confirm_employee_by_name,
    employee_query_token,
    normalize_real_name,
    resolve_company_id,
)

logger = logging.getLogger("portal-api.employee-binding")

router = APIRouter(prefix="/employee-binding", tags=["employee-binding"])


class EmployeeConfirmRequest(BaseModel):
    real_name: str = Field(min_length=1, max_length=100)


def _employee_summary(binding: EmployeeBinding) -> dict:
    return {
        "real_name": binding.real_name,
        "department_name": binding.department_name,
        "job_title": binding.job_title,
    }


def _employee_audit_snapshot(binding: EmployeeBinding) -> dict:
    details = binding.details if isinstance(binding.details, dict) else {}
    return {
        "company_id": binding.company_id,
        "employee_id": binding.employee_id,
        "attendance_employee_id": details.get("attendance_employee_id"),
        "employee_no": binding.employee_no,
        "real_name": binding.real_name,
        "department_name": binding.department_name,
        "job_title": binding.job_title,
        "employee_status": details.get("status"),
        "attendance_group_id": details.get("attendance_group_id"),
        "shift_id": details.get("shift_id"),
        "open_id_app_id": details.get("open_id_app_id"),
        "open_id_configured": bool(details.get("open_id")),
    }


def _history_values(
    binding: EmployeeBinding,
    *,
    now: datetime,
) -> dict:
    details = binding.details if isinstance(binding.details, dict) else {}
    return {
        "tenant_id": int(binding.tenant_id),
        "user_id": int(binding.user_id),
        "company_id": binding.company_id,
        "employee_id": binding.employee_id,
        "attendance_employee_id": details.get("attendance_employee_id"),
        "real_name": binding.real_name,
        "real_name_normalized": binding.real_name_normalized,
        "first_confirmed_at": now,
        "last_confirmed_at": now,
        "unbound_at": None,
        "updated_at": now,
    }


async def _record_confirmed_history(
    db: AsyncSession,
    binding: EmployeeBinding,
) -> None:
    now = datetime.now(timezone.utc)
    details = binding.details if isinstance(binding.details, dict) else {}
    statement = (
        insert(EmployeeProfileConfirmationHistory)
        .values(**_history_values(binding, now=now))
        .on_conflict_do_update(
            constraint="uq_employee_profile_history_tenant_user_employee",
            set_={
                "company_id": binding.company_id,
                "attendance_employee_id": details.get("attendance_employee_id"),
                "real_name": binding.real_name,
                "real_name_normalized": binding.real_name_normalized,
                "last_confirmed_at": now,
                "unbound_at": None,
                "updated_at": now,
            },
        )
    )
    await db.execute(statement)


async def _reject_identity_violation(
    db: AsyncSession,
    *,
    principal: Principal,
    current_user: User,
    attempted_name: str,
    flow: str,
    confirmed: list[dict] | None = None,
    existing: EmployeeBinding | None = None,
) -> None:
    await upsert_security_case(
        db,
        tenant_id=principal.tenant_id,
        case_type="employee_profile_identity_violation",
        target_type="user",
        target_id=str(principal.user_id),
        target_label=current_user.display_name or current_user.username,
        reason=(
            "违规获取他人员工档案资料："
            f"尝试确认员工「{attempted_name}」"
        ),
        severity="critical",
        metadata={
            "flow": flow,
            "portal_user_id": int(principal.user_id),
            "portal_legacy_user_id": int(current_user.id),
            "attempted_real_name": attempted_name,
            "attempted_real_name_normalized": normalize_real_name(
                attempted_name
            ),
            "current_binding": (
                {
                    "company_id": existing.company_id,
                    "employee_id": existing.employee_id,
                    "real_name": existing.real_name,
                }
                if existing is not None
                else None
            ),
            "confirmed_history": confirmed or [],
        },
    )
    await db.commit()
    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "检测到更换绑定其他人员的员工档案资料，属于违规操作；"
        "已记录安全事件并拒绝本次确认",
    )


async def _binding_for_current_user(
    db: AsyncSession,
    *,
    tenant_id: int,
    user_id: int,
) -> EmployeeBinding | None:
    return (
        await db.execute(
            select(EmployeeBinding).where(
                EmployeeBinding.tenant_id == tenant_id,
                EmployeeBinding.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


async def _company_id_for_principal(
    db: AsyncSession,
    principal: Principal,
) -> str | None:
    tenant_name = (
        await db.execute(
            select(IAMTenant.name).where(IAMTenant.id == principal.tenant_id)
        )
    ).scalar_one_or_none()
    return resolve_company_id(principal.tenant_code, tenant_name)


@router.get("/me")
async def employee_binding_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
) -> dict:
    company_id = await _company_id_for_principal(db, principal)
    binding = await _binding_for_current_user(
        db,
        tenant_id=principal.tenant_id,
        user_id=current_user.id,
    )
    return {
        "configured": api_configured(),
        "supported": bool(company_id),
        "bound": binding is not None,
        "company_id": company_id,
        "employee": _employee_summary(binding) if binding else None,
        "bound_at": binding.bound_at if binding else None,
    }


@router.post(
    "/me/confirm",
    summary="确认员工档案资料",
    description=(
        "需要权限 portal:employee-profile:confirm。系统先按真实姓名查询当前公司"
        "在职员工，再使用 EMPLOYEE_QUERY_TOKEN 查询员工详情并保存档案资料快照。"
    ),
)
async def confirm_employee_information(
    req: EmployeeConfirmRequest,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
    _: object = Depends(
        require_permission("portal:employee-profile:confirm")
    ),
) -> dict:
    if principal.membership_type != "employee":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "仅当前公司的员工账号可确认员工档案资料",
        )

    company_id = await _company_id_for_principal(db, principal)
    if not company_id:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "当前公司尚未接入人事系统",
        )

    existing = await _binding_for_current_user(
        db,
        tenant_id=principal.tenant_id,
        user_id=current_user.id,
    )
    if existing is not None:
        if normalize_real_name(req.real_name) != existing.real_name_normalized:
            await _reject_identity_violation(
                db,
                principal=principal,
                current_user=current_user,
                attempted_name=req.real_name,
                flow="change_while_bound",
                existing=existing,
            )
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "员工档案资料已确认；如需更换，请先解除当前绑定",
        )

    try:
        employee = await confirm_employee_by_name(
            company_id=company_id,
            real_name=req.real_name,
            authorization=authorization,
        )
    except EmployeeMatchError as exc:
        if exc.code in {"not_found"}:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
        if exc.code in {"company_mismatch"}:
            raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
        if exc.code in {"invalid_name"}:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
        if exc.code in {"invalid_response"}:
            logger.error("invalid employee response from HR API: %s", exc)
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "人事系统返回的员工档案资料不完整，请联系管理员",
            ) from exc
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except HRAttendanceAPIError as exc:
        logger.warning(
            "HR employee lookup failed: upstream_status=%s detail=%s",
            exc.status_code,
            str(exc)[:300],
        )
        if exc.status_code == status.HTTP_403_FORBIDDEN:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "当前账号没有人事系统的员工查询权限，请联系管理员核对"
                "人事入口权限、员工查询权限及公司数据范围",
            ) from exc
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            raise HTTPException(
                status.HTTP_502_BAD_GATEWAY,
                "人事系统未接受当前门户登录身份，请联系管理员检查 JWT/RBAC 接入",
            ) from exc
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "暂时无法连接人事系统，请稍后重试",
        ) from exc

    history_rows = list(
        (
            await db.execute(
                select(EmployeeProfileConfirmationHistory).where(
                    EmployeeProfileConfirmationHistory.tenant_id
                    == principal.tenant_id,
                    EmployeeProfileConfirmationHistory.user_id
                    == current_user.id,
                )
            )
        ).scalars().all()
    )
    if history_rows and not any(
        row.company_id == company_id
        and (
            row.employee_id == employee.employee_id
            or row.real_name_normalized == employee.real_name_normalized
        )
        for row in history_rows
    ):
        await _reject_identity_violation(
            db,
            principal=principal,
            current_user=current_user,
            attempted_name=req.real_name,
            flow="rebind_different_employee",
            confirmed=[
                {
                    "company_id": row.company_id,
                    "employee_id": row.employee_id,
                    "real_name": row.real_name,
                }
                for row in history_rows
            ],
        )

    duplicate_name = (
        await db.execute(
            select(EmployeeBinding.id)
            .where(
                EmployeeBinding.tenant_id == principal.tenant_id,
                EmployeeBinding.real_name_normalized
                == employee.real_name_normalized,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if duplicate_name is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "该姓名已在当前公司绑定其他门户账号",
        )

    duplicate_employee = (
        await db.execute(
            select(EmployeeBinding.id)
            .where(
                EmployeeBinding.tenant_id == principal.tenant_id,
                EmployeeBinding.company_id == company_id,
                EmployeeBinding.employee_id == employee.employee_id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if duplicate_employee is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "该员工档案已在当前公司绑定其他门户账号",
        )

    binding = EmployeeBinding(
        tenant_id=principal.tenant_id,
        user_id=current_user.id,
        company_id=company_id,
        employee_id=employee.employee_id,
        employee_no=employee.employee_no,
        real_name=employee.real_name,
        real_name_normalized=employee.real_name_normalized,
        department_name=employee.department_name,
        job_title=employee.job_title,
        details=employee.details,
    )
    db.add(binding)
    try:
        await db.flush()
        await write_audit(
            db,
            principal,
            "portal",
            "employee_profile_confirm",
            "employee_profile_binding",
            str(binding.id),
            after=_employee_audit_snapshot(binding),
        )
        await _record_confirmed_history(db, binding)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "该员工档案资料已被其他门户账号确认，请刷新后重试",
        ) from exc
    await db.refresh(binding)
    return {
        "ok": True,
        "employee": _employee_summary(binding),
    }


@router.get("/me/details")
async def employee_information_details(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
) -> dict:
    binding = await _binding_for_current_user(
        db,
        tenant_id=principal.tenant_id,
        user_id=current_user.id,
    )
    if binding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "员工档案资料尚未确认")
    return {
        "employee": _employee_summary(binding),
        "details": binding.details or {},
        "bound_at": binding.bound_at,
    }


@router.post(
    "/me/refresh",
    summary="刷新已确认员工档案资料",
    description=(
        "使用已保存的人事员工 ID 回查人事系统并更新姓名、部门、岗位及详情快照。"
        "需要权限 portal:employee-profile:confirm；员工详情请求使用"
        "EMPLOYEE_QUERY_TOKEN，不会解除当前员工档案资料绑定。"
    ),
)
async def refresh_employee_information(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
    _: object = Depends(
        require_permission("portal:employee-profile:confirm")
    ),
) -> dict:
    binding = await _binding_for_current_user(
        db,
        tenant_id=principal.tenant_id,
        user_id=current_user.id,
    )
    if binding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "员工档案资料尚未确认")
    before_snapshot = _employee_audit_snapshot(binding)

    async def audit_failure(message: str) -> None:
        await write_audit(
            db,
            principal,
            "portal",
            "employee_profile_refresh",
            "employee_profile_binding",
            str(binding.id),
            before=before_snapshot,
            result="failure",
            error=message[:1000],
        )
        await db.commit()

    try:
        await refresh_employee_binding(
            binding,
            authorization=authorization,
        )
    except EmployeeMatchError as exc:
        await audit_failure(str(exc))
        if exc.code == "inactive":
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "人事系统返回的员工档案资料无法更新",
        ) from exc
    except HRAttendanceAPIError as exc:
        logger.warning(
            "HR employee refresh failed: binding_id=%s upstream_status=%s detail=%s",
            binding.id,
            exc.status_code,
            str(exc)[:300],
        )
        await audit_failure(f"upstream_status={exc.status_code}; {exc}")
        if exc.status_code == status.HTTP_403_FORBIDDEN:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "当前账号没有人事系统的员工查询权限，请联系管理员核对"
                "人事入口权限、员工查询权限及公司数据范围",
            ) from exc
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "人事系统中未找到该员工考勤档案，可能已离职或考勤员工 ID 已变化；"
                "请解绑后重新确认员工档案资料",
            ) from exc
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "暂时无法连接人事系统，请稍后重试",
        ) from exc
    after_snapshot = _employee_audit_snapshot(binding)
    changed_fields = [
        key
        for key, value in after_snapshot.items()
        if before_snapshot.get(key) != value
    ]
    await write_audit(
        db,
        principal,
        "portal",
        "employee_profile_refresh",
        "employee_profile_binding",
        str(binding.id),
        before=before_snapshot,
        after={
            **after_snapshot,
            "changed_fields": changed_fields,
            "refresh_source": (
                "employee_query_token"
                if employee_query_token()
                else "portal_jwt"
            ),
        },
    )
    await _record_confirmed_history(db, binding)
    await db.commit()
    return {
        "ok": True,
        "employee": _employee_summary(binding),
        "updated_at": binding.updated_at,
    }


@router.delete("/me")
async def unbind_employee_information(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
) -> dict:
    binding = await _binding_for_current_user(
        db,
        tenant_id=principal.tenant_id,
        user_id=current_user.id,
    )
    if binding is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "员工档案资料尚未确认")
    before_snapshot = _employee_audit_snapshot(binding)
    now = datetime.now(timezone.utc)
    await db.execute(
        update(EmployeeProfileConfirmationHistory)
        .where(
            EmployeeProfileConfirmationHistory.tenant_id
            == principal.tenant_id,
            EmployeeProfileConfirmationHistory.user_id == current_user.id,
            EmployeeProfileConfirmationHistory.company_id == binding.company_id,
            EmployeeProfileConfirmationHistory.employee_id == binding.employee_id,
        )
        .values(unbound_at=now, updated_at=now)
    )
    await write_audit(
        db,
        principal,
        "portal",
        "employee_profile_unbind",
        "employee_profile_binding",
        str(binding.id),
        before=before_snapshot,
        after={"unbound": True},
    )
    await db.delete(binding)
    await db.commit()
    return {"ok": True}
