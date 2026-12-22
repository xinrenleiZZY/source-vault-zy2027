"""飞书账号绑定状态与 OAuth 回调。"""
from __future__ import annotations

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
from app.iam.dependencies import require_permission
from app.iam.settings import get_settings
from app.services.feishu import (
    APP_ID,
    APP_SECRET,
    OAUTH_ENABLED,
    REDIRECT_URI,
    build_authorize_url,
    exchange_oauth_code,
    oauth_ready,
)

router = APIRouter(prefix="/feishu", tags=["feishu"])


def _mask_open_id(open_id: str) -> str:
    if len(open_id) <= 10:
        return f"{open_id[:3]}***"
    return f"{open_id[:6]}***{open_id[-4:]}"


def _create_state(user_id: int) -> str:
    state_secret = get_settings().legacy_hs256_secret
    if not state_secret:
        raise HTTPException(503, "未配置飞书 OAuth state 密钥")
    return jwt.encode(
        {
            "purpose": "feishu-bind",
            "user_id": user_id,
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
    _: object = Depends(require_permission("portal:feishu:manage")),
) -> dict:
    binding = await _binding_for_user(db, current_user.id)
    return {
        "configured": bool(APP_ID and APP_SECRET),
        "oauth_enabled": OAUTH_ENABLED,
        "setup_ready": oauth_ready(),
        "bound": binding is not None,
        "feishu_name": binding.feishu_name if binding else None,
        "open_id_masked": _mask_open_id(binding.open_id) if binding else None,
        "redirect_uri": REDIRECT_URI,
        "scheme": "Feishu OAuth 2.0；只保存 open_id / union_id，消息由小汇机器人 tenant_access_token 发送。",
    }


@router.post("/binding/me/oauth-url")
async def binding_oauth_url(
    current_user: User = Depends(get_current_user),
    _: object = Depends(require_permission("portal:feishu:manage")),
) -> dict:
    if not oauth_ready():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "飞书绑定尚未启用。请先在飞书开放平台配置网页应用重定向 URL，并设置 FEISHU_OAUTH_ENABLED=true",
        )
    return {"url": build_authorize_url(_create_state(current_user.id))}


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
    except (JWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "飞书绑定状态无效或已过期")

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None or not user.enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "门户用户不存在")

    try:
        profile = await exchange_oauth_code(code)
        open_id = str(profile["open_id"])
        binding = await _binding_for_user(db, user.id)
        by_open_id = (
            await db.execute(select(FeishuBinding).where(FeishuBinding.open_id == open_id))
        ).scalar_one_or_none()
        if by_open_id is not None and by_open_id.user_id != user.id:
            raise RuntimeError("该飞书账号已绑定其他门户用户")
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
        return RedirectResponse("/settings?feishu=bound", status_code=status.HTTP_302_FOUND)
    except Exception:
        await db.rollback()
        return RedirectResponse("/settings?feishu=error", status_code=status.HTTP_302_FOUND)
