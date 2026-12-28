"""飞书账号绑定状态与 OAuth 回调。"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.feishu import FeishuBinding
from app.models.user import User
from app.security import JWT_ALGORITHM, JWT_SECRET, get_current_user
from app.iam.dependencies import get_principal, require_permission
from app.iam.settings import get_settings
from app.iam.service import Principal
from app.services.feishu import (
    APP_ID,
    APP_SECRET,
    OAUTH_ENABLED,
    OAUTH_APP_NAME,
    REDIRECT_URI,
    build_authorize_url,
    exchange_oauth_code,
    oauth_ready,
    oauth_tenant_allowed,
)

router = APIRouter(prefix="/feishu", tags=["feishu"])
logger = logging.getLogger("portal-api.feishu")


class FeishuBindingConflictError(RuntimeError):
    """The Feishu identity is already owned by another portal account."""


def _mask_open_id(open_id: str) -> str:
    if len(open_id) <= 10:
        return f"{open_id[:3]}***"
    return f"{open_id[:6]}***{open_id[-4:]}"


def _mask_app_id(app_id: str) -> str:
    if not app_id:
        return ""
    return f"{app_id[:10]}***{app_id[-4:]}" if len(app_id) > 16 else app_id


def _create_state(user_id: int, tenant_id: int) -> str:
    state_secret = get_settings().legacy_hs256_secret
    if not state_secret:
        raise HTTPException(503, "未配置飞书 OAuth state 密钥")
    return jwt.encode(
        {
            "purpose": "feishu-bind",
            "user_id": user_id,
            "tenant_id": tenant_id,
            "nonce": secrets.token_urlsafe(12),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        },
        state_secret,
        algorithm=JWT_ALGORITHM,
    )


async def _binding_for_user(db: AsyncSession, user_id: int) -> FeishuBinding | None:
    return (
        await db.execute(
            select(FeishuBinding).where(FeishuBinding.user_id == user_id)
        )
    ).scalar_one_or_none()


@router.get("/binding/me")
async def binding_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
    _: object = Depends(require_permission("portal:feishu:manage")),
) -> dict:
    binding = await _binding_for_user(db, current_user.id)
    tenant_allowed = oauth_tenant_allowed(principal.tenant_code)
    return {
        "configured": bool(APP_ID and APP_SECRET),
        "oauth_enabled": OAUTH_ENABLED,
        "setup_ready": oauth_ready() and tenant_allowed,
        "tenant_allowed": tenant_allowed,
        "app_name": OAUTH_APP_NAME,
        "app_id_masked": _mask_app_id(APP_ID),
        "bound": binding is not None,
        "feishu_name": binding.feishu_name if binding else None,
        "open_id_masked": _mask_open_id(binding.open_id) if binding else None,
        "redirect_uri": REDIRECT_URI,
        "scheme": (
            f"飞书网页应用 OAuth 2.0；当前租户绑定应用为 {OAUTH_APP_NAME}，"
            "只保存 open_id / union_id。"
        ),
    }


@router.post("/binding/me/oauth-url")
async def binding_oauth_url(
    current_user: User = Depends(get_current_user),
    principal: Principal = Depends(get_principal),
    _: object = Depends(require_permission("portal:feishu:manage")),
) -> dict:
    if not oauth_tenant_allowed(principal.tenant_code):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "当前公司使用独立通知机器人，暂不支持通过小汇助手（新）绑定飞书身份",
        )
    if not oauth_ready():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "飞书绑定尚未启用。请先在飞书开放平台配置网页应用重定向 URL，并设置 FEISHU_OAUTH_ENABLED=true",
        )
    return {
        "url": build_authorize_url(
            _create_state(current_user.id, principal.tenant_id)
        )
    }


@router.delete("/binding/me")
async def unbind(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: object = Depends(require_permission("portal:feishu:manage")),
) -> dict:
    await db.execute(delete(FeishuBinding).where(FeishuBinding.user_id == current_user.id))
    await db.commit()
    return {"ok": True}


@router.get("/oauth/callback")
async def oauth_callback(
    code: str = Query(..., min_length=1),
    state: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    try:
        state_secret = get_settings().legacy_hs256_secret
        if not state_secret:
            raise JWTError("state secret missing")
        payload = jwt.decode(state, state_secret, algorithms=[JWT_ALGORITHM])
        if payload.get("purpose") != "feishu-bind":
            raise JWTError("invalid purpose")
        user_id = int(payload["user_id"])
        tenant_id = int(payload["tenant_id"])
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "飞书绑定状态无效或已过期")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "门户用户不存在")
    if tenant_id <= 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "飞书绑定租户无效")

    try:
        profile = await exchange_oauth_code(code)
        open_id = str(profile["open_id"])
        binding = await _binding_for_user(db, user.id)
        by_open_id = (
            await db.execute(select(FeishuBinding).where(FeishuBinding.open_id == open_id))
        ).scalar_one_or_none()
        if by_open_id is not None and by_open_id.user_id != user.id:
            raise FeishuBindingConflictError("该飞书账号已绑定其他门户用户")
        if binding is None:
            binding = FeishuBinding(user_id=user.id, open_id=open_id)
            db.add(binding)
        binding.open_id = open_id
        binding.union_id = str(profile.get("union_id") or "") or None
        binding.feishu_name = str(
            profile.get("name") or profile.get("en_name") or ""
        ) or None
        binding.avatar_url = str(
            profile.get("avatar_url") or profile.get("avatar_big") or ""
        ) or None
        await db.commit()
        logger.info(
            "Feishu OAuth binding succeeded: user_id=%s app_id=%s",
            user.id,
            APP_ID,
        )
        return RedirectResponse("/settings?feishu=bound", status_code=status.HTTP_302_FOUND)
    except FeishuBindingConflictError:
        await db.rollback()
        logger.warning(
            "Feishu OAuth binding conflict: user_id=%s",
            user.id,
        )
        return RedirectResponse(
            "/settings?feishu=conflict",
            status_code=status.HTTP_302_FOUND,
        )
    except Exception:
        await db.rollback()
        logger.exception("Feishu OAuth binding failed: user_id=%s", user.id)
        return RedirectResponse("/settings?feishu=error", status_code=status.HTTP_302_FOUND)
