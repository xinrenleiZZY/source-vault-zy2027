"""权限目录、方案和账号权限管理 API。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.config import settings
from app.permissions import catalog_payload
from app.services.permission_service import (
    list_accounts,
    list_permission_templates,
    sync_logged_accounts_from_portal,
    update_account_permissions,
    update_permission_template,
)
from app.security import access_token_from_request

router = APIRouter()


class TemplateUpdateRequest(BaseModel):
    permissions: list[str]


class AccountPermissionUpdateRequest(BaseModel):
    permissions: list[str] | None = None


@router.get("/catalog")
async def permission_catalog():
    return {
        **catalog_payload(),
        "permission_source": "portal_iam" if settings.PORTAL_IAM_PERMISSIONS_ENABLED else "local",
    }


@router.get("/templates")
async def permission_templates(session: AsyncSession = Depends(get_session)):
    return {"items": await list_permission_templates(session)}


@router.put("/templates/{level}")
async def save_permission_template(
    level: str,
    body: TemplateUpdateRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    try:
        return await update_permission_template(
            session,
            level,
            body.permissions,
            request.state.user["sub"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/accounts")
async def permission_accounts(session: AsyncSession = Depends(get_session)):
    return {"items": await list_accounts(session)}


@router.post("/sync-portal")
async def sync_permission_accounts(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    try:
        return await sync_logged_accounts_from_portal(
            session,
            access_token_from_request(request),
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/visitors")
async def permission_visitors(session: AsyncSession = Depends(get_session)):
    return {"items": await list_accounts(session, scope="guests")}


@router.get("/denied")
async def permission_denied(session: AsyncSession = Depends(get_session)):
    return {"items": await list_accounts(session, scope="denied")}


@router.put("/accounts/{portal_user_id}")
async def save_account_permissions(
    portal_user_id: int,
    body: AccountPermissionUpdateRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    try:
        if body.permissions is None:
            raise ValueError("必须提交账号有效权限清单")
        return await update_account_permissions(
            session,
            portal_user_id,
            permissions=body.permissions,
            actor_account=request.state.account_access,
            operator=request.state.user["sub"],
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
